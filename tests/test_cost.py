"""入学準備の費用シミュレーター:計算を、手で足した答えと照らす。公開用に混ざらないことも見る。"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tanka.build import build_guides  # noqa: E402
from tanka.cost import cost_page, price_range  # noqa: E402

NODE = shutil.which("node")


class PriceTest(unittest.TestCase):
    def test_price_range(self):
        for text, want in {"平均 約6万円": (60000, 60000), "平均 約6.2万円": (62000, 62000), "約1.5〜2万円": (15000, 20000), "約1,000〜3,000円": (1000, 3000), "合わせて約5,500円": (5500, 5500),
                           "3つで約3,000円": (3000, 3000), "例 約2,000円": (2000, 2000), "約5〜7万円": (50000, 70000),
                           "家にある物で": None, "値段も案内で": None}.items():
            self.assertEqual(price_range(text), want, text)
        for bad in ("3000円", "約3,000〜1,000円", "約1,000円と約2,000円", "約6.2円"):
            with self.assertRaises(ValueError):
                price_range(bad)


class CostPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pub, cls.pre = Path(cls.tmp.name) / "pub", Path(cls.tmp.name) / "pre"
        build_guides(cls.pub)
        build_guides(cls.pre, preview=True)
        cls.html = (cls.pre / "cost/index.html").read_text("utf-8")
        cls.main = cls.html[cls.html.find("<main>"):cls.html.find("</main>")]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_public_pages(self):
        """公開用にも道具4つが出る。確認用の印や、リンクの場所は混ざらない"""
        top = (self.pub / "index.html").read_text("utf-8")
        for n in ("cost", "lessons", "homework", "masu"):
            html = (self.pub / n / "index.html").read_text("utf-8")
            self.assertNotRegex(html, r"確認用|noindex|link-slot|店で値段を見る" if n != "cost" or "entry-link" not in html else r"確認用|noindex|link-slot", n)
            self.assertIn(f'href="./{n}/"', top)
        self.assertIn("noindex", self.html)

    def test_page(self):
        # 手計算(低め):40,000+1,500+1,000+5,500+5,000+3,300+1,000+1,800+1,500+2,000
        # (中くらい):62,000+2,100+2,000+5,500+5,000+5,100+1,500+3,300+2,000+2,700
        # (高め):65,000+3,500+3,300+5,500+5,000+8,000+2,800+4,700+2,500+3,500
        self.assertIn('id="cost-sum">約91,200円<', self.main)
        for n, t in (("低め", "62,600"), ("中くらい", "91,200"), ("高め", "103,800")):
            self.assertIn(f"<span>{n}<small>約{t}円</small></span>", self.main)
        self.assertIn("金額が未定:算数セット、お道具箱・クレヨン、連絡帳(合計に入っていません)", self.main)
        self.assertEqual(self.main.count("data-row"), 16)
        self.assertEqual(len(re.findall(r'type="checkbox"[^>]* checked>', self.main)), 13)
        self.assertEqual(len(re.findall(r'name="p[^"]+-t" value="1" checked>', self.main)), 9)     # 3つからえらべる品目
        # 楽天リンクを入れる前は「場所」、入れたあとはリンク。どちらでも合わせて9か所
        self.assertEqual(self.main.count('class="link-slot"') + self.main.count('class="entry-link"'), 9)
        self.assertNotRegex(self.main, r"最安|お得|おすすめ|必ず|安心|平均的な|足ります|使ってみ|愛用")
        ids = re.findall(r' id="([^"]+)"', self.html)
        self.assertEqual(len(ids), len(set(ids)))

    def test_tiers_follow_the_guide(self):
        """低め・高めは、入学準備のページの目安の下と上。片方だけ直したら、作るときに止まる"""
        def load():
            return (yaml.safe_load((ROOT / "config/cost.yaml").read_text("utf-8")),
                    yaml.safe_load((ROOT / "config/guides/nyugaku.yaml").read_text("utf-8")))
        cost_page(*load())
        for name, tiers in (("傘", [1500, 2000, 2600]), ("傘", [1500, 2500]), ("傘", [2000]), ("傘", [1500, 1500, 2500]), ("傘", []),
                            ("ランドセル", [40000, 60000, 65000]), ("算数セット", [2000])):
            c, g = load()
            c["tiers"][name] = tiers
            with self.assertRaises(ValueError, msg=f"{name} {tiers}"):
                cost_page(c, g)

    def test_same_price_on_all_pages(self):
        """入学・進級・入園のページの両方にある品目は、値段の目安が同じ(片方だけ直すのを防ぐ)"""
        def prices(slug):
            g = yaml.safe_load((ROOT / f"config/guides/{slug}.yaml").read_text("utf-8"))
            return {e["name"]: e["price"] for grp in g["groups"] for e in grp["entries"] if "price" in e}
        a, b, c = prices("nyugaku"), prices("shinkyu"), prices("nyuen")
        self.assertLessEqual({"上ばき", "お名前シール", "水筒"}, set(a) & set(c))
        for n in set(a) & set(c):
            self.assertEqual(a[n], c[n], n)
        both = set(a) & set(b)
        self.assertLessEqual({"上ばき", "体操服・紅白帽", "お名前シール"}, both)
        for n in both:
            self.assertEqual(a[n], b[n], n)

    def test_js_does_not_store_or_send(self):
        js = (ROOT / "static/cost.js").read_text("utf-8")
        self.assertNotRegex(js, r"localStorage|sessionStorage|cookie|fetch|XMLHttp|sendBeacon")

    def _run(self, cases):
        code = ("const c=require(process.argv[1]);const q=JSON.parse(require('fs').readFileSync(0,'utf8'));"
                "console.log(JSON.stringify(q.map(([r,t])=>{const s=c.sum(t===null?r:c.all(r,t));return {...s,text:c.yen(s)}})))")
        out = subprocess.run([NODE, "-e", code, str(ROOT / "static/cost.js")], input=json.dumps(cases), text=True,
                             encoding="utf-8", capture_output=True, check=True)
        return json.loads(out.stdout)

    @unittest.skipUnless(NODE, "Node.js がない")
    def test_calc(self):
        on_ids = set(re.findall(r'id="(p\d+-\d+)" checked>', self.main))
        base = []
        for m in re.finditer(r'data-row data-for="([^"]+)" data-name="([^"]+)" data-tiers="([^"]*)"', self.main):
            tiers = [int(v) for v in m[3].split(",") if v]
            base.append({"name": m[2], "on": m[1] in on_ids, "tiers": tiers, "own": False, "guess": bool(tiers),
                         "text": str(tiers[len(tiers) // 2]) if tiers else ""})

        def case(tab=None, only=None, on=(), off=(), **text):
            rows = [dict(r) for r in base]
            for r in rows:
                if only is not None:
                    r["on"] = r["name"] in only
                r["on"] = (r["on"] or r["name"] in on) and r["name"] not in off
                if r["name"] in text:
                    r.update(text=text[r["name"]], guess=False, own=text[r["name"]].strip() != "")
            return [rows, tab]
        checks = [
            (case(), "約91,200円"), (case(0), "約62,600円"), (case(1), "約91,200円"), (case(2), "約103,800円"),
            (case(only=[]), "0円"),
            (case(only=["水筒"]), "約3,300円"),
            (case(2, only=["体操服・紅白帽"]), "約5,500円"),          # 1つしかない品目は、どれをえらんでも同じ
            (case(off=["ランドセル"]), "約29,200円"),
            (case(on=["防犯ブザー"]), "約92,200円"),
            (case(ランドセル="75,000"), "約104,200円"),
            (case(0, ランドセル="75,000"), "約97,600円"),            # まとめて変えても、自分で入れた金額は残る
            (case(算数セット="2,480"), "約93,680円"),
            (case(傘="0"), "約89,200円"),
            (case(傘="１，５００円"), "約90,700円"),
            (case(only=["ランドセル", "傘"], ランドセル="65000", 傘="1980"), "66,980円"),
            (case(only=["ランドセル"], ランドセル="9999999"), "9,999,999円"),
        ]
        for got, (_, want) in zip(self._run([c for c, _ in checks]), checks):
            self.assertEqual(got["text"], want)
            self.assertEqual(got["bad"], [])
        # 読み取れない金額と空の金額は、合計から外して知らせる
        for bad in ("-100", "12.5", "abc", "10000000", "円"):
            got = self._run([case(傘=bad)])[0]
            self.assertEqual((got["bad"], got["text"]), (["傘"], "約89,200円"), bad)
        got = self._run([case(傘="  "), case(1, 傘="  ")])
        self.assertEqual((got[0]["text"], "傘" in got[0]["unknown"]), ("約89,200円", True))
        self.assertEqual(got[1]["text"], "約91,200円")               # 空にした物は、まとめて変えると目安にもどる
        # 読み取れない文字も、まとめて変えると目安にもどる(画面では own が false になる)
        bad = case(2, 傘="abc")
        next(r for r in bad[0] if r["name"] == "傘")["own"] = False
        self.assertEqual(self._run([bad])[0]["text"], "約103,800円")
        self.assertEqual(self._run([case(on=["そのほか"])])[0]["unknown"][-1], "そのほか")

    @unittest.skipUnless(NODE, "Node.js がない")
    def test_which_button_is_on(self):
        """まとめて変えるボタンの印:押していない物に付けない"""
        def row(n, tier, own=False, on=True):
            return {"on": on, "tiers": [1] * n, "tier": tier, "own": own}
        cases = [
            ([row(3, 1), row(3, 1), row(1, 1)], 1), ([row(3, 0), row(3, 0), row(1, 1)], 0), ([row(3, 0), row(3, 1)], None),
            ([row(3, None, own=True), row(3, 2), row(1, 2)], 2),       # 自分で入れた物は見ない
            ([row(3, None), row(3, 2)], None), ([row(3, 1), row(1, None)], None),      # 空の物がある
            ([row(3, None, own=True), row(1, 1)], None), ([row(3, 1, on=False), row(1, 1)], None),     # 1つしかない品目だけが残る
            ([row(0, 1), row(3, 1)], 1), ([], None),
        ]
        code = ("const c=require(process.argv[1]);const q=JSON.parse(require('fs').readFileSync(0,'utf8'));"
                "console.log(JSON.stringify(q.map(c.chosen)))")
        out = subprocess.run([NODE, "-e", code, str(ROOT / "static/cost.js")], input=json.dumps([c for c, _ in cases]), text=True,
                             encoding="utf-8", capture_output=True, check=True)
        self.assertEqual(json.loads(out.stdout), [w for _, w in cases])


class BulkTest(unittest.TestCase):
    """まとめ買いの印と、買う物の合計"""
    def setUp(self):
        from tanka.cost import bulk_items, sim_page
        self.bulk_items, self.sim_page = bulk_items, sim_page
        self.bulk = yaml.safe_load((ROOT / "config/bulk.yaml").read_text("utf-8"))

    def test_numbers_by_hand(self):
        b = self.bulk_items(self.bulk)
        self.assertEqual({n: (x["one_mid"], x["per_mid"]) for n, x in b.items()},
                         {"ループ付きタオル": (720, 260), "靴下": (600, 220), "肌着": (1270, 740)})

    def test_no_mark_without_difference(self):
        bad = {"items": [{"name": "食事用エプロン", "unit": "枚", "count": 3, "one": [529, 580, 596, 1020, 1020], "set": [700, 790, 1780, 1880, 1890, 1890, 1980]}]}
        with self.assertRaises(ValueError):
            self.bulk_items(bad)

    def test_no_mark_with_few_prices(self):
        few = {"items": [{"name": "肌着", "unit": "枚", "count": 2, "one": [770, 996, 1148], "set": [996] * 9}]}
        with self.assertRaises(ValueError):
            self.bulk_items(few)

    def test_rows(self):
        for slug, n, marks in (("nyuen", 21, ["ループ付きタオル", "靴下", "肌着"]), ("shinkyu", 19, ["靴下", "肌着"])):
            g = yaml.safe_load((ROOT / f"config/guides/{slug}.yaml").read_text("utf-8"))
            s = self.sim_page(g, self.bulk)
            self.assertEqual(len(s["rows"]), n)
            self.assertEqual([r["name"] for r in s["rows"] if r["bulk"]], marks)
            for r in s["rows"]:
                self.assertEqual(r["range"] is None, r["start"] is None)
                if r["range"]:
                    self.assertTrue(r["range"][0] <= r["start"] <= r["range"][1], r)
            page = (self.out / "guides" / slug / "index.html").read_text("utf-8")
            part = page[page.find("data-sim"):]
            self.assertEqual((part.count("data-buy"), part.count("<em>まとめ買いお得</em>"), part.count("data-name=")), (n, len(marks), 0))
            self.assertNotRegex(part.replace("まとめ買いお得", ""), r"最安|お得|おすすめ|必ず|安心|平均的な|足ります")

    @classmethod
    def setUpClass(cls):
        import tempfile
        from tanka.build import build_guides
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        build_guides(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
