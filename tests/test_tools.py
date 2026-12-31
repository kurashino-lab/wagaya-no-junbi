"""習い事の総額・宿題の日割り:計算を手計算の答えと照らす。"""
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tanka.build import build_guides  # noqa: E402

NODE = shutil.which("node")


def run(code, data):
    out = subprocess.run([NODE, "-e", "const S=process.argv[1];const q=JSON.parse(require('fs').readFileSync(0,'utf8'));"
                          "const N=require(S+'/tool.js');" + code, str(ROOT / "static")],
                         input=json.dumps(data), text=True, encoding="utf-8", capture_output=True, check=True)
    return json.loads(out.stdout)


class PagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name) / "pre"
        build_guides(out, preview=True)
        cls.pages = {n: (out / n / "index.html").read_text("utf-8") for n in ("lessons", "homework", "masu")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_words(self):
        for n, html in self.pages.items():
            main = html[html.find("<main>"):html.find("</main>")]
            self.assertNotRegex(main, r"最安|お得|おすすめ|必ず|安心|平均的な|足ります|使ってみ|愛用", n)
            self.assertIn("noindex", html)
            js = (ROOT / f"static/{n}.js").read_text("utf-8")
            self.assertNotRegex(js, r"localStorage|sessionStorage|cookie|fetch|XMLHttp|sendBeacon|innerHTML", n)

    def test_characters_on_every_page(self):
        """全ページに2匹の掛け合いが出て、絵のファイルがある。題は h1 が1つ"""
        with tempfile.TemporaryDirectory() as tmp:
            for preview in (False, True):
                out = Path(tmp) / str(preview)
                build_guides(out, preview=preview)
                pages = sorted(out.rglob("*.html"))
                self.assertGreaterEqual(len(pages), 6)
                for p in pages:
                    html = p.read_text("utf-8")
                    self.assertEqual(html.count("<h1"), 1, p)
                    self.assertEqual((html.count('class="say boke"'), html.count('class="say tsukkomi"')), (1, 1), p)
                    for src in re.findall(r'<img src="[./]*(static/[^"]+)"', html):
                        self.assertTrue((out / src).exists(), src)

    def test_fee_ranges(self):
        got = {m[0]: (int(m[1]), int(m[2]), bool(m[3])) for m in
               re.findall(r'<input type="checkbox" value="([^"]+)" data-lo="(\d+)" data-hi="(\d+)"( data-single)?>', self.pages["lessons"])}
        self.assertEqual(got, {
            "水泳": (4000, 10000, False), "体操": (4000, 10000, False), "サッカー": (2000, 7000, False), "ダンス": (8000, 8000, True),
            "空手・剣道": (5000, 7000, True), "ピアノ": (5000, 12000, False), "英会話": (6000, 10000, False),
            "習字": (2000, 8000, False), "そろばん": (5000, 10000, False), "プログラミング": (7000, 12000, True)})


@unittest.skipUnless(NODE, "Node.js がない")
class LessonsCalcTest(unittest.TestCase):
    def test_calc(self):
        def c(kind, lo=None, hi=None, **v):
            return {"kind": kind, "lo": lo, "hi": hi, "fee": "", "monthly": "", "yearly": "", "first": "", **v}
        swim, piano = c("水泳", 4000, 10000), c("ピアノ", 5000, 12000)
        full = c("水泳", 4000, 10000, fee="7,000", monthly="500", yearly="12000", first="8000")
        cases = [
            ([swim], 3, ["約4,000〜10,000円", "約48,000〜120,000円", "約144,000〜360,000円"]),
            ([full], 3, ["7,500円", "110,000円", "314,000円"]),            # (7500×12+12000)×3+8000
            ([full, piano], 3, ["約12,500〜19,500円", "約170,000〜254,000円", "約494,000〜746,000円"]),
            ([full], 6, ["7,500円", "110,000円", "620,000円"]),
            ([full, c("", fee="9000")], 3, ["7,500円", "110,000円", "314,000円"]),   # 選んでいないものは数えない
            ([c("ほかの習い事", fee="３０００円")], 2, ["3,000円", "36,000円", "72,000円"]),
            ([c("水泳", 4000, 10000, fee="0")], 2, ["0円", "0円", "0円"]),
        ]
        code = "const L=require(S+'/lessons.js');console.log(JSON.stringify(q.map(([c,y])=>{const r=L.sum(c,y);return {t:['month','year','long'].map(k=>N.yen(r[k][0],r[k][1],r.about)),bad:r.bad,noFee:r.noFee}})))"
        got = run(code, [[a, b] for a, b, _ in cases])
        for g, (_, _, want) in zip(got, cases):
            self.assertEqual(g["t"], want)
            self.assertEqual(g["bad"], [])
        g = run(code, [[[c("水泳", 4000, 10000, fee="abc", yearly="-1")], 2], [[c("ほかの習い事")], 2]])
        self.assertEqual((g[0]["bad"], g[0]["t"][0]), ([[0, "fee"], [0, "yearly"]], "0円"))
        self.assertEqual(g[1]["noFee"], 1)


@unittest.skipUnless(NODE, "Node.js がない")
class FlowMonthTest(unittest.TestCase):
    """トップの「入学までの流れ」:guide.js を月を変えて動かし、今の月の所だけに印が付くか見る。"""

    def test_mark_moves_with_month(self):
        html = (ROOT / "templates/index_guides.html").read_text("utf-8")
        months = re.findall(r'<li data-m="([\d,]+)">', html)
        code = ("const src=require('fs').readFileSync(S+'/guide.js','utf8');"
                "console.log(JSON.stringify(q.days.map(t=>{const li=q.months.map(m=>({dataset:{m:m},className:''}));"
                "const doc={querySelectorAll:()=>li,querySelector:()=>null};"
                "class D extends Date{constructor(){super(t)}}"
                "new Function('document','Date',src)(doc,D);return li.map(x=>x.className==='now')})))")
        # 年をまたぐ日と、月の変わり目(時差で日がずれないよう、昼の12時で見る)
        want = {"2026-12-31": 0, "2027-01-01": 0, "2027-01-31": 0, "2027-02-01": 1, "2027-03-01": 2, "2027-04-01": 3,
                "2027-05-01": None, "2027-09-30": None, "2027-10-01": 0}
        got = run(code, {"months": months, "days": [d + "T12:00:00" for d in want]})
        self.assertEqual(len(months), 4)
        for (day, i), marks in zip(want.items(), got):
            self.assertEqual(marks, [n == i for n in range(4)], day)


@unittest.skipUnless(NODE, "Node.js がない")
class HomeworkPlanTest(unittest.TestCase):
    CODE = "const H=require(S+'/homework.js');console.log(JSON.stringify(q.map(x=>{const r=H.plan(x);if(r.days)r.days.forEach(d=>d.label=H.label(d.day));return r})))"

    def q(self, **v):
        return {"start": "2026-12-25", "end": "2026-12-28", "spare": 0, "week": [], "offs": [], "rows": [], **v}

    def test_by_hand(self):
        drill = {"name": "計算ドリル", "amount": 10, "unit": "ページ"}
        r = run(self.CODE, [self.q(rows=[drill]),
                            self.q(rows=[drill, {"name": "日記", "unit": "daily"}], end="2027-01-03", spare=1, week=[0], offs=["2027-01-01"]),
                            self.q(rows=[{"name": "作文", "amount": 1, "unit": "枚"}])])
        self.assertEqual([d["items"] for d in r[0]["days"]],
                         [["計算ドリル 3ページ(1〜3)"], ["計算ドリル 2ページ(4〜5)"], ["計算ドリル 3ページ(6〜8)"], ["計算ドリル 2ページ(9〜10)"]])
        # 12/25(金)〜1/3(日):日曜の12/27・1/3と、1/1が休み。最後の1日(1/2)が予備
        self.assertEqual([(d["label"], d["kind"]) for d in r[1]["days"]],
                         [("12/25(金)", "work"), ("12/26(土)", "work"), ("12/27(日)", "rest"), ("12/28(月)", "work"), ("12/29(火)", "work"),
                          ("12/30(水)", "work"), ("12/31(木)", "work"), ("1/1(金)", "rest"), ("1/2(土)", "spare"), ("1/3(日)", "rest")])
        self.assertEqual(sum("日記" in d["items"] for d in r[1]["days"]), 6)
        self.assertEqual(sum(len(d["items"]) for d in r[2]["days"]), 1)

    def test_errors(self):
        row = [{"name": "a", "amount": 1, "unit": "枚"}]
        r = run(self.CODE, [self.q(end=""), self.q(end="2026-12-24", rows=row), self.q(end="2027-03-01", rows=row),
                            self.q(week=list(range(7)), rows=row), self.q(spare=4, rows=row), self.q()])
        self.assertTrue(all("error" in x and "days" not in x for x in r))

    def test_total_never_changes(self):
        """どんな量・日数でも、全部足すと元の量になり、番号が続き、1日の差は1つまで。"""
        rnd, qs = random.Random(1), []
        for _ in range(300):
            n = rnd.randint(0, 61)
            qs.append(self.q(end=(date(2026, 12, 25) + timedelta(n)).isoformat(), spare=rnd.randint(0, 3), week=rnd.sample(range(7), rnd.randint(0, 3)),
                             rows=[{"name": f"宿題{i}", "amount": rnd.choice([1, 2, 5, 17, 40, 300]), "unit": "ページ"} for i in range(rnd.randint(1, 5))]))
        checked = 0
        for q, r in zip(qs, run(self.CODE, qs)):
            if "error" in r:
                continue
            work = [d for d in r["days"] if d["kind"] == "work"]
            self.assertTrue(all(not d["items"] for d in r["days"] if d["kind"] != "work"))
            for row in q["rows"]:
                last, counts = 0, []
                for d in work:
                    m = [x for x in d["items"] if x.startswith(row["name"] + " ")]
                    c = int(re.search(r" (\d+)ページ", m[0])[1]) if m else 0
                    if m and row["amount"] > 1:
                        self.assertEqual(int(re.search(r"\((\d+)", m[0])[1]), last + 1)
                    last += c
                    counts.append(c)
                self.assertEqual(last, row["amount"])
                self.assertLessEqual(max(counts) - min(counts), 1)
            checked += 1
        self.assertGreater(checked, 200)



@unittest.skipUnless(NODE, "Node.js がない")
class MasuTest(unittest.TestCase):
    CODE = ("const M=require(S+'/masu.js');let s=7;const rnd=()=>(s=(s*16807)%2147483647)/2147483647;"
            "console.log(JSON.stringify(q.map(x=>M.make(x.kind,x.left,x.top,x.rows,x.cols,rnd))))")

    def test_answers_and_numbers(self):
        calc = {"add": lambda a, b: a + b, "sub": lambda a, b: b - a, "mul": lambda a, b: a * b}
        rnd, qs = random.Random(3), []
        for _ in range(300):
            kind, (rows, cols) = rnd.choice(list(calc)), rnd.choice([(5, 5), (5, 10), (10, 10)])
            tops = range(10, 20) if kind == "sub" else range(10)
            qs.append({"kind": kind, "rows": rows, "cols": cols, "left": sorted(rnd.sample(range(10), rnd.randint(1, 10))),
                       "top": sorted(rnd.sample(tops, rnd.randint(1, 10)))})
        for q, m in zip(qs, run(self.CODE, qs)):
            self.assertEqual((len(m["left"]), len(m["top"])), (q["rows"], q["cols"]))
            self.assertEqual(m["cells"], [[calc[q["kind"]](a, b) for b in m["top"]] for a in m["left"]])
            self.assertGreaterEqual(min(map(min, m["cells"])), 0)
            for got, src in ((m["left"], q["left"]), (m["top"], q["top"])):
                self.assertLessEqual(set(got), set(src))
                counts = [got.count(n) for n in src]
                self.assertLessEqual(max(counts) - min(counts), 1)         # どの数も同じくらい出る
                if len(src) > 1:
                    self.assertTrue(all(a != b for a, b in zip(got, got[1:])))

    def test_page_rules(self):
        out = Path(tempfile.mkdtemp()) / "pre"
        build_guides(out, preview=True)
        html = (out / "masu/index.html").read_text("utf-8")
        shutil.rmtree(out.parent)
        self.assertNotRegex(html, r"[百0-9]+(ます|マス)|わり算|筆算|成績|stores|円")
        self.assertNotIn("rakuten.co.jp", html)
        self.assertEqual(html.count("https://kotsukotsu-print.pages.dev/"), 3)


if __name__ == "__main__":
    unittest.main()
