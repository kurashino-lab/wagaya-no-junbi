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
               re.findall(r'<input type="checkbox" autocomplete="off" value="([^"]+)" data-lo="(\d+)" data-hi="(\d+)" data-mid="\d+"( data-single)?>', self.pages["lessons"])}
        self.assertEqual(got, {
            "水泳": (4000, 10000, False), "体操": (4000, 10000, False), "サッカー": (2000, 7000, False), "ダンス": (8000, 8000, True),
            "空手・剣道": (5000, 7000, True), "ピアノ": (5000, 12000, False), "英会話": (6000, 10000, False),
            "習字": (2000, 8000, False), "そろばん": (5000, 10000, False), "プログラミング": (7000, 12000, True)})


@unittest.skipUnless(NODE, "Node.js がない")
class LessonsCalcTest(unittest.TestCase):
    def test_calc(self):
        def c(start, end, guess=False, **v):
            fees = v.pop("fees", None) or [{"f": "fee", "text": v.pop("fee", ""), "guess": guess, "from": 0, "to": 17}]
            return {"fees": fees, "from": start, "to": end, "monthly": "", "yearly": "", "first": "", **v}
        code = "const L=require(S+'/lessons.js');console.log(JSON.stringify(q.map(k=>L.sum(k))))"
        full = c(6, 8, fee="7,500", monthly="500", yearly="12000", first="8000")      # 小1〜小3
        swim, piano = c(6, 8, True, fee="7,000"), c(8, 11, fee="9000")               # 小3だけ重なる
        got = run(code, [[[swim]], [[full]], [[swim, piano]], [[full], [piano, swim]], [[]], [[c(3, 3, fee="３０００円")]],
                         [[swim], [c(6, 6, fee="abc", yearly="-1"), c(6, 7)]], [[c(6, 8, fee="5000"), c(9, 9, fee="5000"), c(11, 11, fee="5000")]],
                         [[c(6, 6, fee="0")]]])
        self.assertEqual([g["total"] for g in got],
                         [252000,                       # 7000×12×3
                          332000,                       # (8000×12+12000)×3+8000
                          252000 + 432000,              # 9000×12×4
                          332000 + 252000 + 432000, 0, 36000, 252000, 5000 * 12 * 5, 0])
        self.assertEqual([k["total"] for k in got[3]["kids"]], [332000, 684000])
        peak = [(g["kids"][0]["peak"], g["kids"][0]["peakFrom"], g["kids"][0]["peakTo"]) for g in got]
        self.assertEqual(peak, [(7000, 6, 8), (8000, 6, 8), (16000, 8, 8), (8000, 6, 8), (0, None, None), (3000, 3, 3), (7000, 6, 8),
                                (5000, 6, 9), (0, 6, 6)])      # 間があいた小6は、まとめない
        self.assertEqual([g["about"] for g in got[:4]], [True, False, True, True])      # 目安のままの月謝があれば「約」
        self.assertEqual((got[3]["kids"][0]["about"], got[3]["kids"][1]["about"]), (False, True))
        self.assertEqual((sorted(got[6]["bad"]), got[6]["noFee"]), ([[1, 0, "fee"], [1, 0, "yearly"]], [[1, 1]]))
        self.assertEqual(got[4]["count"], 0)
        self.assertEqual(got[3]["kids"][1]["items"], [{"total": 432000, "about": False}, {"total": 252000, "about": True}])

    def test_juku(self):
        """塾:学校の段階ごとの月謝。期間に入らない段階は、空でも文字でも使わない"""
        def q(start, end, texts=("7,000", "16,000", "29,000", "32,000"), guess=(1, 1, 1, 1), **v):
            spans = [(0, 5), (6, 11), (12, 14), (15, 17)]
            fees = [{"f": f"fee{n + 1}", "text": t, "guess": bool(g), "from": a, "to": b} for n, (t, g, (a, b)) in enumerate(zip(texts, guess, spans))]
            return [[{"fees": fees, "from": start, "to": end, "monthly": "", "yearly": "", "first": "", **v}]]
        code = "const L=require(S+'/lessons.js');console.log(JSON.stringify(q.map(k=>L.sum(k))))"
        got = run(code, [q(9, 14), q(0, 17), q(12, 14, ("x", "", "30000", "")), q(5, 6, ("", "x", "", "")),
                         q(11, 12, monthly="1000", yearly="6000", first="500"), q(6, 8, guess=(1, 0, 1, 1))])
        self.assertEqual([g["total"] for g in got],
                         [16000 * 36 + 29000 * 36,                                   # 小4〜中3
                          7000 * 72 + 16000 * 72 + 29000 * 36 + 32000 * 36,          # 0歳〜高3
                          30000 * 36, 0, 17000 * 12 + 30000 * 12 + 6000 * 2 + 500, 16000 * 36])
        kid = got[0]["kids"][0]
        self.assertEqual((kid["peak"], kid["peakFrom"], kid["peakTo"]), (29000, 12, 14))
        self.assertEqual((got[2]["bad"], got[2]["noFee"]), ([], []))
        self.assertEqual((got[3]["bad"], got[3]["noFee"]), ([[0, 0, "fee2"]], [[0, 0]]))
        self.assertEqual((got[0]["about"], got[5]["about"]), (True, False))      # 使わない段階の目安では「約」を付けない

    def test_juku_usual(self):
        """塾の最初の金額:えらんだ学年の1年分の平均 ÷ 12 を、百円に丸める"""
        shou, chuu = [107, 121, 147, 201, 275, 314], [266, 277, 475]
        got = run("const L=require(S+'/lessons.js');console.log(JSON.stringify(q.map(x=>L.usual(...x))))",
                  [[shou, 0, 0], [shou, 0, 2], [shou, 3, 5], [shou, 0, 5], [chuu, 0, 2], [chuu, 2, 2], [[85] * 6, 0, 5]])
        self.assertEqual(got, [8900, 10400, 21900, 16200, 28300, 39600, 7100])      # 8,917 10,417 21,944 16,181 28,278 39,583 7,083

    def test_slider(self):
        """つまみの幅:目安の低いほうの半分〜高いほうの1.5倍。最初の金額は、どれも幅の中で、刻みに合う"""
        lo_hi = [[4000, 10000], [8000, 8000], [5000, 7000], [7000, 12000], [7100, 7100], [8900, 26200], [26800, 42100]]
        got = run("console.log(JSON.stringify(q.map(x=>N.span(...x))))", lo_hi)
        self.assertEqual([(g["min"], g["max"], g["step"]) for g in got],
                         [(2000, 15000, 500), (4000, 12000, 500), (2500, 10500, 500), (3500, 18000, 500), (3500, 11000, 500),
                          (4000, 40000, 1000), (13000, 64000, 1000)])
        with tempfile.TemporaryDirectory() as tmp:
            build_guides(Path(tmp), preview=True)
            html = (Path(tmp) / "lessons/index.html").read_text("utf-8")
        tiles = [tuple(map(int, t)) for t in re.findall(r'data-lo="(\d+)" data-hi="(\d+)" data-mid="(\d+)"', html)]
        for (lo, hi, mid), s in zip(tiles, run("console.log(JSON.stringify(q.map(x=>N.span(x[0],x[1]))))", tiles)):
            self.assertTrue(s["min"] < lo <= mid <= hi < s["max"] and (mid - s["min"]) % s["step"] == 0, (lo, hi, mid, s))
        self.assertEqual((len(tiles), html.count('type="range"'), html.count("data-slide")), (10, 5, 5))      # 月謝1+塾4

    def test_sim_sum(self):
        code = "const M=require(S+'/sim.js');console.log(JSON.stringify([q.map(x=>M.sum(x)),[[130,480],[1000,2000],[5500,5500],[4000,10400],[3000,8500]].map(x=>N.span(...x,true))]))"
        got, spans = run(code, [[], [{"text": "1,500", "guess": True}, {"text": "３００円", "guess": False}], [{"text": "", "guess": False}, {"text": "abc", "guess": False}, {"text": "200", "guess": False}]])
        self.assertEqual(got, [{"total": 0, "about": False, "empty": 0, "bad": []}, {"total": 1800, "about": True, "empty": 0, "bad": []},
                               {"total": 200, "about": False, "empty": 1, "bad": [1]}])
        self.assertEqual([(s["min"], s["max"], s["step"]) for s in spans], [(50, 750, 50), (500, 3000, 100), (2700, 8300, 100), (2000, 16000, 500), (1500, 13000, 500)])

    def test_goods(self):
        """使う物:リンクがない行は公開のページに出ない。リンクを入れると、広告の印つきで出る。よその URL は止める"""
        import shutil
        import yaml
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for d in ("templates", "static", "config"):
                shutil.copytree(ROOT / d, root / d)
            f = root / "config/lessons.yaml"
            c = yaml.safe_load(f.read_text("utf-8"))

            def page(url, preview=False):
                for x in c["goods"]:
                    x["rakuten_url"] = None
                c["goods"][0]["rakuten_url"] = url
                f.write_text(yaml.safe_dump(c, allow_unicode=True), "utf-8")
                build_guides(root / "out", root, preview=preview)
                return (root / "out/lessons/index.html").read_text("utf-8")
            self.assertNotIn("ls-goods", page(None))
            html = page("https://a.r10.to/test")
            self.assertEqual((html.count("data-for="), html.count('rel="sponsored noopener"'), html.count("「楽天市場で探す」は広告")), (1, 1, 1))
            self.assertNotIn("link-slot", html)
            self.assertEqual(page(None, True).count('class="link-slot"'), 8)
            with self.assertRaises(ValueError):
                page("https://example.com/x")

    def test_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            build_guides(Path(tmp), preview=True)
            html = (Path(tmp) / "lessons/index.html").read_text("utf-8")
        mids = dict(re.findall(r'value="([^"]+)" data-lo="\d+" data-hi="\d+" data-mid="(\d+)"', html))
        self.assertEqual(mids, {"水泳": "7000", "体操": "7000", "サッカー": "4500", "ダンス": "8000", "空手・剣道": "6000", "ピアノ": "8500",
                                "英会話": "8000", "習字": "5000", "そろばん": "7500", "プログラミング": "9500"})
        self.assertEqual(html.count('name="ls-count"'), 4)
        self.assertEqual(re.findall(r'data-fee="([\d-]+)" data-grades="([\d,]+)"', html),       # 令和7年度 表3 の支出者平均額(千円)
                         [("0-5", "85,85,85,85,85,85"), ("6-11", "107,121,147,201,275,314"), ("12-14", "266,277,475"), ("15-17", "321,386,505")])
        for w in ("塾代を払った家庭だけの平均", "小1:107,000円", "中3:475,000円", "高3:505,000円", "月 約7,100〜42,100円", "tclass3=000001252121", "令和7年度"):
            self.assertIn(w, html)
        self.assertNotIn("令和5年度", html)
        self.assertEqual(html.count("data-years"), 1)      # 「3年で ○円」を書く所だけ。塾の欄と同じ目印にしない
        for f, first in (("from", "小1"), ("to", "小3")):
            sel = re.search(rf'<select autocomplete="off" data-f="{f}".*?</select>', html, re.S)[0]
            self.assertEqual((sel.count("<option"), re.findall(r" selected>([^<]+)", sel)), (18, [first]))
        js = (ROOT / "static/lessons.js").read_text("utf-8")
        for i in re.findall(r'(?:\$|checked)\("([\w-]+)"\)', js):
            self.assertIn(f'id="{i}"', html)


