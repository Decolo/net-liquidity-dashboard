#!/usr/bin/env python3
"""Static site builder for the GitHub Pages dashboard (美元水位计).

Reads the latest*.json layers via server.build_snapshot(), strips private
and machine-local bits, accumulates data/brief_history.jsonl for sparklines,
and writes a deployable static site into site/:

  site/water-level.html  verbatim copy of web/index.html (美元水位计)
  site/index.html       hub page (主看板 + 目录), written by demo/build_hub.py
  site/snapshot.json    sanitized build_snapshot() output
  site/api/brief.json   schema v1 — the contract consumed by us-liquidity-monitor
  site/report.txt       server.build_report() text
  site/charts/*.png     CHART_FILES allowlist

Usage: python build_site.py
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from server import build_report, build_snapshot  # verified import-safe
import voice

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
DATA_DIR = ROOT / "data"
HISTORY_PATH = DATA_DIR / "brief_history.jsonl"

# Explicit allowlist — orphan cds_*.png charts (not CI-maintained) stay out.
CHART_FILES = [
    "net_liquidity.png",
    "components.png",
    "funding_sofr_iorb.png",
    "bc_panel.png",
    "funding_stress.png",
    "h8_panel.png",
    "buybacks.png",
    "breadth.png",
]


# ── Sanitize (privacy / local-path strip) ────────────────────────────────

def sanitize(obj: Any, root: Path) -> Any:
    """Recursively replace any string containing '/Users/' or the repo root
    with its basename. Value-based: catches unknown future keys and stale
    foreign-root paths like /Users/decolo/net-liquidity-dashboard/..."""
    if isinstance(obj, dict):
        return {k: sanitize(v, root) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize(v, root) for v in obj]
    if isinstance(obj, str) and ("/Users/" in obj or str(root) in obj):
        return obj.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return obj


def site_snapshot() -> dict:
    """build_snapshot() minus the holdings layer and the local project path,
    with all remaining values sanitized."""
    snap = build_snapshot()
    snap.pop("project", None)
    layers = snap.get("layers")
    if isinstance(layers, dict):
        layers.pop("holdings", None)
        layers.pop("ici", None)
    return sanitize(snap, ROOT)


# ── History (brief sparkline accumulation) ───────────────────────────────

def load_history(path: Optional[Path] = None) -> list:
    """JSONL read; [] on any read/parse failure. Skips corrupt lines."""
    path = path or HISTORY_PATH
    try:
        recs = []
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(rec, dict):
                    recs.append(rec)
        return recs
    except OSError:
        return []


def upsert_history(recs: list, record: dict) -> list:
    """Append record, replacing a same-date tail (idempotent re-runs)."""
    if recs and recs[-1].get("date") == record.get("date"):
        recs[-1] = record
    else:
        recs.append(record)
    return recs


def append_history(record: dict, path: Optional[Path] = None,
                   max_lines: int = 400, keep: int = 250) -> None:
    """Upsert one record into the JSONL archive. Trims to `keep` lines once
    past `max_lines`. Best-effort: history must never break the build."""
    path = path or HISTORY_PATH
    try:
        recs = upsert_history(load_history(path), record)
        if len(recs) > max_lines:
            recs = recs[-keep:]
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            for r in recs:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    except OSError:
        pass


def history_record(snap: dict, rating: str) -> dict:
    """One dated record for the sparkline archive."""
    s = snap.get("summary") or {}
    now = datetime.now(timezone.utc)
    a = (snap.get("layers") or {}).get("a") or {}
    return {
        "date": a.get("as_of") or now.strftime("%Y-%m-%d"),
        "ts_utc": now.strftime("%Y-%m-%d %H:%M UTC"),
        "net_liquidity_T": s.get("net_liquidity_T"),
        "delta_30d_T": s.get("delta_30d_T"),
        "vix": s.get("vix"),
        "hy_oas": s.get("hy_oas"),
        "ig_oas": s.get("ig_oas"),
        "sofr_iorb_bp": s.get("sofr_minus_iorb_bp"),
        "rating": rating,
    }


def spark(history: list, key: str, n: int = 7) -> list:
    """Last n non-null numeric values for key, oldest-first. Length 0..n."""
    vals = [r.get(key) for r in history
            if isinstance(r.get(key), (int, float)) and not isinstance(r.get(key), bool)]
    return vals[-n:]


# ── brief.json (schema v1 — cross-repo contract) ─────────────────────────

def build_brief(snap: dict, history: list) -> dict:
    """The machine-readable 白话 brief consumed by the Pages hero and by
    us-liquidity-monitor's --mode part1. Deterministic: no LLM involved."""
    summary = snap.get("summary") or {}
    regime = snap.get("regime") or {}
    states = regime.get("states") or {}
    flags = regime.get("flags") or []
    rating = voice.rate(states, flags)
    a = (snap.get("layers") or {}).get("a") or {}
    return {
        "schema_version": 1,
        "as_of": a.get("as_of"),
        "generated_utc": snap.get("generated_utc"),
        "rating": rating,
        "rating_drivers": voice.rating_drivers(regime, summary),
        "headline": voice.headline(rating, summary),
        "history_days": len(history),
        "net_liquidity": {
            "value_T": summary.get("net_liquidity_T"),
            "delta_30d_T": summary.get("delta_30d_T"),
            "spark_7d": spark(history, "net_liquidity_T"),
        },
        "regime": {
            "states": states,
            "flags": flags,
            "labels_zh": voice.regime_labels_zh(states, flags),
        },
        "vitals": {
            "vix": summary.get("vix"),
            "hy_oas_pct": summary.get("hy_oas"),
            "ig_oas_pct": summary.get("ig_oas"),
            "sofr_iorb_bp": summary.get("sofr_minus_iorb_bp"),
            "t10y2y": summary.get("t10y2y"),
            "breadth_pct_above_50d": summary.get("breadth_pct_above_50d"),
            "lev_etf_aum_B": summary.get("lev_etf_total_aum_B"),
            "cpi_core_yoy_pct": summary.get("cpi_core_yoy_pct"),
            "t10yie_pct": summary.get("t10yie_pct"),
            "usdkrw": summary.get("usdkrw"),
            "payrolls_mom_chg_k": summary.get("payrolls_mom_chg_k"),
            "unrate": summary.get("unrate"),
        },
    }


