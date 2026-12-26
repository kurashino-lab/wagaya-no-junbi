"""1位の単価の推移グラフのテスト。架空の数字だけを使う。"""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tanka.build import run  # noqa: E402
from tanka.trend import LEFT, RIGHT, W, merge_today, trend_chart  # noqa: E402


class TrendTest(unittest.TestCase):
    def test_needs_two_days(self):
        self.assertIsNone(trend_chart([]))
        self.assertIsNone(trend_chart([("2026-12-14", 80.0)]))

    def test_positions_follow_dates_and_values(self):
        c = trend_chart([("2026-12-01", 80), ("2026-12-02", 90), ("2026-12-11", 70)])
        a, b, z = c["dots"]
        self.assertEqual((a["x"], z["x"]), (LEFT, W - RIGHT))
        self.assertAlmostEqual((b["x"] - a["x"]) / (z["x"] - a["x"]), 0.1, places=2)  # 欠けた日は詰めない
        self.assertLess(b["y"], a["y"])  # 高い単価ほど上
        self.assertLess(a["y"], z["y"])
        self.assertEqual(len(c["dots"]), 3)  # 値を補わない

    def test_flat_and_small_values(self):
        for v in (80.0, 0.123, 1234.0):
            c = trend_chart([("2026-12-01", v), ("2026-12-02", v)])
            texts = [t["text"] for t in c["yticks"]]
            self.assertEqual(len(texts), len(set(texts)), texts)  # 目盛りが同じ数字に丸まらない
            self.assertGreaterEqual(len(texts), 2)

    def test_keeps_last_90_days(self):
        c = trend_chart([("2026-01-01", 50), ("2026-12-13", 80), ("2026-12-14", 81)])
        self.assertEqual(c["start"], "12/13")

    def test_merge_today_replaces_same_day_and_drops_future(self):
        self.assertEqual(merge_today([("2026-12-13", 1.0), ("2026-12-14", 2.0), ("2026-12-15", 9.0)],
                                     "2026-12-14", 3.0), [("2026-12-13", 1.0), ("2026-12-14", 3.0)])

    def test_sample_and_fake_pages(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            rs, _ = run("sample", d / "s", log_dir=d / "l")
            for r in rs:
                html = (d / "s/items" / r.item["slug"] / "index.html").read_text("utf-8")
                self.assertEqual(html.count('class="line"'), len(r.tables))
                part = html[html.find('class="trend"'):html.find("<footer")]
                self.assertIn("縦軸は0から始めていません", part)
                self.assertNotIn("最安", part)
                for t in r.tables:  # グラフの最後の点 = 表の1位
                    self.assertAlmostEqual(t["trend"]["last"]["value"], t["rows"][0].unit_price)
            for day, lines in (("2026-12-15", 0), ("2026-12-16", 1)):
                run("fake", d / "f", history_dir=d / "h", log_dir=d / "l",
                    now=datetime.fromisoformat(day + "T06:00:00+09:00"))
                html = (d / "f/items/water-2l/index.html").read_text("utf-8")
                self.assertEqual(html.count('class="line"'), lines)
                self.assertEqual("2日分たまると" in html, not lines)


if __name__ == "__main__":
    unittest.main()
