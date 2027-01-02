"""ランキングと HTML 生成のテスト。データは samples/sample_products.json(架空)だけを使う。

ページに必ず載せるもの(PR表記・クレジット・取得日時・「価格は変動します」)が
全ページに入っているかも確かめる。
"""
import csv
import json
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tanka.build import SITE, build, build_guides  # noqa: E402

SAMPLE = json.loads((ROOT / "samples/sample_products.json").read_text("utf-8"))


# 入学準備に入れた楽天リンクの本数。設定から数える。0本(入れる前)か9本(全部)だけを許す(test_nyugaku_links)
NYUGAKU_LINKS = len(re.findall(r"rakuten_url: https", (ROOT / "config/guides/nyugaku.yaml").read_text("utf-8")))
# 進級準備も同じ。0本か14本(全部)だけを許す(test_shinkyu_links)
SHINKYU_LINKS = len(re.findall(r"rakuten_url: https", (ROOT / "config/guides/shinkyu.yaml").read_text("utf-8")))
AD_NOTE = '<p class="guide-note ad-note">「楽天市場で探す」は広告</p>'


def assert_short_page(tc, main, n, links=0):
    """短い形の決まり:すぐ一覧が始まり、1品目1行(3つの短い言葉)で、文字を増やさない。値段は「目安」とことわる。"""
    tc.assertEqual(main.count('type="checkbox"'), n)
    tc.assertEqual(main.count('<p class="facts">'), n)
    tc.assertLess(len(re.sub(r"<[^>]+>|\s", "", main)), 1000)
    # 広告の説明は、リンクがあるページだけに要る決まりの文。一覧までの長さには数えない
    tc.assertEqual(main.count(AD_NOTE), 1 if links else 0)
    top = main[:main.find('type="checkbox"')].replace(AD_NOTE, "")
    tc.assertLess(len(re.sub(r"<[^>]+>|\s", "", top)), 60)
    for f in re.findall(r'<p class="facts">(.+?)</p>', main):
        cells = re.findall(r"<span>([^<]+)</span>", f)
        tc.assertIn(len(cells), (2, 3))
        tc.assertLessEqual(sum(map(len, cells)), 28)
    tc.assertEqual(main.count('<span class="fl">'), n)   # 折り返した行の終わりに「|」を残さないための囲み(12/27)
    tc.assertNotRegex(main, r"最安|お得|おすすめ|必ず|安心|一番|使ってみ|愛用|うちの|娘")
    tc.assertIn("目安です", main)
    ids = re.findall(r'<input type="checkbox" id="([^"]+)"', main)
    tc.assertEqual(len(set(ids)), n)                 # 説明の行を押しても、その品目に印が付く
    tc.assertEqual(re.findall(r'<label for="([^"]+)"', main), ids)
    tc.assertEqual(main.count("entry-link"), links)  # 楽天リンクの本数(まだ作っていないページは0)


class RenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.out, cls.logs = base / "dist", base / "logs"
        cls.rankings = build(SAMPLE["items"], datetime.fromisoformat(SAMPLE["fetched_at"]),
                             cls.out, sample=True, log_dir=cls.logs)
        cls.pages = {p.relative_to(cls.out).as_posix(): p.read_text("utf-8")
                     for p in cls.out.rglob("*.html")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pages_exist(self):
        slugs = ("rice", "water-2l", "laundry-detergent", "toilet-paper", "tissue", "dish-detergent")
        self.assertEqual(set(self.pages), {"index.html", "about/index.html", "guides/nyuen/index.html", "guides/nyugaku/index.html", "guides/shinkyu/index.html", "guides/zaitaku/index.html"}
                         | {f"items/{s}/index.html" for s in slugs})
        self.assertTrue((self.out / "static/style.css").exists())

    def test_nav_short_names_and_current(self):
        """ナビは6品目すべて短い名前で並び、品目ページでは自分のリンクだけが aria-current になる。"""
        for path, html in self.pages.items():
            nav = re.search(r'<nav class="site-nav".*?</nav>', html, re.S).group(0)
            self.assertEqual(nav.count("<a "), 6, path)
            self.assertIn(">水 2L<", nav)
            self.assertNotIn("(詰め替え)", nav)
            cur = re.findall(r'href="[^"]*items/([^/"]+)/" aria-current="page"', nav)
            if path.startswith("items/"):
                self.assertEqual(cur, [path.split("/")[1]], path)
            else:
                self.assertEqual(cur, [], path)

    def test_legend_on_item_pages(self):
        """品目ページには表の前に「表の見かた」(実質価格・ポイント・単価・総量)があり、トップにはない。"""
        for path, html in self.pages.items():
            with self.subTest(page=path):
                has = '<dl class="legend"' in html
                if path.startswith("items/"):
                    self.assertTrue(has)
                    self.assertLess(html.find('class="legend"'), html.find('<table class="rank"'))
                    for word in ("実質価格", "ポイント", "〇あたり", "総量"):
                        self.assertIn(f"<dt>{word}</dt>", html)
                    self.assertNotIn("最安", html[html.find('class="legend"'):html.find("</dl>")])
                else:
                    self.assertFalse(has)

    def test_top_cards_show_basis(self):
        """トップの各カードに、1位の総量の読み取り根拠と、カードの計算の短い説明がある。断定(最安)はしない。"""
        html = self.pages["index.html"]
        self.assertIn('class="card-guide"', html)
        self.assertEqual(html.count('class="card"'), html.count('class="card-basis"'))
        self.assertIn("総量の根拠:", html)
        self.assertRegex(html, r'card-basis">総量の根拠:[^<]*= ')
        self.assertNotIn("最安", html)

    def test_required_notices_on_every_page(self):
        for path, html in self.pages.items():
            with self.subTest(page=path):
                # 上部に PR 表記(本文より前)
                pr = html.find(SITE["pr_text"])
                self.assertGreater(pr, 0)
                self.assertLess(pr, html.find("<main>"))
                self.assertIn('class="pr-badge">PR<', html)
                # フッターに楽天ウェブサービスのクレジット
                self.assertIn('href="https://webservice.rakuten.co.jp/"', html[html.find("<footer"):])
                # 取得日時と価格の注意書き
                self.assertIn("2026-12-14 06:00", html)
                self.assertIn(SITE["price_note"], html)
                # 注意書きの文は「。」で終わる(句点の付け忘れがない)
                self.assertNotIn(SITE["price_note"] + "<", html)
                # 見本は検索エンジンに載せない・見本と明記
                self.assertIn('name="robots" content="noindex"', html)
                self.assertIn("架空のデータ", html)

    def test_table_note_next_to_prices(self):
        html = self.pages["items/water-2l/index.html"]
        for m in re.finditer(r'<div class="table-wrap"', html):
            before = html[max(0, m.start() - 300):m.start()]
            self.assertIn("取得日時", before)
            self.assertIn(SITE["price_note"], before)

    def test_ranking_sorted_and_filtered(self):
        water = next(r for r in self.rankings if r.item["slug"] == "water-2l")
        rows = water.tables[0]["rows"]
        prices = [r.unit_price for r in rows]
        self.assertEqual(prices, sorted(prices))
        self.assertEqual([r.rank for r in rows], list(range(1, len(rows) + 1)))
        names = [r.name for r in rows]
        self.assertNotIn("見本のミネラルウォーター 2リットル 9本入り", names)  # レビュー9件
        self.assertNotIn("見本のミネラルウォーター 2L×12本", names)           # 外れ値
        self.assertTrue(all(r.review_count >= 10 for r in rows))
        # 実質価格 = 価格 − 価格×倍率 の確認(10倍の商品)
        top = next(r for r in rows if r.name == "見本の天然水 2L×12本")
        self.assertAlmostEqual(top.effective, 2080 - 208)
        self.assertAlmostEqual(top.unit_price, (2080 - 208) / 24)

    def test_toilet_alt_table(self):
        tp = next(r for r in self.rankings if r.item["slug"] == "toilet-paper")
        self.assertEqual([t["unit"] for t in tp.tables], ["m", "roll"])
        self.assertIn("1ロールあたり(別表)", self.pages["items/toilet-paper/index.html"])

    def test_laundry_ml_and_g_not_mixed(self):
        ld = next(r for r in self.rankings if r.item["slug"] == "laundry-detergent")
        self.assertEqual([t["unit"] for t in ld.tables], ["ml", "g"])
        ml = {r.name for r in ld.tables[0]["rows"]}
        g = {r.name for r in ld.tables[1]["rows"]}
        self.assertFalse(ml & g)
        self.assertIn("見本の粉末洗剤 1.5kg×4箱", g)
        self.assertIn("見本の液体洗剤 つめかえ用 2.0L", ml)

    def test_alt_note_is_for_readers(self):
        html = self.pages["items/laundry-detergent/index.html"]
        self.assertIn("1gあたり(別表)", html)
        self.assertIn("mlの商品と混ぜずに", html)
        # 運営のメモ(items.yaml の note)は画面に出さない
        for r in self.rankings:
            if r.item.get("note"):
                self.assertNotIn(r.item["note"], self.pages[f"items/{r.item['slug']}/index.html"])

    def test_top_n_wording(self):
        # 掲載が10件未満の表でも「上位10件まで」(表の件数を上位N件と書かない)
        html = self.pages["items/laundry-detergent/index.html"]
        self.assertIn("上位10件まで", html)
        self.assertNotRegex(html, r"上位[1-9]件")

    def test_tissue_sheets_converted(self):
        ts = next(r for r in self.rankings if r.item["slug"] == "tissue")
        self.assertEqual([t["unit"] for t in ts.tables], ["組"])
        row = next(r for r in ts.tables[0]["rows"] if r.name == "見本のティッシュ 160組 60箱")
        self.assertEqual(row.total, 9600)

    def test_every_item_has_rows(self):
        for r in self.rankings:
            with self.subTest(item=r.item["slug"]):
                self.assertTrue(r.tables and r.tables[0]["rows"])

    def test_excluded_summary_on_item_pages(self):
        for r in self.rankings:
            summary = r.excluded_summary()
            self.assertEqual(sum(n for _, n in summary), len(r.excluded))
            self.assertTrue(all(n > 0 for _, n in summary))
            html = self.pages[f"items/{r.item['slug']}/index.html"]
            if summary:
                self.assertIn("外した理由と件数", html)
                for label, n in summary:
                    self.assertRegex(html, rf"<th scope=\"row\">{label}</th><td>{n}件</td>")
            else:
                self.assertNotIn("外した理由と件数", html)
        self.assertTrue(any(r.excluded_summary() for r in self.rankings))

    def test_tips_on_item_pages(self):
        """品目ページには表のあと・計算のしかたの前に「比べるときの注意」があり、断定の言葉を使わない。"""
        for path, html in self.pages.items():
            with self.subTest(page=path):
                if not path.startswith("items/"):
                    self.assertNotIn("比べるときの注意", html)
                    continue
                m = re.search(r'<section class="tips">(.*?)</section>', html, re.S)
                self.assertIsNotNone(m)
                self.assertGreaterEqual(m.group(1).count("<li>"), 1)
                for word in ("最安", "お得", "おすすめ", "一番", "必ず"):
                    self.assertNotIn(word, m.group(1))
                self.assertLess(html.index('class="tips"'), html.index('class="method"'))
                self.assertGreater(html.index('class="tips"'), html.index("<table"))

    def test_toilet_paper_shows_ply(self):
        """トイレットペーパーの表は、商品名にあるシングル/ダブルを総量の欄に出し、書いていない商品には出さない。"""
        html = self.pages["items/toilet-paper/index.html"]
        cells = re.findall(r'<td class="basis">(.*?)</td>', html, re.S)
        plies = [c for c in cells if 'class="ply"' in c]
        self.assertTrue(any("ダブル" in c for c in plies))
        self.assertTrue(any("シングル" in c for c in plies))
        self.assertTrue(any('class="ply"' not in c for c in cells))
        self.assertIn("シングルとダブルを分けずに", html)
        # ほかの品目には出ない
        self.assertNotIn('class="ply"', self.pages["items/water-2l/index.html"])

    def test_detergent_shows_concentrate(self):
        """洗剤の表は、商品名の「濃縮」「超濃縮」を総量の欄に出す。書いていない商品・他の品目には出さない。"""
        for slug, word in (("laundry-detergent", "超濃縮"), ("dish-detergent", "濃縮")):
            html = self.pages[f"items/{slug}/index.html"]
            cells = re.findall(r'<td class="basis">(.*?)</td>', html, re.S)
            marked = [c for c in cells if 'class="concentrate"' in c]
            self.assertEqual(len(marked), 1, slug)
            self.assertIn(f">{word}(商品名の表記)<", marked[0])
            self.assertTrue(any('class="concentrate"' not in c for c in cells))
            self.assertIn("「総量」の欄に出しています", html)
        for slug in ("water-2l", "toilet-paper", "rice", "tissue"):
            self.assertNotIn('class="concentrate"', self.pages[f"items/{slug}/index.html"])

    def test_unparsed_csv(self):
        with (self.logs / "unparsed_sample.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        kinds = {(r["item"], r["kind"]) for r in rows}
        self.assertIn(("water-2l", "unparsed"), kinds)
        self.assertIn(("water-2l", "filter"), kinds)
        self.assertTrue(any("送料別" in r["reason"] for r in rows))
        self.assertTrue(any("中央値" in r["reason"] for r in rows))

    def test_links_and_escape(self):
        html = self.pages["items/water-2l/index.html"]
        # 商品リンクは広告リンクとして sponsored を付ける
        for a in re.findall(r'<a href="https://example\.invalid[^>]*>', html):
            self.assertIn('rel="sponsored noopener"', a)
        # 商品名に < などが来てもエスケープされる
        from tanka.build import _env
        t = _env(ROOT).from_string("{{ x }}")
        self.assertEqual(t.render(x="<b>"), "&lt;b&gt;")

    def test_about_page(self):
        html = self.pages["about/index.html"]
        main = html[html.find("<main>"):html.find("</main>")]
        for h in ("PR表記について", "計算方法", "免責事項", "運営者"):
            self.assertIn(f"<h2>{h}</h2>", main)
        self.assertNotIn("準備中です。</p>", main)          # 旧い仮の文が残っていない
        # 運営者の表記とお問い合わせ(GitHub の Issues)
        self.assertIn("わが家のじゅんび 運営者(個人)", main)
        self.assertIn('href="https://github.com/kurashino-lab/wagaya-no-junbi/issues"', main)
        self.assertNotIn("準備中です", main)
        # 6品目すべての単位が載る(items.yaml から)
        for name in ("お米", "ミネラルウォーター", "洗濯洗剤", "トイレットペーパー", "ティッシュ", "食器用洗剤"):
            self.assertIn(name, main)
        # 条件の数字は設定・コードから(文に直書きしない)
        self.assertIn("レビューが10件未満", main)
        self.assertIn("上位10件", main)
        self.assertIn("中央値の3倍以上", main)
        # タブの題名:/about/ を「単価ランキング」と呼ばない。品目ページは「〇〇の単価ランキング」
        self.assertIn("<title>このサイトについて | わが家のじゅんび</title>", html)
        self.assertTrue(any("の単価ランキング | わが家のじゅんび</title>" in h
                            for k, h in self.pages.items() if k.startswith("items/")))
        # ポイントの計算例が calc.effective_price と一致する(倍率1倍=1%)
        from tanka.calc import effective_price
        self.assertEqual(effective_price(3000, 5), 2850)
        self.assertIn("3,000円でポイント5倍なら、付与ポイントは150ポイント、実質価格は2,850円", main)
        # 断定・体験談の言葉を使わない
        self.assertNotRegex(main, r"最安値保証|必ず安い|使ってみ|愛用|おすすめ")

    def test_guide_page(self):
        """読みもの「入学準備チェックリスト」:値段・断定・体験談なし、学校の案内を先に確かめる文、
        リンクは rakuten_url があるときだけ、全ページのフッターから行ける。"""
        html = self.pages["guides/nyugaku/index.html"]
        main = html[html.find("<main>"):html.find("</main>")]
        self.assertIn("<title>小学校の入学準備はいつから?15品目のチェックリスト(2027年春) | わが家のじゅんび</title>", html)
        # 読みやすさ:説明文を置かず、1品目1行(いつ・学校の決まり・値段)。文字を増やさない
        assert_short_page(self, main, 15, links=NYUGAKU_LINKS)
        # 「先に買わない物」には買うリンクを置かない(関門2 12/24)
        import yaml
        g = yaml.safe_load((ROOT / "config/guides/nyugaku.yaml").read_text("utf-8"))
        self.assertEqual({e["link"] for e in g["groups"][2]["entries"]}, {"none"})
        for path, page in self.pages.items():
            with self.subTest(page=path):
                foot = page[page.find("<footer"):]
                self.assertRegex(foot, r'href="(\./|\.\./|\.\./\.\./)guides/nyugaku/">入学準備</a>')

    def test_shinkyu_guide_page(self):
        """進級の準備:入学準備と同じ短い形。学年は目安として書き、学年の早い順に並べる。"""
        html = self.pages["guides/shinkyu/index.html"]
        main = html[html.find("<main>"):html.find("</main>")]
        self.assertIn("<title>進級準備チェックリスト 春休みに見直す物(小学生) | わが家のじゅんび</title>", html)
        assert_short_page(self, main, 17, links=SHINKYU_LINKS)
        self.assertNotRegex(main, r"\d年生(から|で)使います")
        self.assertIn("学校の案内を優先してください", main)
        self.assertIn("小学校学習指導要領(平成29年告示)", main)      # 学年の目安の根拠
        names = ["三角定規", "コンパス", "習字セット", "絵の具セット", "リコーダー", "国語辞典", "分度器", "漢字辞典", "裁縫セット", "彫刻刀"]
        pos = [main.find(f'class="entry-name">{n}<') for n in names]
        self.assertGreater(pos[0], 0)
        self.assertEqual(pos, sorted(pos))
        self.assertEqual(main.count("学校による</span>"), 4)          # 案内の数が少ない物は言い切らない
        self.assertEqual(main.count("<span>学年は学校で違う</span>"), 1)           # 裏付けのない彫刻刀は学年を書かない
        for path, page in self.pages.items():
            with self.subTest(page=path):
                foot = page[page.find("<footer"):]
                self.assertRegex(foot, r'guides/nyugaku/">入学準備</a><span class="sep">/</span><a href="[./]*guides/shinkyu/">進級準備</a>')

    def test_zaitaku_guide_page(self):
        """読みもの「在宅ワークの作業環境チェックリスト」:見出しが学校向けのままにならない、値段・断定・体験談・
        体への効果・運営者の仕事の話なし、フッターの3番目から行ける。"""
        html = self.pages["guides/zaitaku/index.html"]
        main = html[html.find("<main>"):html.find("</main>")]
        self.assertIn("<title>在宅ワークの作業環境チェックリスト | わが家のじゅんび</title>", html)
        for h in ("画面と入力", "机まわり", "つなぐ物・オンライン会議", "仕事の勉強に使う本"):
            self.assertIn(f"<h2>{h}</h2>", main)
        n = main.count('type="checkbox"')
        self.assertEqual(n, 14)
        self.assertEqual(main.count("<b>買う前に家で確かめること:</b>"), n)
        self.assertNotIn("学校", main)
        self.assertNotRegex(main, r"\d[\d,]*円|最安|お得|おすすめ|必ず|絶対|安心|一番|使ってみ|愛用|うちの|娘")
        self.assertNotRegex(main, r"疲れ|腰痛|肩こり|目にやさしい|姿勢|勤務先|私|筆者")
        self.assertNotIn("entry-link", main)
        for path, page in self.pages.items():
            with self.subTest(page=path):
                foot = page[page.find("<footer"):]
                self.assertRegex(foot, r'guides/shinkyu/">進級準備</a><span class="sep">/</span><a href="[./]*guides/zaitaku/">在宅ワーク</a>')

    def test_guide_pages_common(self):
        """関門2(12/23)の指摘の再発防止:取得日時が何の日時か分かる、印の説明が一覧より前、文の間に空白がない、
        1ページの中で品名が重ならない。価格のあるページには取得日時が残る。"""
        import re
        for path, page in self.pages.items():
            with self.subTest(page=path):
                if not path.startswith("guides/"):
                    self.assertIn('<p class="fetched">データ取得日時:', page)
                    continue
                self.assertIn('<p class="fetched">比較ページの価格の取得日時:', page)
                self.assertIn("印は保存されず", page)
                if "zaitaku" in path:
                    self.assertIn('<p class="guide-kind">読みもの</p>', page)
                    self.assertLess(page.find("印は保存されず"), page.find('type="checkbox"'))
                self.assertNotRegex(page, r"。[ \u3000]+[^\s<]")
                names = re.findall(r'class="entry-name">([^<]+)<', page)
                self.assertEqual(len(names), len(set(names)))

    def test_guide_link_only_when_url_set(self):
        import yaml
        from tanka.build import _env
        g = yaml.safe_load((ROOT / "config/guides/nyugaku.yaml").read_text("utf-8"))
        for e in (e for x in g["groups"] for e in x["entries"]):
            e["rakuten_url"] = None
        g["groups"][0]["entries"][0]["rakuten_url"] = "https://example.com/x"
        html = _env(ROOT).get_template("guide_short.html").render(
            site=SITE, sample=True, fetched_at="x", nav=[], guides=[], root="../../", page_title="t", g=g)
        self.assertEqual(html.count('<span class="visually-hidden">ランドセルを</span>楽天市場で探す</a>'), 1)
        self.assertEqual(html.count("entry-link"), 1)
        self.assertIn('rel="sponsored noopener"', html)

    def test_button_words(self):
        """楽天のボタンに見える文は、どのページも「楽天市場で探す」だけ(確認用の点線の枠も同じ)"""
        with tempfile.TemporaryDirectory() as t:
            for preview in (False, True):
                out = Path(t) / str(preview)
                build_guides(out, preview=preview)
                seen = []
                for p in out.rglob("*.html"):
                    html = p.read_text("utf-8")
                    for a in re.findall(r'<a [^>]*sponsored[^>]*>(.*?)</a>|<(?:span|p) class="link-slot">(.*?)</(?:span|p)>', html, re.S):
                        seen.append(re.sub(r'<span class="visually-hidden">.*?</span>', "", a[0] or a[1]).strip())
                self.assertGreater(len(seen), 30)
                self.assertEqual(set(seen), {"楽天市場で探す"})

    def test_no_keys_in_output(self):
        for html in self.pages.values():
            self.assertNotRegex(html, r"(?i)applicationId|accessKey|affiliateId|RAKUTEN_")


class GuidesOnlyTest(unittest.TestCase):
    """--guides:楽天APIなしで公開する形。架空のランキングが混ざらないこと。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "dist"
        build_guides(cls.out)
        cls.pages = {p.relative_to(cls.out).as_posix(): p.read_text("utf-8") for p in cls.out.rglob("*.html")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pages(self):
        self.assertEqual(set(self.pages), {"index.html", "about/index.html",
                                           "guides/nyuen/index.html", "guides/nyugaku/index.html", "guides/shinkyu/index.html", "calc/index.html", "404.html",
                                           "cost/index.html", "lessons/index.html", "homework/index.html", "masu/index.html", "shindan/index.html",
                                           *(f"shindan/{t}/index.html" for t in ("zero", "choi", "shikkari", "yama"))})
        top = self.pages["index.html"]        # 入口は、しんだん、リスト3つ、2つずつの道具4つ
        main = top[top.find("<main>"):top.find("</main>")]
        self.assertEqual(re.findall(r'href="([^"]+)"', main), ["./shindan/", "guides/nyuen/", "guides/nyugaku/", "guides/shinkyu/", "./cost/", "./lessons/", "./masu/", "./homework/"])
        self.assertEqual(re.findall(r"<h3 class=\"small-head\">(.+?)の道具</h3>", main), ["お金", "おうち学習"])
        self.assertNotIn("wide", main)
        for path, html in self.pages.items():       # 1つあたり計算は、ページだけ残して、どこからもリンクしない
            if path != "calc/index.html":
                self.assertNotIn('calc/"', html, path)
        self.assertEqual(self.pages["calc/index.html"].count("data-calc="), 2)

    def test_no_ranking_or_api_text(self):
        for path, html in self.pages.items():
            with self.subTest(page=path):
                self.assertNotRegex(html, r"items/|zaitaku|在宅|取得日時|Rakuten Developers|ウェブサービス|API|実質|ランキング|見本ページ|noindex")
                # 「お得」は、値段の差を確かめた「まとめ買いお得」の印だけ(持ち主の決定 2027-01-02)
                self.assertNotRegex(html.replace("まとめ買いお得", ""), r"最安|お得|おすすめ|必ず|娘|CEO|COO")
                if not path.startswith(("guides/", "cost/", "lessons/", "shindan/")):     # 値段の目安を載せるのは、読みものと、費用・習い事の道具だけ
                    self.assertNotRegex(html, r"\d[\d,]*円")
                self.assertGreater(html.find(SITE["pr_text"]), 0)
                self.assertLess(html.find(SITE["pr_text"]), html.find("<main>"))

    def test_internal_links_exist(self):
        for path, html in self.pages.items():
            for href in re.findall(r'href="([^"#]+)"', html):
                if href.startswith("http"):
                    continue
                href = href.split("#")[0]
                target = self.out / href.lstrip("/") if href.startswith("/") else (self.out / path).parent / href
                href = href or "/"
                target = target / "index.html" if href.endswith("/") else target
                self.assertTrue(target.exists(), f"{path}: {href}")

    def _root_with(self, tmp, **entry):
        import shutil
        import yaml
        root = Path(tmp)
        for d in ("templates", "static", "config"):
            shutil.copytree(ROOT / d, root / d)
        p = root / "config/guides/nyugaku.yaml"
        g = yaml.safe_load(p.read_text("utf-8"))
        g["groups"][0]["entries"][0].update(entry)
        p.write_text(yaml.safe_dump(g, allow_unicode=True), "utf-8")
        return root

    def test_item_link_and_criteria(self):
        """商品1点のリンクがあるときだけ、選び方の基準を /about/ に出す。"""
        self.assertNotIn("商品の例の選び方", self.pages["about/index.html"])
        with tempfile.TemporaryDirectory() as t:
            root = self._root_with(t, link="item", rakuten_url="https://a.r10.to/test", rakuten_item="架空の商品")
            build_guides(root / "dist", root)
            page = (root / "dist/guides/nyugaku/index.html").read_text("utf-8")
            self.assertIn("架空の商品を</span>楽天市場で探す", page)
            self.assertIn("リンクは広告です", page)
            self.assertIn("商品の例の選び方", (root / "dist/about/index.html").read_text("utf-8"))

    def test_rejects_other_urls(self):
        ok = "https://a.r10.to/test"
        for bad in ({"rakuten_url": "https://bit.ly/x"}, {"rakuten_item": "リンクのない商品"},
                    {"link": "none", "rakuten_url": ok}, {"link": "item", "rakuten_url": ok},
                    {"link": "search", "rakuten_url": ok, "rakuten_item": "x"}, {"link": "shop"}):
            with tempfile.TemporaryDirectory() as t:
                root = self._root_with(t, **bad)
                with self.assertRaises(ValueError):
                    build_guides(root / "dist", root)

    def test_nyugaku_links(self):
        """入れ忘れ(9本のうち一部だけ)と、同じURLの重なりを見つける。"""
        self.assertIn(NYUGAKU_LINKS, (0, 9))
        urls = re.findall(r'href="(https://a\.r10\.to/[^"]+)"', self.pages["guides/nyugaku/index.html"])
        self.assertEqual((len(urls), len(set(urls))), (NYUGAKU_LINKS, NYUGAKU_LINKS))

    def test_shinkyu_links(self):
        """入れ忘れ(14本のうち一部だけ)、同じURLの重なり、入学準備と同じURLの使い回しを見つける。"""
        self.assertIn(SHINKYU_LINKS, (0, 14))
        find = lambda p: re.findall(r'href="(https://a\.r10\.to/[^"]+)"', self.pages[f"guides/{p}/index.html"])
        urls = find("shinkyu")
        self.assertEqual((len(urls), len(set(urls))), (SHINKYU_LINKS, SHINKYU_LINKS))
        self.assertFalse(set(urls) & set(find("nyugaku")))

    def test_link_slots_only_in_preview(self):
        """リンクの場所の印は確認用だけ。公開するページには出ない。リンクがないうちは「リンクは広告です」も出さない。"""
        page = self.pages["guides/nyugaku/index.html"]
        self.assertNotRegex(page, r"link-slot|リンクの場所|cloudflareinsights")
        (self.assertIn if NYUGAKU_LINKS else self.assertNotIn)("リンクは広告です", page)
        with tempfile.TemporaryDirectory() as t:
            build_guides(Path(t) / "dist", preview=True)
            pre = (Path(t) / "dist/guides/nyugaku/index.html").read_text("utf-8")
            shin = (Path(t) / "dist/guides/shinkyu/index.html").read_text("utf-8")
        self.assertEqual(shin.count('class="link-slot"'), 14 - SHINKYU_LINKS)
        self.assertEqual(pre.count('class="link-slot"'), 9 - NYUGAKU_LINKS)
        self.assertIn("noindex", pre)
        self.assertIn("分析タグの場所", pre)

    def test_site_name(self):
        """サイト名は「わが家のじゅんび」。古い名前をどこにも残さない。値段の説明がページと合う。"""
        for path in self.out.rglob("*"):
            if path.is_file() and path.suffix != ".png":
                for old in ("単価ラボ", "そろえ方", "soroe"):
                    self.assertNotIn(old, path.read_text("utf-8"), path.name)
        for path, html in self.pages.items():
            self.assertRegex(html, r"<title>([^<]+ \| )?わが家のじゅんび</title>", path)
            self.assertIn("&copy; わが家のじゅんび", html)
        self.assertNotIn("値段を載せていません", self.pages["about/index.html"])
        self.assertIn("<title>入園準備・小学校の入学準備・進級準備 | わが家のじゅんび</title>", self.pages["index.html"])   # タブと検索結果で中身が分かる
        desc = [re.search(r'name="description" content="([^"]+)"', self.pages[p])[1] for p in ("index.html", "about/index.html", "calc/index.html")]
        self.assertEqual(len(set(desc)), 3)

    def test_share_tags_and_sitemap(self):
        """リンクを送ったときの題・説明・画像と、検索に渡すページの一覧。404 と確認用には出さない。"""
        import struct
        site = SITE["url"]
        # 検索用の題と説明は <title> と説明文だけに使い、見出しと、送ったときに出る題は元のまま
        for path, title, head in (("guides/nyugaku", "小学校の入学準備はいつから?15品目のチェックリスト(2027年春)", "小学校の入学準備チェックリスト"),
                                  ("guides/shinkyu", "進級準備チェックリスト 春休みに見直す物(小学生)", "小学校の進級準備チェックリスト"),
                                  ("cost", "入学準備の費用はいくら?合計が出る無料シミュレーター", "入学準備の費用シミュレーター")):
            html = self.pages[f"{path}/index.html"]
            self.assertIn(f"<title>{title} | わが家のじゅんび</title>", html)
            self.assertIn(f'<meta property="og:title" content="{head}">', html)
            self.assertRegex(html, r'<meta name="description" content="[^"]*登録なしで使えます。">')
        locs = re.findall(r"<loc>([^<]+)</loc>", (self.out / "sitemap.xml").read_text("utf-8"))
        self.assertEqual((self.out / "robots.txt").read_text("utf-8"),
                         "User-agent: *\nAllow: /\n\nSitemap: https://wagaya-no-junbi.pages.dev/sitemap.xml\n")
        want = {site + p.removesuffix("index.html") for p in self.pages if p != "404.html" and not p.startswith("shindan/") or p == "shindan/index.html"}
        self.assertEqual((len(locs), set(locs)), (len(want), want))
        for path, html in self.pages.items():
            if path == "404.html":
                self.assertNotRegex(html, r"og:|canonical")
                continue
            url = site + path.removesuffix("index.html")
            main_url = site + "shindan/" if path.startswith("shindan/") else url       # タイプ別のページは、しんだんの本体を正とする
            self.assertIn(f'<link rel="canonical" href="{main_url}">', html)
            og = dict(re.findall(r'<meta property="(og:[^"]+)" content="([^"]*)">', html))
            self.assertEqual(og["og:url"], url)
            self.assertEqual(og["og:description"], re.search(r'name="description" content="([^"]+)"', html)[1])
            self.assertTrue(all(og.values()), path)
            png = (self.out / og["og:image"].removeprefix(site)).read_bytes()
            self.assertEqual(struct.unpack(">II", png[16:24]), (int(og["og:image:width"]), int(og["og:image:height"])))
        with tempfile.TemporaryDirectory() as t:
            build_guides(Path(t) / "dist", preview=True)
            self.assertFalse((Path(t) / "dist/sitemap.xml").exists())
            self.assertFalse((Path(t) / "dist/robots.txt").exists())
            self.assertNotIn("og:", (Path(t) / "dist/index.html").read_text("utf-8"))

    def test_analytics_tag(self):
        from unittest import mock
        import tanka.build as b
        with mock.patch.dict(b.SITE, analytics_token="dummy"), tempfile.TemporaryDirectory() as t:
            build_guides(Path(t) / "dist")
            for p in (Path(t) / "dist").rglob("*.html"):
                self.assertEqual(p.read_text("utf-8").count("cloudflareinsights"), 1)

    def test_draft_only_in_preview(self):
        """リメイクは公開のOK待ち:公開用には出さず、確認用にだけ出す。短い形で、店に順位を付けない。"""
        for path, page in self.pages.items():
            self.assertNotRegex(page, r"remake|リメイク", path)
        with tempfile.TemporaryDirectory() as t:
            build_guides(Path(t) / "dist", preview=True)
            html = (Path(t) / "dist/guides/remake/index.html").read_text("utf-8")
        main = html[html.find("<main>"):html.find("</main>")]
        self.assertEqual(main.count('type="checkbox"'), 11)          # 印は「見ること」だけ。値段と店の例には付けない
        self.assertIn('/11</span>', main)
        self.assertEqual(main.count('class="facts plain'), 8)
        for f in re.findall(r'class="facts plain grid">(.+?)</p>', main):   # 4店とも同じ5つを同じ順で(関門2 12/24)
            heads = [c.split(":")[0] for c in re.findall(r"<span>([^<]+)</span>", f)]
            self.assertEqual(heads[1:], ["期間", "送る送料", "ひび割れ", "取り消し"])
            self.assertIn("財布", heads[0])
        self.assertLess(main.find("作れる物と値段の目安"), main.find('id="progress"'))   # 印の数は、印のある一覧のすぐ上
        self.assertEqual(main.count('class="link-slot"'), 8)
        self.assertIn("順位ではありません", main)
        self.assertNotRegex(main, r"最安|お得|おすすめ|必ず|安心|一番|人気|頼んでみ|うちの|娘")
        self.assertLess(len(re.sub(r"<[^>]+>|\s", "", main)), 1150)
        self.assertTrue((self.out / "static/guide.js").exists())

    def test_nyuen_guide_page(self):
        """入園準備:1品目1行の短い形。リンクは13本(持ち物10・本3)そろっていて、ほかのページと同じURLを使い回さない。"""
        html, top = self.pages["guides/nyuen/index.html"], self.pages["index.html"]
        self.assertIn("入園・入学・進級の準備</h1>", top)
        find = lambda p: re.findall(r'href="(https://a\.r10\.to/[^"]+)"', self.pages[f"guides/{p}/index.html"])
        self.assertEqual(len(set(find("nyuen"))), 13)
        self.assertFalse(set(find("nyuen")) & set(find("nyugaku") + find("shinkyu")))
        main = html[html.find("<main>"):html.find("data-sim")]      # 下の「買う物の合計」は、別のテストで見る
        self.assertEqual(main.count('type="checkbox"'), 19)
        self.assertEqual(main.count('class="entry-link"'), 13)
        self.assertEqual(main.count('class="ic"'), 22)               # 絵の付け忘れがない
        self.assertNotRegex(main, r"最安|お得|おすすめ|必ず|安心|平均的な|足ります|使ってみ|(?<!お)うちの|娘")
        for f in re.findall(r'<span class="fl">(.+?)</span></label>', main):
            for w in re.findall(r"<span>([^<]+)", f):
                self.assertLessEqual(len(w), 20, w)
        # 本の組:持ち物の数(19)には入れない。リンクが1本でも欠けたら、組ごと公開のページに出さない
        self.assertIn("入園の前に読む本", main)
        # 習い事で使う物の8本も、ほかのページと使い回さない
        les = re.findall(r'href="(https://a\.r10\.to/[^"]+)"', self.pages["lessons/index.html"])
        self.assertEqual(len(set(les)), 8)
        self.assertFalse(set(les) & set(find("nyuen") + find("nyugaku") + find("shinkyu")))
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for d in ("templates", "static", "config"):
                shutil.copytree(ROOT / d, root / d)
            f = root / "config/guides/nyuen.yaml"
            f.write_text(f.read_text("utf-8").replace('"https://a.r10.to/hFfdJa"', "null"), "utf-8")
            build_guides(root / "out", root)
            self.assertNotIn("入園の前に読む本", (root / "out/guides/nyuen/index.html").read_text("utf-8"))
            build_guides(root / "out", root, preview=True)
            pre = (root / "out/guides/nyuen/index.html").read_text("utf-8").split("data-sim")[0]
        self.assertEqual((pre.count('class="link-slot"'), pre.count('type="checkbox"'), pre.count('class="ic"')), (1, 19, 22))


if __name__ == "__main__":
    unittest.main()