def _load_json_list(path: Path) -> list:
    try:
        if not path.exists():
            return []
        val = json.loads(path.read_text(encoding="utf-8"))
        return val if isinstance(val, list) else []
    except Exception:
        return []


def build_series(snap: dict, history: list) -> dict:
    """Merge trailing 180-day A + B/C series with brief_history fallback for ECharts."""
    a_rows = _load_json_list(DATA_DIR / "a_series_180d.json")
    bc_rows = _load_json_list(DATA_DIR / "bc_series_180d.json")

    a_map = {r["d"]: r for r in a_rows if isinstance(r, dict) and r.get("d")}
    bc_map = {r["d"]: r for r in bc_rows if isinstance(r, dict) and r.get("d")}
    h_map = {r["date"]: r for r in history if isinstance(r, dict) and r.get("date")}

    dates = sorted(set(a_map.keys()) | set(bc_map.keys()) | set(h_map.keys()))[-180:]
    s = snap.get("summary") or {}

    last: dict[str, Optional[float]] = {
        "net_T": None,
        "d30_B": None,
        "tga_B": None,
        "wresbal_T": None,
        "sofr_iorb": None,
        "sofr_effr": None,
        "sofr_tgcr": None,
        "sofr": None,
        "effr": None,
        "tgcr": None,
        "hy": None,
        "ig": None,
        "real10y": None,
        "tp10": None,
        "move": None,
        "vix": None,
    }
    rows = []
    for d in dates:
        ar = a_map.get(d) or {}
        br = bc_map.get(d) or {}
        hr = h_map.get(d) or {}

        if ar.get("net_T") is not None:
            last["net_T"] = round(float(ar["net_T"]), 3)
        elif hr.get("net_liquidity_T") is not None:
            last["net_T"] = round(float(hr["net_liquidity_T"]), 3)

        if ar.get("d30_B") is not None:
            last["d30_B"] = round(float(ar["d30_B"]), 1)
        elif hr.get("delta_30d_T") is not None:
            last["d30_B"] = round(float(hr["delta_30d_T"]) * 1000.0, 1)

        if ar.get("tga_B") is not None:
            last["tga_B"] = round(float(ar["tga_B"]), 1)
        if ar.get("wresbal_T") is not None:
            last["wresbal_T"] = round(float(ar["wresbal_T"]), 3)

        if ar.get("sofr_iorb") is not None:
            last["sofr_iorb"] = round(float(ar["sofr_iorb"]), 1)
        elif hr.get("sofr_iorb_bp") is not None:
            last["sofr_iorb"] = round(float(hr["sofr_iorb_bp"]), 1)

        if ar.get("sofr_effr") is not None:
            last["sofr_effr"] = round(float(ar["sofr_effr"]), 1)
        if ar.get("sofr_tgcr") is not None:
            last["sofr_tgcr"] = round(float(ar["sofr_tgcr"]), 1)
        if ar.get("sofr") is not None:
            last["sofr"] = round(float(ar["sofr"]), 2)
        if ar.get("effr") is not None:
            last["effr"] = round(float(ar["effr"]), 2)
        if ar.get("tgcr") is not None:
            last["tgcr"] = round(float(ar["tgcr"]), 2)

        if br.get("hy") is not None:
            last["hy"] = round(float(br["hy"]), 2)
        elif hr.get("hy_oas") is not None:
            last["hy"] = round(float(hr["hy_oas"]), 2)

        if br.get("ig") is not None:
            last["ig"] = round(float(br["ig"]), 2)
        elif hr.get("ig_oas") is not None:
            last["ig"] = round(float(hr["ig_oas"]), 2)

        if br.get("real10y") is not None:
            last["real10y"] = round(float(br["real10y"]), 2)

        if br.get("tp10") is not None:
            last["tp10"] = round(float(br["tp10"]), 4)

        if br.get("move") is not None:
            last["move"] = round(float(br["move"]), 2)

        if br.get("vix") is not None:
            last["vix"] = round(float(br["vix"]), 2)
        elif hr.get("vix") is not None:
            last["vix"] = round(float(hr["vix"]), 2)

        rows.append({
            "d": d,
            "net_T": last["net_T"],
            "d30_B": last["d30_B"],
            "tga_B": last["tga_B"],
            "wresbal_T": last["wresbal_T"] if last["wresbal_T"] is not None else s.get("wresbal_T"),
            "sofr_iorb": last["sofr_iorb"],
            "sofr_effr": last["sofr_effr"],
            "sofr_tgcr": last["sofr_tgcr"],
            "sofr": last["sofr"],
            "effr": last["effr"],
            "tgcr": last["tgcr"],
            "srf_B": round(float(ar.get("srf_B") or 0.0), 2),
            "hy": last["hy"],
            "ig": last["ig"],
            "real10y": last["real10y"] if last["real10y"] is not None else s.get("real10y_pct"),
            "tp10": last["tp10"] if last["tp10"] is not None else s.get("term_premium"),
            "move": last["move"],
            "vix": last["vix"],
        })

    return sanitize({
        "schema_version": 1,
        "generated_utc": snap.get("generated_utc"),
        "rows": rows,
    }, ROOT)


