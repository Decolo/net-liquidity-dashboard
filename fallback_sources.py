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

没有备用源（FRED 独有或专有指数），失败就跳过：
    BAMLH0A0HYM2 / BAMLC0A0CM（ICE BofA 专有）、THREEFYTP10（Kim-Wright 模型）、
    DTWEXBGS（广义美元）、DEXKOUS、DCPF3M / DCPN3M、WLRRAFOIAL
"""

from __future__ import annotations

import io
from datetime import datetime

import pandas as pd
import requests

TREASURY_CSV = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all?type={kind}&field_tdr_date_value={year}&page&_format=csv"
)
CBOE_VIX_CSV = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
BLS_API = "https://api.bls.gov/publicAPI/v1/timeseries/data/"

START_YEAR = 2020

_cache: dict = {}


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


def fallback(series: str) -> pd.Series | None:
    """Return an alternative source for `series`, or None when none exists."""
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
