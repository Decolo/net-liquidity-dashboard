"""Tests for the earnings-layer updater and demo section (no network)."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "demo"))

import update_earnings as ue  # noqa: E402

LSEG_TEXT = """
PROPRIETARY RESEARCH FROM LSEG
THIS WEEK IN EARNINGS
ANALYST: Tajinder Dhillon, CFA December 11, 2026
For 26Q4, there have been 36 negative EPS preannouncements issued by S&P 500 corporations compared to 35
positive EPS preannouncements. By dividing 36 by 35 the N/P ratio is 1.0 for the S&P 500 Index.
EXHIBIT 8A.  ESTIMATE REVISIONS - S&P 500
 Total Up Down
Week Ending Revisions Revisions % Revisions %
19-Nov-26 764 525 69% 239 31%
25-Nov-26 866 621 72% 245 28%
04-Dec-26 587 378 64% 209 36%
11-Dec-26 778 427 55% 351 45%
Source: LSEG I/B/E/S
FORWARD FOUR-QUARTER P/E RATIO
EXHIBIT 15A.  S&P 500: FORWARD FOUR-QUARTER P/E RATIO
 Price EPS P/E Ratio
CY 2026 7,046.57 368.15 19.1
Forward 4 Quarter 7,046.57 408.13 17.3
CY 2027 7,046.57 429.88 16.4
Source: LSEG I/B/E/S
"""


FACTSET_TEXT = """
EARNINGS INSIGHT
December 11, 2026
Key Metrics
Earnings Guidance: For Q4 2026, 53 S&P 500 companies have issued negative EPS guidance and 57 S&P 500
companies have issued positive EPS guidance.
Valuation: The forward 12 -month P/E ratio for the S&P 500 is 16.6. This P/E ratio is below the 5-year average
Net Profit Margin: 15.0%
The estimated net profit margin for the S&P 500 for Q 4 2026 is 15.0%, which is below the previous quarter's net profit
margin of 15.1%, but above the year-ago net profit margin of 13.3% and above the 5-year average of 12.6%.
Valuation: Forward P/E Ratio is 16.6, Below the 10-Year Average (19.1)
The forward 12-month P/E ratio for the S&P 500 is 16.6. This P/E ratio is below the 5-year average of 19.7 and below the
10-year average of 1 9.1. It is also below the forward 12-month P/E ratio of 19.0 recorded at the end of the third quarter
(September 30). Since the end of the third quarter (September 30), the price of the index has decreased by 7.9% while the
forward 12-month EPS estimate has increased by 5.1%.
The trailing 12-month P/E ratio is 22.6, which is below the 5-year average of 24.4 and below the 10-year average of 23.7.
"""


class TestLsegParse(unittest.TestCase):
    def test_parses_direction_breadth_and_guidance(self):
        out = ue.parse_lseg(LSEG_TEXT)
        self.assertIsNotNone(out)
        self.assertEqual(out["report_date"], "2026-12-11")
        self.assertAlmostEqual(out["forward_eps_4q"], 408.13)
        self.assertAlmostEqual(out["sp500_level"], 7046.57)
        self.assertAlmostEqual(out["forward_pe"], 17.3)
        self.assertEqual(out["revisions_up"], 427)
        self.assertEqual(out["revisions_down"], 351)
        self.assertAlmostEqual(out["revision_ratio"], 1.22, places=2)
        self.assertEqual(out["guidance_neg"], 36)
        self.assertEqual(out["guidance_pos"], 35)
        self.assertEqual(len(out["revision_weeks"]), 4)
        self.assertEqual(out["revision_weeks"][-1]["week_end"], "2026-12-11")

    def test_parses_thousands_separators(self):
        text = LSEG_TEXT.replace(
            "19-Nov-26 764 525 69% 239 31%",
            "19-Nov-26 1,004 551 55% 453 45%",
        ).replace(
            "11-Dec-26 778 427 55% 351 45%",
            "11-Dec-26 2,205 1,529 69% 676 31%",
        )
        out = ue.parse_lseg(text)
        self.assertIsNotNone(out)
        self.assertEqual(out["revisions_up"], 1529)
        self.assertEqual(out["revisions_down"], 676)

    def test_ignores_all_us_companies_table(self):
        text = LSEG_TEXT + """