@unittest.skipUnless(NODE, "Node.js がない")
class FlowMonthTest(unittest.TestCase):
    """トップの「入学・進級までの流れ」:guide.js を日を変えて動かし、今の時期の所だけに印が付くか見る。切りかえも見る。"""

    def test_mark_moves_with_month(self):
        html = (ROOT / "templates/index_guides.html").read_text("utf-8")
        months = re.findall(r'<li data-m="([^"]+)">', html)
        code = ("const src=require('fs').readFileSync(S+'/guide.js','utf8');"
                "console.log(JSON.stringify(q.days.map(t=>{const li=q.months.map(m=>({dataset:{m:m},className:''}));"
                "const doc={querySelectorAll:s=>s==='#flow li'?li:[],querySelector:()=>null};"
                "class D extends Date{constructor(){super(t)}}"
                "new Function('document','Date',src)(doc,D);return li.map(x=>x.className==='now')})))")
        # 年をまたぐ日と、月の変わり目(時差で日がずれないよう、昼の12時で見る)。(入学の何番目, 進級の何番目)
        want = {"2026-12-31": (0, None), "2027-01-31": (0, None), "2027-02-01": (1, 0), "2027-03-01": (2, 1), "2027-03-15": (2, 1),
                "2027-03-16": (2, 2), "2027-03-31": (2, 2), "2027-04-01": (3, 3), "2027-05-01": (None, None), "2027-09-30": (None, None), "2027-10-01": (0, None)}
        got = run(code, {"months": months, "days": [d + "T12:00:00" for d in want]})
        self.assertEqual(len(months), 8)
        for (day, (a, b)), marks in zip(want.items(), got):
            self.assertEqual(marks, [n == a for n in range(4)] + [n == b for n in range(4)], day)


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
