#!/usr/bin/env python3
"""FRED 备用数据源 —— 只在 FRED CSV 端点失败（403/超时）时调用。

2026-12-19 实测：FRED `fredgraph.csv` 对本机和 GitHub Actions 的 IP 都返回 403，
`update_bc.py` / `update.py` / `update_h8.py` / `update_cds.py` 全部 exit=1，
整层数据停更（第 3/4 站数字比实际慢 2–3 个交易日）。
这里给有官方免费替代源的序列各留一条退路，正常日子一次请求都不会多发。

有备用源的序列：
    VIXCLS     → CBOE 官方 VIX_History.csv
    T10Y2Y     → Treasury 名义收益率曲线 CSV（10Y − 2Y）
    DFII10     → Treasury 实际收益率曲线 CSV（10Y）
    T10YIE     → 名义 10Y − 实际 10Y
    DTB3       → Treasury 名义收益率曲线 CSV（3 Mo）
    CPILFESL   → BLS API v1（免 key）
    PAYEMS     → BLS API v1
    UNRATE     → BLS API v1

A 层（2026-12-21 接入，口径与 FRED 序列一致）：
    WALCL      → Fed H.4.1 预格式化包（RESPPMA_N.WW，总资产减合并抵销，周三水平，$M）
    WRESBAL    → Fed H.4.1 预格式化包（RESH4R_XAW_N.WW，准备金周均值，$M）
    WTREGEN    → Treasury DTS 日度 TGA 收盘余额 → 7 日均值取周三（复现 H.4.1 周均值，$M）
    RRPONTSYD  → NY Fed ON RRP 操作结果（Overnight 接受量按日求和，$B；仅最近 500 次操作≈2 年）
    SOFR / EFFR / TGCRRATE → NY Fed 参考利率 API（全历史）
    IORB       → Fed PRates 预格式化包（RESBM_N.D，含下一工作日预发行行）

没有备用源（FRED 独有或专有指数），失败就跳过：
    BAMLH0A0HYM2 / BAMLC0A0CM（ICE BofA 专有）、THREEFYTP10（Kim-Wright 模型）、
    DTWEXBGS（广义美元）、DEXKOUS、DCPF3M / DCPN3M、WLRRAFOIAL、GDP、H.8（TLAACBW027SBOG/BUSLOANS）
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime
from typing import Iterable

import pandas as pd
import requests
import xml.etree.ElementTree as ET

TREASURY_CSV = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all?type={kind}&field_tdr_date_value={year}&page&_format=csv"
)
CBOE_VIX_CSV = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
BLS_API = "https://api.bls.gov/publicAPI/v1/timeseries/data/"

FED_H41_ZIP = "https://www.federalreserve.gov/datadownload/Output.aspx?rel=H41&filetype=zip"
FED_PRATES_ZIP = "https://federalreserve.gov/releases/prates/data/FRB_PRATES_xml.zip"
NYFED_RATES = {
    "sofr": "https://markets.newyorkfed.org/api/rates/secured/sofr/search.json",
    "effr": "https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json",
    "tgcr": "https://markets.newyorkfed.org/api/rates/secured/tgcr/search.json",
}
NYFED_RRP = "https://markets.newyorkfed.org/api/rp/reverserepo/all/results/last/500.json"
TREASURY_DTS = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service"
    "/v1/accounting/dts/operating_cash_balance"
)
TGA_CLOSING = "Treasury General Account (TGA) Closing Balance"

START_YEAR = 2020

_cache: dict = {}
_used: set[str] = set()


def used() -> list[str]:
    """Series that were served from an alternative source in this process."""
    return sorted(_used)


def _empty() -> pd.Series:
    return pd.Series(dtype=float)


def _treasury(kind: str, years: list[int] | None = None) -> pd.DataFrame:
    """Daily Treasury yield curve CSV (nominal or real), all requested years."""
    key = ("treasury", kind)
    if key in _cache:
        return _cache[key]
    if years is None:
        now = datetime.now().year
        years = list(range(START_YEAR, now + 1))
    frames = []
    for y in years:
        try:
            r = requests.get(TREASURY_CSV.format(year=y, kind=kind), timeout=30)
            r.raise_for_status()
            df = pd.read_csv(io.StringIO(r.text))
            if "Date" not in df.columns:
                continue
            df["Date"] = pd.to_datetime(df["Date"], format="%m/%d/%Y", errors="coerce")
            frames.append(df.dropna(subset=["Date"]).set_index("Date"))
        except Exception:
            continue
    out = pd.concat(frames).sort_index() if frames else pd.DataFrame()
    out = out[~out.index.duplicated(keep="last")]
    _cache[key] = out
    return out


def _col(df: pd.DataFrame, name: str) -> pd.Series:
    if df.empty or name not in df.columns:
        return _empty()
    return pd.to_numeric(df[name], errors="coerce").dropna().astype(float)


def cboe_vix() -> pd.Series:
    """CBOE 官方 VIX 收盘价。与 Yahoo ^VIX 逐日核对一致（2026-12-18 = 17.39）。"""
    if "vix" in _cache:
        return _cache["vix"]
    try:
        r = requests.get(CBOE_VIX_CSV, timeout=30)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        df["DATE"] = pd.to_datetime(df["DATE"], format="%m/%d/%Y", errors="coerce")
        s = pd.to_numeric(df["CLOSE"], errors="coerce")
        s.index = df["DATE"]
        s = s.dropna().sort_index()
        s = s[s.index >= pd.Timestamp(f"{START_YEAR}-01-01")]
    except Exception:
        s = _empty()
    _cache["vix"] = s
    return s


def bls_series(seriesid: str) -> pd.Series:
    """BLS API v1（免 key）。月频，返回 index=date 的 float Series。"""
    key = ("bls", seriesid)
    if key in _cache:
        return _cache[key]
    now = datetime.now().year
    try:
        r = requests.post(
            BLS_API,
            json={"seriesid": [seriesid], "startyear": str(START_YEAR), "endyear": str(now)},
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        r.raise_for_status()
        d = r.json()
        rows = d["Results"]["series"][0]["data"]
        idx, vals = [], []
        months = {f"M{m:02d}" for m in range(1, 13)}
        for row in rows:
            period = str(row.get("period", ""))
            if period not in months:  # skips M13 annual averages
                continue
            try:
                dt = pd.Timestamp(int(row["year"]), int(period[1:]), 1)
                val = float(row["value"])
            except Exception:
                continue
            idx.append(dt)
            vals.append(val)
        s = pd.Series(vals, index=idx).sort_index() if idx else _empty()
    except Exception:
        s = _empty()
    _cache[key] = s
    return s


def _zip_bytes(url: str) -> bytes:
    key = ("zip", url)
    if key in _cache:
        return _cache[key]
    r = requests.get(url, timeout=180, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    _cache[key] = r.content
    return r.content


def _parse_sdmx(xml_bytes: bytes, wanted: Iterable[str]) -> dict[str, pd.Series]:
    """Fed SDMX XML (H.4.1 / PRates): {SERIES_NAME: Series(index=date)} for `wanted`."""
    wanted = set(wanted)
    out: dict[str, pd.Series] = {}
    for _ev, el in ET.iterparse(io.BytesIO(xml_bytes), events=("end",)):
        if el.tag.split("}")[-1] != "Series":
            continue
        name = el.attrib.get("SERIES_NAME", "")
        if name in wanted and name not in out:
            idx, vals = [], []
            for o in el.iter():
                if o.tag.split("}")[-1] == "Obs":
                    try:
                        idx.append(pd.Timestamp(o.attrib["TIME_PERIOD"]))
                        vals.append(float(o.attrib["OBS_VALUE"]))
                    except (KeyError, ValueError):
                        continue
            out[name] = pd.Series(vals, index=idx, dtype=float).sort_index()
        el.clear()
        if len(out) == len(wanted):
            break
    return out


def _fed_h41() -> dict[str, pd.Series]:
    """Fed H.4.1 preformatted package → WALCL / WRESBAL series ($ millions, weekly)."""
    if "h41" in _cache:
        return _cache["h41"]
    try:
        zf = zipfile.ZipFile(io.BytesIO(_zip_bytes(FED_H41_ZIP)))
        xml = zf.read("H41_data.xml")
        out = _parse_sdmx(xml, {"RESPPMA_N.WW", "RESH4R_XAW_N.WW"})
    except Exception:
        out = {}
    _cache["h41"] = out
    return out


def _fed_prates_iorb() -> pd.Series:
    """Fed Policy Rates XML → IORB (RESBM_N.D, %). Includes next-business-day rows."""
    if "prates" in _cache:
        return _cache["prates"]
    try:
        zf = zipfile.ZipFile(io.BytesIO(_zip_bytes(FED_PRATES_ZIP)))
        out = _parse_sdmx(zf.read("PRATES_data.xml"), {"RESBM_N.D"})
        s = out.get("RESBM_N.D", _empty())
        s = s.dropna()
        # drop pre-released rows dated in the future
        s = s[s.index <= pd.Timestamp(datetime.now().date())]
    except Exception:
        s = _empty()
    _cache["prates"] = s
    return s


def _nyfed_rate(kind: str) -> pd.Series:
    """NY Fed reference rates (sofr / effr / tgcr) full history, percent."""
    key = ("nyfed_rate", kind)
    if key in _cache:
        return _cache[key]
    try:
        end = datetime.now().date().isoformat()
        r = requests.get(
            NYFED_RATES[kind],
            params={"startDate": f"{START_YEAR}-01-01", "endDate": end},
            timeout=60,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        r.raise_for_status()
        rows = r.json().get("refRates") or []
        idx, vals = [], []
        for row in rows:
            try:
                idx.append(pd.Timestamp(row["effectiveDate"]))
                vals.append(float(row["percentRate"]))
            except (KeyError, TypeError, ValueError):
                continue
        s = pd.Series(vals, index=idx, dtype=float).sort_index() if idx else _empty()
    except Exception:
        s = _empty()
    _cache[key] = s
    return s


def _rrp_from_ops(ops: list[dict]) -> pd.Series:
    """Overnight RRP accepted volume summed per operation date, $ billions."""
    by_day: dict[str, float] = {}
    for op in ops or []:
        if op.get("operationType") != "Reverse Repo" or op.get("term") != "Overnight":
            continue
        d = op.get("operationDate")
        if not d:
            continue
        try:
            amt = float(op.get("totalAmtAccepted") or 0.0) / 1e9
        except (TypeError, ValueError):
            continue
        by_day[d] = by_day.get(d, 0.0) + amt
    if not by_day:
        return _empty()
    s = pd.Series(by_day, dtype=float)
    s.index = pd.to_datetime(s.index)
    return s.sort_index()


def nyfed_rrp() -> pd.Series:
    """RRPONTSYD substitute: NY Fed ON RRP results, last 500 operations (~2 years), $B."""
    if "nyfed_rrp" in _cache:
        return _cache["nyfed_rrp"]
    try:
        r = requests.get(NYFED_RRP, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        ops = (r.json().get("repo") or {}).get("operations") or []
        s = _rrp_from_ops(ops)
    except Exception:
        s = _empty()
    _cache["nyfed_rrp"] = s
    return s


def _tga_from_rows(rows: list[dict]) -> pd.Series:
    """Treasury DTS closing-balance rows → 7-day average sampled on Wednesdays ($M).

    Mirrors FRED WTREGEN (H.4.1 week average): daily closes ffilled across
    weekends, 7-calendar-day rolling mean, kept on Wednesdays.
    Verified 2026-12-16: 849,676 $M vs FRED WTREGEN 0.85T.
    """
    pts: dict[pd.Timestamp, float] = {}
    for row in rows or []:
        if row.get("account_type") != TGA_CLOSING:
            continue
        raw = row.get("open_today_bal")
        if raw in (None, "", "null"):
            continue
        try:
            pts[pd.Timestamp(row["record_date"])] = float(raw)
        except (KeyError, ValueError):
            continue
    if not pts:
        return _empty()
    s = pd.Series(pts, dtype=float).sort_index()
    daily = s.reindex(pd.date_range(s.index.min(), s.index.max(), freq="D")).ffill()
    weekly = daily.rolling(7).mean()
    weekly = weekly[weekly.index.dayofweek == 2].dropna()
    return weekly


def treasury_tga() -> pd.Series:
    """WTREGEN substitute from Treasury DTS daily TGA closing balance ($M)."""
    if "tga" in _cache:
        return _cache["tga"]
    rows: list[dict] = []
    try:
        page = 1
        while True:
            r = requests.get(
                TREASURY_DTS,
                params={
                    "filter": f"record_date:gte:{START_YEAR}-01-01,account_type:eq:{TGA_CLOSING}",
                    "page[size]": "10000",
                    "page[number]": str(page),
                    "sort": "record_date",
                },
                timeout=60,
            )
            r.raise_for_status()
            d = r.json()
            batch = d.get("data") or []
            rows.extend(batch)
            total = int((d.get("meta") or {}).get("total-count") or 0)
            if not batch or len(rows) >= total:
                break
            page += 1
        s = _tga_from_rows(rows)
    except Exception:
        s = _empty()
    _cache["tga"] = s
    return s


def fallback(series: str) -> pd.Series | None:
    """Return an alternative source for `series`, or None when none exists."""
    alt: pd.Series | None = None

    if series == "WALCL":
        alt = _fed_h41().get("RESPPMA_N.WW")
    elif series == "WRESBAL":
        alt = _fed_h41().get("RESH4R_XAW_N.WW")
    elif series == "WTREGEN":
        alt = treasury_tga()
    elif series == "RRPONTSYD":
        alt = nyfed_rrp()
    elif series == "SOFR":
        alt = _nyfed_rate("sofr")
    elif series == "EFFR":
        alt = _nyfed_rate("effr")
    elif series == "TGCRRATE":
        alt = _nyfed_rate("tgcr")
    elif series == "IORB":
        alt = _fed_prates_iorb()

    if alt is not None:
        if alt is None or alt.empty:
            return None
        _used.add(series)
        return alt

    if series == "VIXCLS":
        s = cboe_vix()
        return s if not s.empty else None

    if series == "DFII10":
        s = _col(_treasury("daily_treasury_real_yield_curve"), "10 YR")
        return s if not s.empty else None

    if series in ("T10Y2Y", "T10YIE", "DTB3"):
        nominal = _treasury("daily_treasury_yield_curve")
        if series == "DTB3":
            s = _col(nominal, "3 Mo")
            return s if not s.empty else None
        ten = _col(nominal, "10 Yr")
        if ten.empty:
            return None
        if series == "T10Y2Y":
            two = _col(nominal, "2 Yr")
            if two.empty:
                return None
            both = ten.index.intersection(two.index)
            s = (ten.loc[both] - two.loc[both]).sort_index()
            return s if not s.empty else None
        real = _col(_treasury("daily_treasury_real_yield_curve"), "10 YR")
        if real.empty:
            return None
        both = ten.index.intersection(real.index)
        s = (ten.loc[both] - real.loc[both]).sort_index()
        return s if not s.empty else None

    if series == "CPILFESL":
        s = bls_series("CUUR0000SA0L1E")  # core CPI, not seasonally adjusted
        return s if not s.empty else None

    if series == "PAYEMS":
        s = bls_series("CES0000000001")  # total nonfarm, SA, thousands
        return s if not s.empty else None

    if series == "UNRATE":
        s = bls_series("LNS14000000")
        return s if not s.empty else None

    return None