# ── Staleness (make silent source failures visible) ──────────────────────

# 各层数据源发布节奏不同，超过这个天数没更新就视为停更
STALE_LIMITS_DAYS = {
    "a": 7,         # Fed H.4.1 周四发布
    "bc": 7,
    "h8": 10,       # H.8 周五发布
    "buybacks": 7,
    "breadth": 7,
    "lev_etf": 7,
    "bond": 14,
    "finra": 60,    # 月度
    "earnings": 10, # 周报，留 3 天缓冲
    "cds": 7,
}

LAYER_LABELS_ZH = {
    "a": "A层 央行净流动性",
    "bc": "B/C层 信用与融资",
    "h8": "H.8 银行信贷",
    "buybacks": "企业回购",
    "breadth": "市场宽度",
    "lev_etf": "杠杆 ETF",
    "bond": "科技债发行",
    "finra": "FINRA 融资余额",
    "earnings": "盈利层 EPS/修正/利润率",
    "cds": "CDS 代理（模型估算，非市场报价）",
}


def stale_layers(snap: dict, now: Optional[datetime] = None) -> list:
    """超过发布节奏上限的数据层。job 失败时 workflow 仍会成功（continue-on-error），
    这里把"悄悄停更"变成页面上看得见的提示和 CI 告警。"""
    now = now or datetime.now(timezone.utc)
    out = []
    for key, limit in STALE_LIMITS_DAYS.items():
        layer = (snap.get("layers") or {}).get(key) or {}
        ts = layer.get("updated_utc")
        if not isinstance(ts, str):
            continue
        try:
            ts_dt = datetime.strptime(ts, "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        days = (now - ts_dt).days
        if days > limit:
            out.append({
                "layer": key,
                "label": LAYER_LABELS_ZH.get(key, key),
                "updated_utc": ts,
                "days": days,
                "limit_days": limit,
            })
    return out


# ── Site writer ──────────────────────────────────────────────────────────

def write_site(site_dir: Path = SITE) -> dict:
    """Assemble the full static site. Returns the brief for inspection."""
    snap = site_snapshot()
    snap["stale_layers"] = stale_layers(snap)
    rating = voice.rate((snap.get("regime") or {}).get("states") or {},
                        (snap.get("regime") or {}).get("flags") or [])
    record = history_record(snap, rating)
    # Same-day rebuilds upsert (not duplicate) today's point, so the brief's
    # sparkline and history_days count distinct dates only.
    history = upsert_history(load_history(), record)
    brief = build_brief(snap, history)
    series = build_series(snap, history)
    append_history(record)

    site_dir.mkdir(parents=True, exist_ok=True)
    (site_dir / "api").mkdir(exist_ok=True)
    (site_dir / "charts").mkdir(exist_ok=True)

    shutil.copy2(ROOT / "web" / "index.html", site_dir / "water-level.html")
    (site_dir / "snapshot.json").write_text(
        json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    (site_dir / "api" / "brief.json").write_text(
        json.dumps(brief, ensure_ascii=False, indent=1), encoding="utf-8")
    (site_dir / "api" / "series.json").write_text(
        json.dumps(series, ensure_ascii=False), encoding="utf-8")
    (site_dir / "report.txt").write_text(build_report(), encoding="utf-8")
    for name in CHART_FILES:
        src = ROOT / "charts" / name
        if src.exists():
            shutil.copy2(src, site_dir / "charts" / name)
    return brief


def main() -> int:
    brief = write_site()
    print(f"site/ written — rating {brief['rating']} · {brief['headline']}")
    print(f"history_days={brief['history_days']}  as_of={brief['as_of']}")
    snap_path = SITE / "snapshot.json"
    try:
        stale = json.loads(snap_path.read_text(encoding="utf-8")).get("stale_layers") or []
    except (OSError, json.JSONDecodeError):
        stale = []
    for s in stale:
        print(f"STALE {s['layer']}: {s['label']} 停在 {s['updated_utc']}（{s['days']} 天 > 上限 {s['limit_days']} 天）")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
