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
from tanka.cost import price_range  # noqa: E402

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
        # 手計算:62,000+1,500〜3,500+1,000〜3,300+5,500+5,000+3,300〜8,000+1,000〜2,800+1,800〜4,700+1,500〜2,500+2,000〜3,500
        self.assertIn('id="cost-sum">約84,600〜100,800円<', self.main)
        self.assertIn("金額が未定:算数セット、お道具箱・クレヨン、連絡帳(合計に入っていません)", self.main)
        self.assertEqual(self.main.count("data-row"), 16)
        self.assertEqual(self.main.count(" checked>"), 13)
        # 楽天リンクを入れる前は「場所」、入れたあとはリンク。どちらでも合わせて9か所
        self.assertEqual(self.main.count('class="link-slot"') + self.main.count('class="entry-link"'), 9)
        self.assertNotRegex(self.main, r"最安|お得|おすすめ|必ず|安心|平均的な|足ります|使ってみ|愛用")
        ids = re.findall(r' id="([^"]+)"', self.html)
        self.assertEqual(len(ids), len(set(ids)))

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
                "console.log(JSON.stringify(q.map(r=>{const s=c.sum(r);return {...s,text:c.yen(s)}})))")
        out = subprocess.run([NODE, "-e", code, str(ROOT / "static/cost.js")], input=json.dumps(cases), text=True,
                             encoding="utf-8", capture_output=True, check=True)
        return json.loads(out.stdout)

    @unittest.skipUnless(NODE, "Node.js がない")
    def test_calc(self):
        base = []
        on_ids = set(re.findall(r'id="(p\d+-\d+)" checked>', self.main))
        for li in re.findall(r"<div class=\"line\" data-row[^>]*>", self.main):
            lo, hi = re.search(r'data-lo="(\d+)"', li), re.search(r'data-hi="(\d+)"', li)
            base.append({"name": re.search(r'data-name="([^"]+)"', li)[1], "on": re.search(r'data-for="([^"]+)"', li)[1] in on_ids,
                         "lo": int(lo[1]) if lo else None, "hi": int(hi[1]) if hi else None, "text": ""})

        def case(only=None, on=(), off=(), **text):
            rows = [dict(r) for r in base]
            for r in rows:
                if only is not None:
                    r["on"] = r["name"] in only
                r["on"] = (r["on"] or r["name"] in on) and r["name"] not in off
                r["text"] = text.get(r["name"], "")
            return rows
        checks = [
            (case(), "約84,600〜100,800円"),
            (case(only=[]), "0円"),
            (case(only=["水筒"]), "約1,800〜4,700円"),
            (case(only=["上ばき"]), "約1,000〜3,300円"),
            (case(off=["ランドセル"]), "約22,600〜38,800円"),
            (case(on=["防犯ブザー"]), "約85,100〜102,500円"),
            (case(ランドセル="75,000"), "約97,600〜113,800円"),
            (case(水筒="2500"), "約85,300〜98,600円"),
            (case(算数セット="2,480"), "約87,080〜103,280円"),
            (case(傘="0"), "約83,100〜98,300円"),
            (case(傘="１，５００円"), "約84,600〜99,800円"),
            (case(only=["ランドセル", "傘"], ランドセル="65000", 傘="1980"), "66,980円"),
            (case(only=["ランドセル"], ランドセル="9999999"), "9,999,999円"),
        ]
        for got, (_, want) in zip(self._run([c for c, _ in checks]), checks):
            self.assertEqual(got["text"], want)
            self.assertEqual(got["bad"], [])
        # 読み取れない金額は、目安にもどさず、合計から外して知らせる
        for bad in ("-100", "12.5", "abc", "10000000", "円"):
            got = self._run([case(傘=bad)])[0]
            self.assertEqual((got["bad"], got["text"]), (["傘"], "約83,100〜98,300円"), bad)
        self.assertEqual(self._run([case(傘="  ")])[0]["text"], "約84,600〜100,800円")
        self.assertEqual(self._run([case(on=["そのほか"])])[0]["unknown"][-1], "そのほか")


if __name__ == "__main__":
    unittest.main()
