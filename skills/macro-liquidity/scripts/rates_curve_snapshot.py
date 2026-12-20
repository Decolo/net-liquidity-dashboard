"""利率与曲线层：当前读数（FRED CSV，无 API key）。

输出各期限水平与近 15 年分位、斜率、近 3 月变动与形态、10Y 三分解。

用法：
    ~/Github/net-liquidity-dashboard/.venv/bin/python rates_curve_snapshot.py
    ... rates_curve_snapshot.py --refresh     # 忽略本地缓存重抓

系统 python 通常没有 pandas，用 net-liquidity-dashboard 的 venv。
代理默认 http://127.0.0.1:7890，可用 RATES_PROXY 覆盖。
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

PROXY = os.environ.get("RATES_PROXY", "http://127.0.0.1:7890")
CACHE = Path.home() / "hermes-tmp" / "rates_cache"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}"
START = "2009-01-01"

TENORS = [("DGS3MO", "3M"), ("DGS2", "2Y"), ("DGS5", "5Y"), ("DGS10", "10Y"), ("DGS30", "30Y")]
EXTRA = ["T10Y2Y", "T10Y3M", "DFII10", "T10YIE", "DFF", "SOFR", "IORB", "THREEFYTP10"]


def fetch(key: str, refresh: bool = False) -> pd.Series:
    """FRED CSV → Series(index=date)，剔空值，截掉未来日期行。"""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{key}.csv"
    if refresh or not path.exists() or path.stat().st_size == 0:
        subprocess.run(
            ["curl", "-s", "--max-time", "60", "-x", PROXY, "-o", str(path), FRED.format(s=key)],
            check=True,
        )
    df = pd.read_csv(path)
    val = df.columns[1]
    df[val] = pd.to_numeric(df[val], errors="coerce")
    df[df.columns[0]] = pd.to_datetime(df[df.columns[0]])
    s = df.dropna(subset=[val]).set_index(df.columns[0])[val]
    s = s[s.index >= pd.Timestamp(START)]
    # FRED 会出现未来日期行（IORB 实测），截到今天就当没发生
    return s[s.index <= pd.Timestamp(date.today())]


def pct_below(s: pd.Series, v: float, years: int = 15) -> float:
    cut = s.index.max() - pd.Timedelta(days=365 * years)
    h = s[s.index >= cut]
    return float((h < v).mean() * 100) if len(h) else float("nan")


def shape_of(d10: float, d2: float, tol: float = 0.05) -> str:
    """近 3 月长短端变动 → 曲线形态。±tol 容差，否则噪音被读成形态。"""
    if abs(d10 - d2) <= tol:
        return "平行移动"
    steep = "陡" if d10 > d2 else "平"
    if d10 > tol and d2 > tol:
        return "熊" + steep
    if d10 < -tol and d2 < -tol:
        return "牛" + steep
    return f"{'长端' if d10 > d2 else '短端'}变动为主（混合）"


def main() -> None:
    refresh = "--refresh" in sys.argv
    data = {k: fetch(k, refresh) for k, _ in TENORS}
    for k in EXTRA:
        data[k] = fetch(k, refresh)

    print(f"生成 {date.today()}　数据源 FRED CSV　缓存 {CACHE}\n")

    d = {k: float(data[k].iloc[-1]) for k, _ in TENORS}

    print("各期限（水平 / 近 15 年分位）")
    for key, label in TENORS:
        s = data[key]
        print(f"  {label:<4} {d[key]:6.2f}%   分位 {pct_below(s, d[key]):3.0f}%   截至 {s.index.max().date()}")

    print("\n斜率")
    print(f"  10Y−2Y {d['DGS10'] - d['DGS2']:+.2f}pp   "
          f"10Y−3M {d['DGS10'] - d['DGS3MO']:+.2f}pp   30Y−5Y {d['DGS30'] - d['DGS5']:+.2f}pp")

    print("\n近 3 月变动")
    chg = {}
    cut = pd.Timestamp(date.today() - timedelta(days=90))
    for key, label in TENORS:
        s = data[key]
        old = s[s.index <= cut]
        if len(old):
            chg[key] = d[key] - float(old.iloc[-1])
            print(f"  {label:<4} {chg[key]:+.2f}pp")
    if "DGS10" in chg and "DGS2" in chg:
        print(f"  → 形态：{shape_of(chg['DGS10'], chg['DGS2'])}")

    print("\n10Y 三分解")
    real = float(data["DFII10"].iloc[-1])
    be = float(data["T10YIE"].iloc[-1])
    print(f"  名义 {d['DGS10']:.2f}% = 实际 {real:.2f}% + 盈亏平衡 {be:.2f}%"
          f"（残差 {d['DGS10'] - real - be:+.2f}pp，两者结算时点不同）")
    for key, label in (("DFII10", "实际利率"), ("T10YIE", "盈亏平衡通胀")):
        s = data[key]
        v = float(s.iloc[-1])
        print(f"  {label} 分位 {pct_below(s, v):3.0f}%")
    tp = data["THREEFYTP10"]
    tpv = float(tp.iloc[-1])
    print(f"  期限溢价 {tpv:.2f}%  分位 {pct_below(tp, tpv):3.0f}%"
          f"（截至 {tp.index.max().date()}，滞后约一周）")

    print("\n政策利率")
    for key in ("DFF", "SOFR", "IORB"):
        s = data[key]
        print(f"  {key:<5} {float(s.iloc[-1]):.2f}%   截至 {s.index.max().date()}")

    dff = float(data["DFF"].iloc[-1])
    print("\n与政策利率的偏离")
    print(f"  3M − DFF {d['DGS3MO'] - dff:+.2f}pp   2Y − DFF {d['DGS2'] - dff:+.2f}pp")
    print("  （正且大 = 市场在定价更紧的政策，不是降息）")


if __name__ == "__main__":
    main()