EXHIBIT 10A.  ESTIMATE REVISIONS - ALL U.S. COMPANIES
 Total Up Down
Week Ending Revisions Revisions % Revisions %
19-Nov-26 2,165 1,263 58% 902 42%
25-Nov-26 1,622 1,041 64% 581 36%
04-Dec-26 1,254 824 66% 430 34%
11-Dec-26 1,630 896 55% 734 45%
"""
        out = ue.parse_lseg(text)
        self.assertEqual(out["revisions_up"], 427)
        self.assertEqual(out["revisions_down"], 351)
        self.assertEqual(len(out["revision_weeks"]), 4)

    def test_rejects_truncated_text(self):
        self.assertIsNone(ue.parse_lseg("no tables here"))


class TestFactsetParse(unittest.TestCase):
    def test_parses_margin_guidance_and_valuation(self):
        out = ue.parse_factset(FACTSET_TEXT)
        self.assertIsNotNone(out)
        self.assertEqual(out["report_date"], "2026-12-11")
        self.assertEqual(out["quarter_label"], "Q4 2026")
        self.assertAlmostEqual(out["net_margin_pct"], 15.0)
        self.assertAlmostEqual(out["prior_q_pct"], 15.1)
        self.assertAlmostEqual(out["yoy_pct"], 13.3)
        self.assertAlmostEqual(out["avg_5y_pct"], 12.6)
        self.assertEqual(out["guidance_neg"], 53)
        self.assertEqual(out["guidance_pos"], 57)
        self.assertAlmostEqual(out["forward_pe"], 16.6)
        self.assertAlmostEqual(out["trailing_pe"], 22.6)
        self.assertAlmostEqual(out["forward_eps_chg_since_q_start_pct"], 5.1)

    def test_rejects_text_without_margin(self):
        self.assertIsNone(ue.parse_factset("EARNINGS INSIGHT December 11, 2026"))


class TestIssueMath(unittest.TestCase):
    def test_verified_anchors(self):
        self.assertEqual(ue.issue_date(855), date(2026, 6, 12))
        self.assertEqual(ue.issue_date(868), date(2026, 9, 11))
        self.assertEqual(ue.issue_date(881), date(2026, 12, 11))

    def test_url_uses_issue_month_folder(self):
        self.assertTrue(ue.lseg_url(881).endswith("/2026/12/TRPR_82221_881.pdf"))
        self.assertTrue(ue.lseg_url(868).endswith("/2026/09/TRPR_82221_868.pdf"))
        self.assertEqual(ue.issue_date(875), date(2026, 10, 30))
        self.assertTrue(ue.lseg_url(876).endswith("/2026/11/TRPR_82221_876.pdf"))

    def test_factset_candidates_are_recent_fridays(self):
        urls = ue.factset_candidates(date(2026, 12, 14))
        self.assertEqual(len(urls), 4)
        self.assertTrue(urls[0].endswith("EarningsInsight_121126.pdf"))
        self.assertTrue(urls[1].endswith("EarningsInsight_120426.pdf"))
        self.assertTrue(urls[2].endswith("EarningsInsight_112726.pdf"))


class TestChanges(unittest.TestCase):
    ROWS = [
        {"week_end": "2026-06-12", "forward_eps_4q": 352.06},
        {"week_end": "2026-09-11", "forward_eps_4q": 381.27},
        {"week_end": "2026-12-11", "forward_eps_4q": 408.13},
    ]

    def test_3m_and_6m(self):
        ref = date(2026, 12, 11)
        self.assertAlmostEqual(
            ue.pct_change_vs_days(self.ROWS, "forward_eps_4q", 91, ref), 7.04, places=2
        )
        self.assertAlmostEqual(
            ue.pct_change_vs_days(self.ROWS, "forward_eps_4q", 182, ref), 15.93, places=2
        )

    def test_tolerance_and_missing(self):
        rows = [
            {"week_end": "2026-09-14", "forward_eps_4q": 100.0},
            {"week_end": "2026-12-11", "forward_eps_4q": 110.0},
        ]
        self.assertAlmostEqual(
            ue.pct_change_vs_days(rows, "forward_eps_4q", 91, date(2026, 12, 11)), 10.0
        )
        self.assertIsNone(
            ue.pct_change_vs_days(rows, "forward_eps_4q", 60, date(2026, 12, 11))
        )

    def test_zero_base(self):
        rows = [
            {"week_end": "2026-09-11", "forward_eps_4q": 0.0},
            {"week_end": "2026-12-11", "forward_eps_4q": 10.0},
        ]
        self.assertIsNone(
            ue.pct_change_vs_days(rows, "forward_eps_4q", 91, date(2026, 12, 11))
        )


class TestSmoothing(unittest.TestCase):
    def test_pooled_ratio(self):
        weeks = [
            {"up": 525, "down": 239},
            {"up": 621, "down": 245},
            {"up": 378, "down": 209},
            {"up": 427, "down": 351},
        ]
        self.assertAlmostEqual(ue.pooled_ratio(weeks), 1.87, places=2)


class TestClassifiers(unittest.TestCase):
    def test_direction(self):
        self.assertEqual(ue.classify_direction(2.0, 5.0), ("green", "上修", 2))
        self.assertEqual(ue.classify_direction(-2.0, -5.0), ("red", "下修", 0))
        self.assertEqual(ue.classify_direction(0.5, 3.0), ("amber", "持平", 1))
        self.assertEqual(ue.classify_direction(2.0, -1.0), ("amber", "持平", 1))
        self.assertEqual(ue.classify_direction(None, None), ("amber", "无数据", 1))

    def test_breadth(self):
        self.assertEqual(ue.classify_breadth(1.22, 1.87), ("amber", "边际转弱", 1))
        self.assertEqual(ue.classify_breadth(1.50, 1.50), ("green", "上修占优", 2))
        self.assertEqual(ue.classify_breadth(0.80, 0.90), ("red", "下修占优", 0))
        self.assertEqual(ue.classify_breadth(1.00, 1.00), ("amber", "中性", 1))
        self.assertEqual(ue.classify_breadth(None, None), ("amber", "无数据", 1))

    def test_quality(self):
        self.assertEqual(
            ue.classify_quality(15.0, 15.1, 12.6, 57, 53), ("amber", "持平", 1)
        )
        self.assertEqual(
            ue.classify_quality(16.0, 15.0, 12.6, 60, 40), ("green", "扩张", 2)
        )
        self.assertEqual(
            ue.classify_quality(14.0, 15.0, 12.6, 40, 60), ("red", "收缩", 0)
        )
        self.assertEqual(
            ue.classify_quality(None, None, None, None, None), ("amber", "无数据", 1)
        )

    def test_overall(self):
        self.assertEqual(ue.overall_status([2, 2, 2]), ("green", "盈利稳", 2))
        self.assertEqual(ue.overall_status([2, 1, 1]), ("amber", "边际走弱", 1))
        self.assertEqual(ue.overall_status([0, 0, 1]), ("red", "恶化", 0))


class TestPayloadBuild(unittest.TestCase):
    HISTORY = [
        {"week_end": "2026-06-12", "forward_eps_4q": 352.06},
        {"week_end": "2026-09-11", "forward_eps_4q": 381.27},
        {"week_end": "2026-12-11", "forward_eps_4q": 408.13},
    ]

    def test_lseg_block_computes_changes_and_breadth(self):
        parsed = ue.parse_lseg(LSEG_TEXT)
        block = ue.build_lseg_block(
            parsed, self.HISTORY, "url", date(2026, 12, 11), issue=881
        )
        self.assertEqual(block["as_of"], "2026-12-11")
        self.assertAlmostEqual(block["direction"]["chg_3m_pct"], 7.04, places=2)
        self.assertAlmostEqual(block["direction"]["chg_6m_pct"], 15.93, places=2)
        self.assertAlmostEqual(block["breadth"]["revision_ratio"], 1.22)
        self.assertAlmostEqual(block["breadth"]["ratio_4w"], 1.87)
        self.assertEqual(block["breadth"]["weeks_used"], 4)

    def test_factset_block_quality(self):
        parsed = ue.parse_factset(FACTSET_TEXT)
        block = ue.build_factset_block(parsed, "url", date(2026, 12, 11))
        self.assertEqual(block["as_of"], "2026-12-11")
        self.assertAlmostEqual(block["quality"]["net_margin_pct"], 15.0)
        self.assertAlmostEqual(block["quality"]["delta_pp"], -0.1)

    def test_merge_preserves_the_other_source(self):
        old = {
            "updated_utc": "2026-12-04 22:00 UTC",
            "lseg": {"ok": True, "as_of": "2026-12-04", "issue": 880},
            "factset": {"ok": True, "as_of": "2026-12-04",
                        "quality": {"net_margin_pct": 14.9}},
        }
        parsed = ue.parse_lseg(LSEG_TEXT)
        new_lseg = ue.build_lseg_block(
            parsed, self.HISTORY, "url", date(2026, 12, 11), issue=881
        )
        merged = ue.merge_payload(old, lseg=new_lseg, fs=None)
        self.assertEqual(merged["factset"], old["factset"])
        self.assertEqual(merged["lseg"]["as_of"], "2026-12-11")
        self.assertNotEqual(merged["updated_utc"], old["updated_utc"])
        self.assertEqual(merged["indicators"]["direction"]["status"], "green")
        self.assertEqual(merged["indicators"]["breadth"]["label_zh"], "边际转弱")
        self.assertEqual(merged["indicators"]["overall"]["label_zh"], "边际走弱")
        self.assertEqual(merged["as_of"], "2026-12-11")


class TestDemoSection(unittest.TestCase):
    PAYLOAD = {
        "lseg": {
            "ok": True,
            "as_of": "2026-12-11",
            "direction": {
                "forward_eps_4q": 408.13,
                "chg_3m_pct": 7.04,
                "chg_6m_pct": 15.93,
                "forward_pe": 17.3,
            },
            "breadth": {
                "revisions_up": 427,
                "revisions_down": 351,
                "revision_ratio": 1.22,
                "ratio_4w": 1.87,
            },
        },
        "factset": {
            "ok": True,
            "as_of": "2026-12-11",
            "quality": {
                "quarter_label": "Q4 2026",
                "net_margin_pct": 15.0,
                "prior_q_pct": 15.1,
                "delta_pp": -0.1,
                "yoy_pct": 13.3,
                "avg_5y_pct": 12.6,
                "guidance_pos": 57,
                "guidance_neg": 53,
            },
        },
        "indicators": {
            "direction": {"status": "green", "label_zh": "上修"},
            "breadth": {"status": "amber", "label_zh": "边际转弱"},
            "quality": {"status": "amber", "label_zh": "持平"},
            "overall": {"status": "amber", "label_zh": "边际走弱"},
        },
    }

    def test_missing_payload_does_not_crash(self):
        import build_demo

        html = build_demo.earnings_cards({})
        self.assertIn("尚未接入", html)

    def test_source_line_marks_stale(self):
        import build_demo
        from datetime import date, timedelta

        old = (date.today() - timedelta(days=30)).isoformat()
        text, cls = build_demo._earn_source("LSEG", old)
        self.assertIn("停更", text)
        self.assertEqual(cls, "bad")

    def test_full_payload_renders_values(self):
        import build_demo

        html = build_demo.earnings_cards(self.PAYLOAD)
        for token in ("$408.13", "+7.0%", "+15.9%", "1.22", "1.87", "15.0%"):
            self.assertIn(token, html)
        self.assertNotIn("2026-12-11 · 2026-12-11", html)


class TestLayerLayout(unittest.TestCase):
    def test_verdict_rows_carry_layer_status(self):
        import build_demo

        liq = {"label": "中性偏紧", "cls": "amber", "text": "水位高、方向抽水"}
        pos = {"label": "高位回落", "cls": "amber", "text": "杠杆回落"}
        html = build_demo.verdict_rows(TestDemoSection.PAYLOAD, liq, pos)
        for token in ("盈利 · 目的地", "流动性 · 潮汐", "仓位 · 风速",
                      "边际走弱", "中性偏紧", "高位回落"):
            self.assertIn(token, html)
        self.assertIn("3M +7.0%", html)
        self.assertIn("1.22", html)

    def test_verdict_rows_without_earnings(self):
        import build_demo

        liq = {"label": "中性偏紧", "cls": "amber", "text": "水位高"}
        pos = {"label": "高位回落", "cls": "amber", "text": "杠杆回落"}
        html = build_demo.verdict_rows({}, liq, pos)
        self.assertIn("无数据", html)
        self.assertIn("尚未接入", html)

    def test_layer_section_header(self):
        import build_demo

        html = build_demo.layer_section(2, "<article>card</article>")
        self.assertIn("LAYER 02", html)
        self.assertIn("流动性 · 潮汐", html)
        self.assertIn("几个月", html)
        self.assertNotIn("layer-grid two", html)

        two = build_demo.layer_section(3, "x", two=True)
        self.assertIn("LAYER 03", two)
        self.assertIn("layer-grid two", two)

    def test_build_layers_orders_the_three_layers(self):
        import build_demo

        cards = [
            '<article data-c="liq-1">央行方向</article>',
            '<article data-c="liq-2">美元</article>',
            '<article data-c="liq-3">信用条件</article>',
            '<article data-c="pos-1">仓位与 OI</article>',
            '<article data-c="pos-2">市场广度</article>',
        ]
        html = build_demo.build_layers(cards, TestDemoSection.PAYLOAD)
        for token in ("LAYER 01", "LAYER 02", "LAYER 03"):
            self.assertIn(token, html)
        i1, i2, i3 = (html.index(t) for t in ("LAYER 01", "LAYER 02", "LAYER 03"))
        self.assertLess(i1, i2)
        self.assertLess(i2, i3)
        self.assertLess(html.index("$408.13"), i2)
        self.assertGreater(html.index("央行方向"), i2)
        self.assertLess(html.index("央行方向"), i3)
        self.assertGreater(html.index("市场广度"), i3)
        self.assertIn("layer-grid two", html)

    def test_template_uses_single_layers_placeholder(self):
        import build_demo

        self.assertIn("<!--LAYERS-->", build_demo.HTML_TEMPLATE)
        self.assertNotIn("<!--CARDS-->", build_demo.HTML_TEMPLATE)
        self.assertNotIn("<!--EARNINGS-->", build_demo.HTML_TEMPLATE)


class TestDiscovery(unittest.TestCase):
    def test_no_candidates_when_latest_issue_is_current(self):
        self.assertEqual(ue.candidate_issues(881, date(2026, 12, 14)), [])

    def test_picks_next_issue_when_published(self):
        self.assertEqual(ue.candidate_issues(881, date(2026, 12, 18)), [882])

    def test_overdue(self):
        old = {
            "lseg": {"as_of": "2026-12-01"},
            "factset": {"as_of": "2026-12-01"},
        }
        self.assertTrue(ue._overdue(old, date(2026, 12, 20)))
        self.assertFalse(ue._overdue(old, date(2026, 12, 11)))
        self.assertTrue(ue._overdue({}, date(2026, 12, 11)))


if __name__ == "__main__":
    unittest.main()
