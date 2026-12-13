#!/usr/bin/env python3
"""Earnings layer (destination): S&P 500 EPS direction, revision breadth, margin quality.

Sources (free weekly PDFs, parsed locally):
  - LSEG "This Week in Earnings": forward 4Q EPS, forward P/E, Exhibit 8A revisions
    (up/down counts for the last four weeks), guidance N/P.
  - FactSet "Earnings Insight": net profit margin vs prior quarter / year-ago /
    5-year average, guidance counts, forward & trailing P/E.

Usage:
  python update_earnings.py                 # fetch the newest issues, write only on new data
  python update_earnings.py --dry-run       # parse and print, no writes
  python update_earnings.py --backfill 26   # one-time seed of the last N weekly issues
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
OUT_JSON = ROOT / "latest_earnings.json"
LSEG_CSV = ROOT / "data" / "lseg_earnings_history.csv"
FACTSET_CSV = ROOT / "data" / "factset_earnings_history.csv"

HEADERS = {"User-Agent": "net-liquidity-dashboard/1.0 (personal research)"}
TIMEOUT = 60

# LSEG issue numbering is a weekly counter; 855 was published 2026-06-12.
ANCHOR_ISSUE = 855
ANCHOR_DATE = date(2026, 6, 12)
LSEG_URL = "https://lipperalpha.refinitiv.com/wp-content/uploads/{yy}/{mm}/TRPR_82221_{issue}.pdf"
FACTSET_URL = (
    "https://advantage.factset.com/hubfs/Website/Resources%20Section/"
    "Research%20Desk/Earnings%20Insight/EarningsInsight_{tag}.pdf"
)

READ_HINT = (
    "方向 = 前瞻 4Q EPS 的 3M/6M 变化（LSEG）；广度 = 本周上/下修正家数比，"
    "并与 4 周合计比对照看是否在转弱（LSEG Exhibit 8A）；"
    "质量 = FactSet 净利率 vs 上季/去年同期/5 年均 + 指引正负家数。"
)
DISCLAIMER = (
    "LSEG / FactSet 免费周报，无 SLA；单源失败会保留上一份好数据。"
    "盈利层是慢变量，周更，不构成交易信号。"
)

MONTH_ABBR = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}


def _parse_report_date(text: str) -> str | None:
    """First full month-day-year in the document is the report date."""
    m = re.search(r"([A-Z][a-z]+ \d{1,2}, \d{4})", text)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat()
    except ValueError:
        return None


def issue_date(issue: int) -> date:
    """LSEG issue number -> publication Friday."""
    return ANCHOR_DATE + timedelta(days=(issue - ANCHOR_ISSUE) * 7)


def lseg_url(issue: int) -> str:
    d = issue_date(issue)
    return LSEG_URL.format(yy=d.year, mm=f"{d.month:02d}", issue=issue)


def factset_candidates(today: date, n: int = 4) -> list[str]:
    """URLs for the most recent n Fridays (newest first)."""
    friday = today - timedelta(days=(today.weekday() - 4) % 7)
    return [
        FACTSET_URL.format(tag=f"{friday - timedelta(days=7 * i):%m%d%y}")
        for i in range(n)
    ]


def _parse_week(value: str) -> str:
    """'19-Nov-26' -> '2026-11-19' (locale-independent)."""
    day, mon, yy = value.split("-")
    return date(2000 + int(yy), MONTH_ABBR[mon], int(day)).isoformat()


def pct_change_vs_days(rows: list[dict], field: str, days: int, ref: date,
                       tol: int = 4) -> float | None:
    """Percent change from the row nearest ref-days to the latest row."""
    vals = []
    for row in rows:
        value = row.get(field)
        if value is None or value == "":
            continue
        try:
            value = float(value)
            d = date.fromisoformat(str(row.get("week_end")))
        except (TypeError, ValueError):
            continue
        if d <= ref:
            vals.append((d, value))
    if not vals:
        return None
    vals.sort(key=lambda x: x[0])
    latest = vals[-1][1]
    target = ref - timedelta(days=days)
    base_date, base = min(vals, key=lambda x: abs((x[0] - target).days))
    if abs((base_date - target).days) > tol or not base:
        return None
    return round((latest / base - 1) * 100, 2)


def pooled_ratio(weeks: list[dict], n: int = 4) -> float | None:
    """Up/down ratio over the last n weeks, pooled (not an average of ratios)."""
    rows = weeks[-n:]
    up = sum(int(w["up"]) for w in rows)
    down = sum(int(w["down"]) for w in rows)
    return round(up / down, 2) if down else None


# Empirical status thresholds (one place to tune).
THRESHOLDS = {
    "direction_up_3m": 1.0,
    "direction_down_3m": -1.0,
    "breadth_strong": 1.15,
    "breadth_weak": 0.85,
    "breadth_drop": 0.25,
    "quality_delta_pp": 0.2,
    "quality_guidance_good": 1.1,
    "quality_guidance_bad": 0.95,
}


def classify_direction(chg_3m: float | None, chg_6m: float | None) -> tuple[str, str, int]:
    if chg_3m is None:
        return ("amber", "无数据", 1)
    if chg_3m >= THRESHOLDS["direction_up_3m"] and (chg_6m is None or chg_6m >= 0):
        return ("green", "上修", 2)
    if chg_3m <= THRESHOLDS["direction_down_3m"]:
        return ("red", "下修", 0)
    return ("amber", "持平", 1)


def classify_breadth(latest: float | None, pooled: float | None) -> tuple[str, str, int]:
    if latest is None:
        return ("amber", "无数据", 1)
    if latest < THRESHOLDS["breadth_weak"]:
        return ("red", "下修占优", 0)
    if latest >= THRESHOLDS["breadth_strong"]:
        if pooled is None or latest >= pooled - THRESHOLDS["breadth_drop"]:
            return ("green", "上修占优", 2)
        return ("amber", "边际转弱", 1)
    return ("amber", "中性", 1)


def classify_quality(net_margin: float | None, prior_q: float | None,
                     avg_5y: float | None, guidance_pos: int | None,
                     guidance_neg: int | None) -> tuple[str, str, int]:
    if net_margin is None:
        return ("amber", "无数据", 1)
    delta = net_margin - prior_q if prior_q is not None else None
    g_ratio = (
        guidance_pos / guidance_neg
        if guidance_pos is not None and guidance_neg
        else None
    )
    checks = [
        delta is not None and delta >= THRESHOLDS["quality_delta_pp"],
        avg_5y is not None and net_margin >= avg_5y,
        g_ratio is not None and g_ratio >= THRESHOLDS["quality_guidance_good"],
    ]
    if sum(checks) >= 2:
        return ("green", "扩张", 2)
    if (delta is not None and delta < 0 and g_ratio is not None
            and g_ratio < THRESHOLDS["quality_guidance_bad"]):
        return ("red", "收缩", 0)
    return ("amber", "持平", 1)


def overall_status(scores: list[int]) -> tuple[str, str, int]:
    total = sum(scores)
    if total >= 5:
        return ("green", "盈利稳", 2)
    if total >= 3:
        return ("amber", "边际走弱", 1)
    return ("red", "恶化", 0)


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def build_lseg_block(parsed: dict, history: list[dict], url: str, today: date,
                     issue: int | None = None) -> dict:
    as_of = parsed["report_date"]
    ref = date.fromisoformat(as_of)
    return {
        "ok": True,
        "as_of": as_of,
        "stale_days": (today - ref).days,
        "issue": issue,
        "url": url,
        "fetched_utc": now_utc(),
        "direction": {
            "forward_eps_4q": parsed["forward_eps_4q"],
            "chg_3m_pct": pct_change_vs_days(history, "forward_eps_4q", 91, ref),
            "chg_6m_pct": pct_change_vs_days(history, "forward_eps_4q", 182, ref),
            "forward_pe": parsed["forward_pe"],
            "sp500_level": parsed["sp500_level"],
        },
        "breadth": {
            "revisions_up": parsed["revisions_up"],
            "revisions_down": parsed["revisions_down"],
            "revision_ratio": parsed["revision_ratio"],
            "ratio_4w": pooled_ratio(parsed["revision_weeks"]),
            "weeks_used": len(parsed["revision_weeks"]),
        },
        "guidance": {
            "pos": parsed["guidance_pos"],
            "neg": parsed["guidance_neg"],
            "pos_neg_ratio": parsed["guidance_np_ratio"],
        },
        "last_error": None,
    }


def build_factset_block(parsed: dict, url: str, today: date) -> dict:
    as_of = parsed["report_date"]
    delta = (
        round(parsed["net_margin_pct"] - parsed["prior_q_pct"], 1)
        if parsed["prior_q_pct"] is not None
        else None
    )
    return {
        "ok": True,
        "as_of": as_of,
        "stale_days": (today - date.fromisoformat(as_of)).days,
        "url": url,
        "fetched_utc": now_utc(),
        "direction_proxy": {
            "forward_eps_chg_since_q_start_pct": parsed["forward_eps_chg_since_q_start_pct"],
            "forward_pe": parsed["forward_pe"],
            "trailing_pe": parsed["trailing_pe"],
        },
        "quality": {
            "quarter_label": parsed["quarter_label"],
            "net_margin_pct": parsed["net_margin_pct"],
            "prior_q_pct": parsed["prior_q_pct"],
            "delta_pp": delta,
            "yoy_pct": parsed["yoy_pct"],
            "avg_5y_pct": parsed["avg_5y_pct"],
            "guidance_pos": parsed["guidance_pos"],
            "guidance_neg": parsed["guidance_neg"],
        },
        "last_error": None,
    }


def build_indicators(lseg: dict | None, fs: dict | None) -> dict:
    lseg = lseg or {}
    fs = fs or {}
    d = lseg.get("direction") or {}
    chg3, chg6 = d.get("chg_3m_pct"), d.get("chg_6m_pct")
    if chg3 is not None:
        status, label, score = classify_direction(chg3, chg6)
        d_asof = lseg.get("as_of")
    else:
        proxy = (fs.get("direction_proxy") or {}).get(
            "forward_eps_chg_since_q_start_pct"
        )
        if proxy is not None:
            status, label, score = (
                "amber",
                "代理上修" if proxy > 0 else "代理下修",
                1,
            )
            d_asof = fs.get("as_of")
        else:
            status, label, score = ("amber", "无数据", 1)
            d_asof = None
    direction = {
        "status": status, "label_zh": label, "score": score, "as_of": d_asof,
        "inputs": {"chg_3m_pct": chg3, "chg_6m_pct": chg6},
    }

    b = lseg.get("breadth") or {}
    status, label, score = classify_breadth(
        b.get("revision_ratio"), b.get("ratio_4w")
    )
    breadth = {
        "status": status, "label_zh": label, "score": score,
        "as_of": lseg.get("as_of"),
        "inputs": {
            "revision_ratio": b.get("revision_ratio"),
            "ratio_4w": b.get("ratio_4w"),
        },
    }

    q = fs.get("quality") or {}
    status, label, score = classify_quality(
        q.get("net_margin_pct"), q.get("prior_q_pct"), q.get("avg_5y_pct"),
        q.get("guidance_pos"), q.get("guidance_neg"),
    )
    quality = {
        "status": status, "label_zh": label, "score": score,
        "as_of": fs.get("as_of"),
        "inputs": {
            "net_margin_pct": q.get("net_margin_pct"),
            "delta_pp": q.get("delta_pp"),
            "avg_5y_pct": q.get("avg_5y_pct"),
            "guidance_pos": q.get("guidance_pos"),
            "guidance_neg": q.get("guidance_neg"),
        },
    }

    status, label, score = overall_status(
        [direction["score"], breadth["score"], quality["score"]]
    )
    overall = {
        "status": status, "label_zh": label, "score": score,
        "as_of": lseg.get("as_of") or fs.get("as_of"),
    }
    return {
        "direction": direction,
        "breadth": breadth,
        "quality": quality,
        "overall": overall,
    }


def build_flags(payload: dict) -> list[str]:
    flags = []
    ind = payload.get("indicators") or {}
    if (ind.get("direction") or {}).get("label_zh") == "下修":
        flags.append("earnings_direction_down")
    if (ind.get("breadth") or {}).get("label_zh") == "边际转弱":
        flags.append("revision_breadth_deteriorating")
    if (ind.get("quality") or {}).get("label_zh") == "收缩":
        flags.append("margin_compressing")
    stale: list[int] = []
    for block in (payload.get("lseg"), payload.get("factset")):
        if isinstance(block, dict) and block.get("ok"):
            days = block.get("stale_days")
            if isinstance(days, int):
                stale.append(days)
    if stale and max(stale) > 10:
        flags.append("earnings_data_stale_gt_10d")
    return flags


def merge_payload(old: dict | None, lseg: dict | None = None,
                  fs: dict | None = None) -> dict:
    """Replace only the supplied source; keep the other block untouched."""
    new = dict(old or {})
    if lseg is not None:
        new["lseg"] = lseg
    if fs is not None:
        new["factset"] = fs
    new["updated_utc"] = now_utc()
    new["schema_version"] = 1
    new["layer"] = "D-earnings (destination)"
    new["frequency"] = "weekly"
    new["as_of"] = (
        (new.get("lseg") or {}).get("as_of")
        or (new.get("factset") or {}).get("as_of")
    )
    new["indicators"] = build_indicators(new.get("lseg"), new.get("factset"))
    new["heuristic_flags"] = build_flags(new)
    new["read_hint"] = READ_HINT
    new["disclaimer"] = DISCLAIMER
    return new


# ── I/O ─────────────────────────────────────────────────────────────────

LSEG_FIELDS = [
    "issue", "week_end", "forward_eps_4q", "forward_pe", "sp500_level",
    "revisions_up", "revisions_down", "revision_ratio",
    "guidance_pos", "guidance_neg",
]
FACTSET_FIELDS = [
    "report_date", "quarter_label", "forward_pe", "trailing_pe",
    "net_margin_pct", "net_margin_prior_pct", "net_margin_yoy_pct",
    "net_margin_5y_avg_pct", "guidance_pos", "guidance_neg",
]


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def write_json(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(tmp, path)


def read_csv_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        with path.open(newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    except OSError:
        return []


def write_csv_rows(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fields})
    os.replace(tmp, path)


def merge_lseg_rows(parsed: dict, issue: int | None,
                    existing: list[dict]) -> list[dict]:
    """Upsert the four revision weeks and the current forward EPS."""
    by_date = {r["week_end"]: dict(r) for r in existing if r.get("week_end")}
    weeks = parsed["revision_weeks"]
    for i, week in enumerate(weeks):
        week_end = week["week_end"]
        row = by_date.get(week_end, {})
        row.update({
            "issue": (
                issue - (len(weeks) - 1 - i) if issue is not None
                else row.get("issue", "")
            ),
            "week_end": week_end,
            "revisions_up": week["up"],
            "revisions_down": week["down"],
            "revision_ratio": (
                round(week["up"] / week["down"], 2) if week["down"] else ""
            ),
        })
        if week_end == parsed["report_date"]:
            row.update({
                "forward_eps_4q": parsed["forward_eps_4q"],
                "forward_pe": parsed["forward_pe"],
                "sp500_level": parsed["sp500_level"],
                "guidance_pos": parsed["guidance_pos"],
                "guidance_neg": parsed["guidance_neg"],
            })
        by_date[week_end] = row
    return [by_date[k] for k in sorted(by_date)]


def merge_factset_rows(parsed: dict, existing: list[dict]) -> list[dict]:
    by_date = {r["report_date"]: dict(r) for r in existing if r.get("report_date")}
    by_date[parsed["report_date"]] = {
        "report_date": parsed["report_date"],
        "quarter_label": parsed["quarter_label"],
        "forward_pe": parsed["forward_pe"],
        "trailing_pe": parsed["trailing_pe"],
        "net_margin_pct": parsed["net_margin_pct"],
        "net_margin_prior_pct": parsed["prior_q_pct"],
        "net_margin_yoy_pct": parsed["yoy_pct"],
        "net_margin_5y_avg_pct": parsed["avg_5y_pct"],
        "guidance_pos": parsed["guidance_pos"],
        "guidance_neg": parsed["guidance_neg"],
    }
    return [by_date[k] for k in sorted(by_date)]


# ── Network / PDF ───────────────────────────────────────────────────────

def http_pdf(url: str) -> tuple[bytes | None, str | None]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as exc:
        return None, str(exc)
    if resp.status_code != 200:
        return None, f"HTTP {resp.status_code}"
    if not resp.content.startswith(b"%PDF"):
        return None, "not a PDF"
    return resp.content, None


def _pdf_text_stdlib(data: bytes) -> str:
    """Last-resort text extraction; pypdf is the primary path."""
    import zlib

    chunks = []
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        raw = match.group(1).rstrip(b"\r\n")
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            continue
        for string in re.finditer(rb"\((?:[^()\\]|\\.)*\)", raw):
            chunks.append(string.group(0)[1:-1])
    return b" ".join(chunks).decode("latin-1", "ignore")


def pdf_to_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:  # noqa: BLE001 - fallback, never crash the job
        print(f"[warn] pypdf failed ({exc}); trying stdlib", file=sys.stderr)
        return _pdf_text_stdlib(data)


# ── Discovery ───────────────────────────────────────────────────────────

def latest_issue_estimate(today: date) -> int:
    weeks = max(0, (today - ANCHOR_DATE).days) // 7
    return ANCHOR_ISSUE + weeks


def candidate_issues(last: int | None, today: date) -> list[int]:
    """Issues to try, newest first; only dates not in the future."""
    estimate = latest_issue_estimate(today)
    if last is None:
        wanted = [estimate, estimate - 1, estimate - 2]
    else:
        end = min(max(last + 4, estimate), last + 10)
        wanted = list(range(end, last, -1))
    return [n for n in wanted if issue_date(n) <= today]


def recent_fridays(today: date, n: int = 4) -> list[date]:
    friday = today - timedelta(days=(today.weekday() - 4) % 7)
    return [friday - timedelta(days=7 * i) for i in range(n)]


def _overdue(old: dict, today: date) -> bool:
    dates = []
    for key in ("lseg", "factset"):
        block = old.get(key) or {}
        try:
            dates.append(date.fromisoformat(block["as_of"]))
        except (KeyError, TypeError, ValueError):
            continue
    return not dates or (today - max(dates)).days > 10


# ── Main ────────────────────────────────────────────────────────────────

def backfill(n: int, today: date, write: bool = True) -> None:
    estimate = latest_issue_estimate(today)
    rows = read_csv_rows(LSEG_CSV)
    for issue in range(estimate - n, estimate + 1):
        data, err = http_pdf(lseg_url(issue))
        if not data:
            print(f"  skip {issue}: {err}")
            continue
        parsed = parse_lseg(pdf_to_text(data))
        if not parsed:
            print(f"  skip {issue}: parse failed")
            continue
        rows = merge_lseg_rows(parsed, issue, rows)
        print(f"  {issue} {parsed['report_date']}  EPS {parsed['forward_eps_4q']}")
        time.sleep(1.5)
    if write:
        write_csv_rows(LSEG_CSV, rows, LSEG_FIELDS)
    print(f"backfill {len(rows)} rows{' written' if write else ' (dry-run)'}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="parse and print, no writes")
    ap.add_argument("--debug-text", action="store_true", help="print PDF text snippet")
    ap.add_argument("--from-file", type=Path, help="parse a local PDF/text file")
    ap.add_argument("--backfill", type=int, default=0, help="seed N weeks of LSEG history")
    args = ap.parse_args()

    today = date.today()

    if args.from_file:
        data = args.from_file.read_bytes()
        text = pdf_to_text(data) if data.startswith(b"%PDF") else data.decode("utf-8", "ignore")
        if args.debug_text:
            print(text[:4000])
        print("lseg:", parse_lseg(text))
        print("factset:", parse_factset(text))
        return 0

    if args.backfill:
        backfill(args.backfill, today, write=not args.dry_run)
        if args.dry_run:
            return 0

    old = load_json(OUT_JSON)
    old_lseg = old.get("lseg") or {}
    old_fs = old.get("factset") or {}
    old_lseg_date = old_lseg.get("as_of")
    old_fs_date = old_fs.get("as_of")
    if not isinstance(old_lseg_date, str):
        old_lseg_date = None
    if not isinstance(old_fs_date, str):
        old_fs_date = None
    last_issue = old_lseg.get("issue")
    if not isinstance(last_issue, int):
        last_issue = None
    errors: dict[str, str] = {}

    lseg_block = None
    for issue in candidate_issues(last_issue, today):
        data, err = http_pdf(lseg_url(issue))
        if not data:
            errors["lseg"] = f"issue {issue}: {err}"
            continue
        text = pdf_to_text(data)
        if args.debug_text:
            print(text[:4000])
        parsed = parse_lseg(text)
        if not parsed:
            errors["lseg"] = f"issue {issue}: parse failed"
            continue
        if old_lseg_date and parsed["report_date"] <= old_lseg_date:
            errors["lseg"] = f"issue {issue}: not newer than {old_lseg_date}"
            continue
        rows = merge_lseg_rows(parsed, issue, read_csv_rows(LSEG_CSV))
        if not args.dry_run:
            write_csv_rows(LSEG_CSV, rows, LSEG_FIELDS)
        lseg_block = build_lseg_block(parsed, rows, lseg_url(issue), today, issue)
        print(
            f"LSEG {parsed['report_date']} (issue {issue}): "
            f"EPS {parsed['forward_eps_4q']}"
        )
        break

    fs_block = None
    for friday, url in zip(recent_fridays(today), factset_candidates(today)):
        if old_fs_date and friday.isoformat() <= old_fs_date:
            continue
        data, err = http_pdf(url)
        if not data:
            errors["factset"] = f"{friday}: {err}"
            continue
        text = pdf_to_text(data)
        if args.debug_text:
            print(text[:4000])
        parsed = parse_factset(text)
        if not parsed:
            errors["factset"] = f"{friday}: parse failed"
            continue
        if old_fs_date and parsed["report_date"] <= old_fs_date:
            errors["factset"] = f"{friday}: not newer than {old_fs_date}"
            continue
        rows = merge_factset_rows(parsed, read_csv_rows(FACTSET_CSV))
        if not args.dry_run:
            write_csv_rows(FACTSET_CSV, rows, FACTSET_FIELDS)
        fs_block = build_factset_block(parsed, url, today)
        print(
            f"FactSet {parsed['report_date']}: "
            f"margin {parsed['net_margin_pct']}%"
        )
        break

    if lseg_block is None and fs_block is None:
        print("no new issue")
        for key, value in errors.items():
            print(f"  {key}: {value}")
        return 1 if _overdue(old, today) else 0

    payload = merge_payload(old, lseg=lseg_block, fs=fs_block)
    if errors:
        payload["source_errors"] = errors
    if args.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    write_json(OUT_JSON, payload)
    print(f"wrote {OUT_JSON}")
    return 0


def parse_lseg(text: str) -> dict | None:
    """Extract direction, revision breadth and guidance from an LSEG TWE PDF."""
    report_date = _parse_report_date(text)
    fwd = re.search(
        r"Forward 4 Quarter\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)\s+([\d.]+)", text
    )
    # Only Exhibit 8A (S&P 500); Exhibit 10A is all U.S. companies.
    section = re.search(
        r"EXHIBIT\s*8A\..*?(?=EXHIBIT\s*\d+A|Source:)", text, re.S
    )
    revs = re.findall(
        r"(\d{2}-[A-Za-z]{3}-\d{2})\s+([\d,]+)\s+([\d,]+)\s+(\d+)%\s+([\d,]+)\s+(\d+)%",
        section.group(0) if section else "",
    )
    guid = re.search(
        r"(\d+)\s+negative EPS preannouncements.*?(\d+)\s+positive EPS preannouncements",
        text,
        re.S,
    )
    if not (report_date and fwd and revs and guid):
        return None

    weeks = [
        {
            "week_end": _parse_week(row[0]),
            "total": int(row[1].replace(",", "")),
            "up": int(row[2].replace(",", "")),
            "down": int(row[4].replace(",", "")),
        }
        for row in revs
    ]
    latest = weeks[-1]
    up, down = latest["up"], latest["down"]
    neg, pos = int(guid.group(1)), int(guid.group(2))
    return {
        "report_date": report_date,
        "forward_eps_4q": float(fwd.group(2).replace(",", "")),
        "sp500_level": float(fwd.group(1).replace(",", "")),
        "forward_pe": float(fwd.group(3)),
        "revisions_up": up,
        "revisions_down": down,
        "revision_ratio": round(up / down, 2) if down else None,
        "revision_weeks": weeks,
        "guidance_neg": neg,
        "guidance_pos": pos,
        "guidance_np_ratio": round(neg / pos, 2) if pos else None,
    }


def parse_factset(text: str) -> dict | None:
    """Extract net-margin quality and guidance from a FactSet Earnings Insight PDF."""
    report_date = _parse_report_date(text)
    margin = re.search(
        r"net profit margin for the S&P 500 for Q\s*(\d)\s*(\d{4}) is ([\d.]+)%.*?"
        r"previous quarter[’']s net profit\s*margin of ([\d.]+)%.*?"
        r"year-ago net profit margin of ([\d.]+)%.*?"
        r"5-year average of ([\d.]+)%",
        text,
        re.S,
    )
    if not (report_date and margin):
        return None

    quarter, year, m, prior, yoy, avg5 = margin.groups()
    guid = re.search(
        r"(\d+)\s+S&P\s+500\s+compan\s*ies have issued negative EPS guidance and "
        r"(\d+)\s+S&P\s+500\s+compan\s*ies have issued positive EPS guidance",
        text,
    )
    fwd_pe = re.search(
        r"forward 12\s*-\s*month P/E ratio for the S&P 500 is (\d+(?:\.\d+)?)", text
    )
    trail_pe = re.search(
        r"trailing 12\s*-\s*month P/E ratio is (\d+(?:\.\d+)?)", text
    )
    eps_chg = re.search(
        r"forward 12\s*-\s*month EPS estimate has increased by ([\d.]+)%", text
    )
    return {
        "report_date": report_date,
        "quarter_label": f"Q{quarter} {year}",
        "net_margin_pct": float(m),
        "prior_q_pct": float(prior),
        "yoy_pct": float(yoy),
        "avg_5y_pct": float(avg5),
        "guidance_neg": int(guid.group(1)) if guid else None,
        "guidance_pos": int(guid.group(2)) if guid else None,
        "forward_pe": float(fwd_pe.group(1)) if fwd_pe else None,
        "trailing_pe": float(trail_pe.group(1)) if trail_pe else None,
        "forward_eps_chg_since_q_start_pct": float(eps_chg.group(1)) if eps_chg else None,
    }


if __name__ == "__main__":
    sys.exit(main())
