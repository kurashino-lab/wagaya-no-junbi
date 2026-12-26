"""単価計算のテスト。商品名はすべて手で作った架空の例(楽天のデータではない)。

実行:.venv\\Scripts\\python -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tanka.calc import effective_price, split_outliers, unit_price  # noqa: E402
from tanka.parse import normalize, parse_quantity  # noqa: E402

ITEMS = {i["slug"]: i for i in yaml.safe_load((ROOT / "config/items.yaml").read_text("utf-8"))["items"]}

# (品目, 商品名, 期待する総量, 単位) — 読み取れるべきもの
OK_CASES = [
    ("water-2l", "天然水 2L×9本 送料無料", 18, "L"),
    ("water-2l", "ミネラルウォーター 2リットル 9本入り", 18, "L"),
    ("water-2l", "【送料無料】軟水 2L×6本×2ケース", 24, "L"),
    ("water-2l", "天然水 2L x 10本", 20, "L"),
    ("water-2l", "天然水 2,000ml×12本", 24, "L"),
    ("water-2l", "水 2L×6本 計12本", 24, "L"),            # 「計」の本数を正とする
    ("water-2l", "天然水 2ケース 2L×6本 計12本", 24, "L"),
    ("water-2l", "天然水 (2L×6本)×2箱", 24, "L"),
    ("water-2l", "天然水 2Lペットボトル×6本", 12, "L"),
    ("water-2l", "天然水 2L×12本(6本×2ケース)", 24, "L"),    # 言いかえを二重に掛けない
    ("water-2l", "天然水 2L (6本×2ケース) 12本", 24, "L"),
    ("water-2l", "天然水 2L 24本 1本あたり98円", 48, "L"),
    ("water-2l", "【9本】天然水 2L×9本", 18, "L"),
    ("rice", "令和6年産 コシヒカリ 5kg", 5, "kg"),
    ("rice", "お米 10kg(5kg×2袋)", 10, "kg"),
    ("rice", "ブレンド米 5キロ 精米", 5, "kg"),
    ("laundry-detergent", "液体洗剤 詰め替え 1,160g×6個", 6960, "g"),
    ("laundry-detergent", "液体洗剤 つめかえ 超特大 1.5L×4袋", 6000, "ml"),
    ("laundry-detergent", "洗濯洗剤 詰替 900ml 6個セット", 5400, "ml"),
    ("dish-detergent", "食器用洗剤 詰め替え 770ml×6個", 4620, "ml"),
    ("dish-detergent", "台所用洗剤 つめかえ用 4L", 4000, "ml"),
    ("laundry-detergent", "洗剤 詰替 1200ml 6個(3個×2)", 7200, "ml"),
    ("laundry-detergent", "洗剤 詰替 850g 2個パック×3", 5100, "g"),
    ("laundry-detergent", "洗剤 詰替 1200ml 6点セット", 7200, "ml"),
    ("laundry-detergent", "洗剤 詰替 1200ml 2個以上で送料無料", 1200, "ml"),
    ("tissue", "ティッシュ 150組 10箱(5箱×2)", 1500, "組"),
    ("tissue", "ティッシュ 200組 5箱パック×10", 10000, "組"),
    ("tissue", "ティッシュ 150組×60箱 箱サイズ約115×228×50mm", 9000, "組"),
    ("tissue", "ティッシュ 150組 5箱入 ×12パック", 9000, "組"),
    ("tissue", "ボックスティッシュ 160組(320枚)×60箱", 9600, "組"),
    ("tissue", "ティッシュペーパー 400枚×5箱", 1000, "組"),
    ("toilet-paper", "トイレットペーパー 12ロール×8パック 30m ダブル", 2880, "m"),
    ("toilet-paper", "トイレットペーパー シングル 1ロール60m 18ロール×4パック", 4320, "m"),
    ("toilet-paper", "トイレットペーパー 96ロール 長さ不明", 96, "roll"),
]

# 読み取れないはず(推測しない)→ unparsed.csv 行き
NG_CASES = [
    ("water-2l", "天然水 選べる 2L×9本 / 500ml×24本"),      # 量が複数
    ("water-2l", "天然水 お徳用 2ケース 2L×6本"),           # ケース数の位置が不明
    ("water-2l", "ミネラルウォーター 送料無料"),             # 量なし
    ("water-2l", "天然水 2L×1本"),                         # 範囲外(2L)
    ("rice", "お米 30kg×2袋"),                             # 範囲外(60kg)
    ("toilet-paper", "トイレットペーパー ダブル 長巻き"),     # ロール数なし
    ("laundry-detergent", "洗剤 1kg 500ml"),                # 液体と粉末が混在
    ("water-2l", "天然水 2L×8本+1本"),                      # 足し算
    ("rice", "米 2袋 5kg"),                                # 個数が量から離れている
    ("laundry-detergent", "【6個セット】洗剤 詰替 1200ml"),
    ("laundry-detergent", "洗剤 詰替 1200ml まとめ買い 6個"),
    ("laundry-detergent", "洗剤 詰替 1200ml(約3回分)×6"),
    ("laundry-detergent", "洗剤 詰替 1200ml×6個【6個セット】"),  # 言いかえか掛け算か不明
    ("dish-detergent", "食器用洗剤 詰替 770ml×2個/4個"),      # 選択肢
    ("tissue", "ティッシュ 150組 5箱入 計12パック"),          # 「計」の数え方が違う
    ("toilet-paper", "トイレットペーパー 8パック 12ロール 30m"),
    ("toilet-paper", "トイレットペーパー 12ロール 30m×8パック"),
]


class TestNormalize(unittest.TestCase):
    def test_fullwidth_and_times(self):
        self.assertEqual(normalize("２Ｌ×９本").strip(), "2L×9本")
        self.assertIn("2L×9", normalize("2L x 9本"))
        self.assertIn("2000ml", normalize("2,000ml"))


class TestParseOK(unittest.TestCase):
    def test_cases(self):
        for slug, name, total, unit in OK_CASES:
            with self.subTest(name=name):
                q = parse_quantity(name, ITEMS[slug])
                self.assertTrue(q.ok, q.reason)
                self.assertAlmostEqual(q.total, total)
                self.assertEqual(q.unit, unit)
                self.assertTrue(q.detail)

    def test_toilet_ply(self):
        q = parse_quantity("トイレットペーパー 12ロール×8パック 30m ダブル", ITEMS["toilet-paper"])
        self.assertEqual(q.extra["ply"], "ダブル")
        self.assertEqual(q.extra["rolls"], 96)

    def test_concentrate(self):
        q = parse_quantity("液体洗剤 超濃縮 詰め替え 950ml×6個", ITEMS["laundry-detergent"])
        self.assertTrue(q.ok)
        self.assertEqual(q.extra.get("concentrate"), "超濃縮")
        q = parse_quantity("食器用洗剤 濃縮 詰め替え 910ml×4個", ITEMS["dish-detergent"])
        self.assertEqual(q.extra.get("concentrate"), "濃縮")
        # 書いていない商品、show_concentrate のない品目には付けない
        self.assertNotIn("concentrate", parse_quantity("液体洗剤 詰め替え 2.0L", ITEMS["laundry-detergent"]).extra)
        self.assertNotIn("concentrate", parse_quantity("濃縮 天然水 2L×6本", ITEMS["water-2l"]).extra)

    def test_tissue_sheet_note(self):
        q = parse_quantity("ティッシュペーパー 400枚×5箱", ITEMS["tissue"])
        self.assertIn("2枚=1組", q.detail)

    def test_equivalent_detail_brackets(self):
        # 言いかえ(枚と組)は括弧の中だけ。箱数は括弧の外に出す(12/16 表示の崩れの修正)
        q = parse_quantity("ティッシュ 400枚(200組)×5箱", ITEMS["tissue"])
        self.assertAlmostEqual(q.total, 1000)
        self.assertEqual(q.detail, "400枚(200組) ×5箱 = 1,000組")
        q = parse_quantity("ボックスティッシュ 160組(320枚)×60箱", ITEMS["tissue"])
        self.assertEqual(q.detail, "160組(320枚) ×60箱 = 9,600組")

    def test_bare_count_gets_times_sign(self):
        # ×なしの個数は根拠の表示で「×」を補う。数値は変わらない(12/17 午後便)
        q = parse_quantity("見本のティッシュ 160組 60箱", ITEMS["tissue"])
        self.assertAlmostEqual(q.total, 9600)
        self.assertEqual(q.detail, "160組 ×60箱 = 9,600組")
        q = parse_quantity("天然水 2L 9本", ITEMS["water-2l"])
        self.assertEqual(q.detail, "2L ×9本 = 18L")


    def test_restated_count_detail(self):
        # 言いかえの個数は根拠にも出さない(12/22 午後便)
        q = parse_quantity("天然水 2L×12本(6本×2ケース)", ITEMS["water-2l"])
        self.assertEqual(q.detail, "2L ×12本 = 24L")
        q = parse_quantity("トイレットペーパー 12ロール 8パック 30m", ITEMS["toilet-paper"])
        self.assertEqual(q.detail, "12ロール ×8パック × 30m = 2,880m")


class TestParseNG(unittest.TestCase):
    def test_cases(self):
        for slug, name in NG_CASES:
            with self.subTest(name=name):
                q = parse_quantity(name, ITEMS[slug])
                self.assertFalse(q.ok, f"読めてしまった: {q.total}{q.unit} {q.detail}")
                self.assertTrue(q.reason)


class TestCalc(unittest.TestCase):
    def test_effective_price(self):
        self.assertAlmostEqual(effective_price(1000, 1), 990)
        self.assertAlmostEqual(effective_price(2000, 10), 1800)
        self.assertAlmostEqual(effective_price(500, 0), 500)

    def test_unit_price(self):
        # 2L×9本=18L、1,800円、ポイント1倍 → 1,782円 / 18L = 99円/L
        self.assertAlmostEqual(unit_price(1800, 1, 18), 99)

    def test_outliers(self):
        keep, drop = split_outliers([100, 110, 95, 105, 900, 10])
        self.assertEqual(drop, [4, 5])
        self.assertEqual(split_outliers([1, 1000]), ([0, 1], []))


if __name__ == "__main__":
    unittest.main()
