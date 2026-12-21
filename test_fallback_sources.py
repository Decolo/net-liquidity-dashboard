#!/usr/bin/env python3
"""Unit tests for A-layer fallback transforms in fallback_sources.py.

Offline: network fetchers are thin wrappers over the pure transforms tested here.
"""

import unittest

import pandas as pd


class TestTreasuryTga(unittest.TestCase):
    """WTREGEN substitute must reproduce the H.4.1 week-average definition."""

    def test_closing_balance_rows_roll_to_wednesday_average(self):
        import fallback_sources as fs

        # 2026-12-16 is a Wednesday. Daily closing balances 12/10..12/16
        # (weekend 12/12-13 missing in DTS -> ffilled): mean = 874.0 ($M).
        rows = [
            {"record_date": "2026-12-09", "account_type": fs.TGA_CLOSING, "open_today_bal": "800"},
            {"record_date": "2026-12-10", "account_type": fs.TGA_CLOSING, "open_today_bal": "805.541"},
            {"record_date": "2026-12-11", "account_type": fs.TGA_CLOSING, "open_today_bal": "811.439"},
            {"record_date": "2026-12-14", "account_type": fs.TGA_CLOSING, "open_today_bal": "847.773"},
            {"record_date": "2026-12-15", "account_type": fs.TGA_CLOSING, "open_today_bal": "935.705"},
            {"record_date": "2026-12-16", "account_type": fs.TGA_CLOSING, "open_today_bal": "924.399"},
            {"record_date": "2026-12-17", "account_type": fs.TGA_CLOSING, "open_today_bal": "902.930"},
            # Other account types must be ignored.
            {"record_date": "2026-12-16", "account_type": "Total TGA Deposits (Table II)", "open_today_bal": "40402"},
        ]
        s = fs._tga_from_rows(rows)
        self.assertEqual(list(s.index), [pd.Timestamp("2026-12-16")])
        expected = (805.541 + 811.439 + 811.439 * 2 + 847.773 + 935.705 + 924.399) / 7
        self.assertAlmostEqual(float(s.iloc[0]), expected, places=3)


class TestNyfedRrp(unittest.TestCase):
    """RRPONTSYD is overnight-only, $ billions, summed per day."""

    def test_overnight_only_and_summed(self):
        import fallback_sources as fs

        ops = [
            {"operationType": "Reverse Repo", "term": "Overnight", "operationDate": "2026-12-17", "totalAmtAccepted": 19_502_000_000},
            {"operationType": "Reverse Repo", "term": "Overnight", "operationDate": "2026-12-18", "totalAmtAccepted": 468_000_000},
            {"operationType": "Reverse Repo", "term": "Term", "operationDate": "2026-12-18", "totalAmtAccepted": 9_000_000_000},
            {"operationType": "Repo", "term": "Overnight", "operationDate": "2026-12-18", "totalAmtAccepted": 5_000_000_000},
        ]
        s = fs._rrp_from_ops(ops)
        self.assertEqual(list(s.index), [pd.Timestamp("2026-12-17"), pd.Timestamp("2026-12-18")])
        self.assertAlmostEqual(float(s.loc["2026-12-17"]), 19.502, places=2)
        self.assertAlmostEqual(float(s.loc["2026-12-18"]), 0.468, places=2)


class TestSdmxParse(unittest.TestCase):
    """Fed H.4.1 / PRates SDMX XML: pick requested SERIES_NAME, keep TIME_PERIOD order."""

    XML = b"""<?xml version="1.0"?>
    <frb:DataSet xmlns:frb="x" xmlns:kf="y">
      <kf:Series SERIES_NAME="RESPPMA_N.WW">
        <kf:Obs TIME_PERIOD="2026-12-09" OBS_VALUE="6743107"/>
        <kf:Obs TIME_PERIOD="2026-12-16" OBS_VALUE="6749679"/>
      </kf:Series>
      <kf:Series SERIES_NAME="OTHER_N.WW">
        <kf:Obs TIME_PERIOD="2026-12-16" OBS_VALUE="1"/>
      </kf:Series>
    </frb:DataSet>"""

    def test_picks_series_by_name(self):
        import fallback_sources as fs

        got = fs._parse_sdmx(self.XML, {"RESPPMA_N.WW"})
        self.assertEqual(list(got), ["RESPPMA_N.WW"])
        s = got["RESPPMA_N.WW"]
        self.assertEqual(list(s.index), [pd.Timestamp("2026-12-09"), pd.Timestamp("2026-12-16")])
        self.assertEqual(float(s.iloc[-1]), 6749679.0)


if __name__ == "__main__":
    unittest.main()
