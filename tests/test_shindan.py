"""準備しんだん:金額が今ある道具と同じか、URLの読み書き、タイプの分かれ目を確かめる。"""
import html as H
import json
import re
import tempfile
import unittest
from pathlib import Path

import yaml

from test_tools import NODE, ROOT, run
from tanka.build import build_guides

CODE = "const D=require(S+'/shindan.js');console.log(JSON.stringify(q.list.map(t=>{const a=D.decode(q.data,t);return a&&{...D.result(q.data,a),back:D.encode(a)}})))"


class ShindanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        build_guides(cls.out)
        read = lambda p: (cls.out / p / "index.html").read_text("utf-8")
        cls.page, cls.cost = read("shindan"), read("cost")
        cls.guides = {n: read(f"guides/{n}") for n in ("nyuen", "shinkyu", "nyugaku")}
        cls.data = json.loads(re.search(r'id="sd-data">(.+?)</script>', cls.page, re.S)[1])
        cls.stage = {s["id"]: s for s in cls.data["stages"]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def names(self, i, key="buy"):
        return [b["name"] for b in self.stage[i][key]]

    def test_same_prices_as_other_pages(self):
        """金額は、費用シミュレーターと、入園・進級の金額シミュレーターの数字だけ"""
        rows = {H.unescape(n): [int(v) for v in t.split(",")] for n, t in re.findall(r'data-name="([^"]+)" data-tiers="([\d,]+)"', self.cost)}
        for b in self.stage["1"]["buy"]:
            self.assertEqual(b["tiers"], rows[b["name"]], b["name"])
        for slug, ids in (("nyuen", "ab"), ("shinkyu", "23456")):
            sim = {H.unescape(n): [int(lo), int(st.replace(",", "")), int(hi)] for lo, hi, n, st in re.findall(
                r'<li data-lo="(\d+)" data-hi="(\d+)">.*?<b>(.+?)</b>.*?value="([\d,]+)"', self.guides[slug], re.S)}
            for i in ids:
                for b in self.stage[i]["buy"]:
                    lo, mid, hi = sim[b["name"]]
                    self.assertEqual(b["tiers"], [lo] if lo == hi else [lo, mid, hi], b["name"])

    def test_every_entry_is_used(self):
        """読みものの品目が、どれかの年れい・学年の結果に出る(抜けがない)"""
        for slug, ids in (("nyuen", "ab"), ("nyugaku", "1"), ("shinkyu", "23456")):
            g = yaml.safe_load((ROOT / f"config/guides/{slug}.yaml").read_text("utf-8"))
            want = {e["name"] for grp in g["groups"] if grp.get("check") is not False for e in grp["entries"]}
            got = {n for i in ids for k in ("buy", "later", "other") for n in self.names(i, k)}
            self.assertEqual(got, want, slug)
            for i in ids:
                every = [n for k in ("buy", "later", "other") for n in self.names(i, k)]
                self.assertEqual(len(every), len(set(every)))

    def test_grades(self):
        new = {i: [b["name"] for b in self.stage[i]["buy"] if b["start"]] for i in "23456"}
        self.assertEqual(new, {"2": ["三角定規"], "3": ["三角定規", "コンパス", "習字セット", "絵の具セット", "リコーダー", "国語辞典"],
                               "4": ["分度器", "漢字辞典"], "5": ["裁縫セット"], "6": []})
        self.assertEqual({b["name"]: b["start"] for b in self.stage["3"]["buy"] if b["start"]}["三角定規"], "2〜3年生ごろ")      # 学年は、もとのページの書き方のまま
        self.assertEqual([i for i in "23456" if "彫刻刀" in self.names(i, "later")], ["4", "5", "6"])

    def ask(self, *urls):
        return run(CODE, {"data": self.data, "list": urls})

    @unittest.skipUnless(NODE, "node がありません")
    def test_results(self):
        r = self.ask("1_bm", "1_bl", "1_bh", "1", "1-ab_bm", "3.a_bm", "1.1.1_bm", "2-cdqrgs")
        totals = [int(v.replace(",", "")) for v in re.findall(r'name="cost-all".*?<small>約([\d,]+)円', self.cost)]
        self.assertEqual(totals[1], 91200)
        self.assertEqual([r[i]["total"] for i in (1, 0, 2)], [[t, t] for t in totals])       # 費用シミュレーターの3つの合計と同じ
        self.assertEqual(r[3]["total"], [totals[0], totals[2]])       # 予算をえらぶ前は、低いほう〜高いほう
        self.assertEqual(r[4]["total"], [91200 - 62000 - 2100] * 2)
        self.assertEqual((r[0]["count"], r[4]["count"], r[4]["kids"][0]["have"]), (10, 8, 2))
        self.assertEqual(r[6]["total"], [91200 * 3] * 2)
        self.assertEqual([x["type"]["slug"] for x in r], ["shikkari"] * 5 + ["yama", "yama", "zero"])
        self.assertEqual((r[7]["count"], r[7]["total"]), (0, [0, 0]))
        self.assertEqual([n["href"] for n in r[0]["next"]], ["guides/nyugaku/", "cost/", "lessons/"])

    @unittest.skipUnless(NODE, "node がありません")
    def test_narrowing(self):
        """あとの問いは、外すか、1つの金額に決めるだけ。答えても、数と金額の上が増えない"""
        base, now, sew, bag, both = self.ask("1_bm", "1_bm_wn", "1_bm_sy", "1_bm_rl", "1_bm_wn_sy_rh")
        self.assertEqual([b["item"]["name"] for b in now["kids"][0]["buy"]], ["ランドセル", "鉛筆削り"])
        self.assertEqual(now["total"], [64100] * 2)
        self.assertEqual(sew["total"], [91200 - 5100] * 2)
        self.assertEqual(bag["total"], [91200 - 62000 + 40000] * 2)
        self.assertEqual(both["total"], [65000 + 2100] * 2)
        b, told, sewn = self.ask("b_bm", "b_bm_tph", "b_bm_sy")
        self.assertEqual((b["count"], told["count"], sewn["count"]), (8, 6, 7))
        self.assertEqual([x["name"] for x in told["kids"][0]["told"]], ["弁当箱・はし", "水筒"])
        # 同じ水筒でも、入園の子だけが「園で用意」の対象
        self.assertEqual([len(k["told"]) for k in self.ask("b.1_bm_th")[0]["kids"]], [1, 0])
        for s in self.stage:
            for extra in ("_wn", "_sy", "_rl", "_t" + "".join(b["code"] for b in self.stage[s]["buy"])):
                a, z = self.ask(s, s + extra)
                self.assertLessEqual(z["count"], a["count"])
                self.assertLessEqual(z["total"][1], a["total"][1])
        fee = self.ask("1_nf")[0]["lessons"]
        self.assertEqual([(x["name"], x["lo"], x["hi"]) for x in fee], [("ピアノ", 5000, 12000)])

    @unittest.skipUnless(NODE, "node がありません")
    def test_questions(self):
        code = "const D=require(S+'/shindan.js');console.log(JSON.stringify(q.list.map(t=>D.questions(q.data,D.decode(q.data,t)).map(x=>(x.need?'*':'')+x.key+(x.done?'+':'')).join(' '))))"
        got = run(code, {"data": self.data, "list": ["1", "1-a_bm", "b-_bm_k", "3.a-", "6-cdqrg", "1-abcdefghij_k_n"]})
        self.assertEqual(got, ["*stage+ *have0 *budget kid1 when sew bag lessons",
                               "*stage+ *have0+ *budget+ kid1 when sew lessons",       # ランドセルがあれば、ランドセルの予算は聞かない
                               "*stage+ *have0+ *budget+ kid1+ told sew lessons",
                               "*stage+ *have0 *budget kid1+ have1+ kid2 told when sew lessons",
                               "*stage+ *have0+ kid1 lessons",                          # 買う物がなければ、予算は聞かない
                               "*stage+ *have0+ kid1+ lessons+"])

    @unittest.skipUnless(NODE, "node がありません")
    def test_changing_answers(self):
        """答えを直したあとに、古い答えが残らない。差の文が、数と金額の変わり方と合う"""
        code = """const D=require(S+'/shindan.js'),d=q.data,a=t=>D.decode(d,t),e=D.encode,R=t=>D.result(d,a(t));const o=[];let x;
        x=a('3-_bm_k_tut');D.setKid(x,0,'4');o.push(e(x));                      // 学年を直すと、園や学校の答えはもう一度聞く
        x=a('3-_bm_k_tut');x.kids[0].have=['u'];o.push(e(D.tidy(d,x)));         // もうある物にした習字セットは、答えから外れる
        x=a('1.3.5_k');D.setKid(x,1,null);o.push(e(x));                          // 2人目を外すと、3人目が前につまる
        x=a('1.3_bm_k');D.setKid(x,1,'4');o.push(e(x));                          // 学年を直すだけなら「もういない」は残る
        x=a('1_bm_k');D.setKid(x,1,'4');o.push(e(x));
        o.push(D.questions(d,a('1_wn')).some(x=>x.key==='sew'),D.questions(d,a('a_wn')).some(x=>x.key==='sew'));
        o.push(D.note(null,R('1')),D.note(R('1'),R('1-a')),D.note(R('1'),R('1_bm')),D.note(R('1_bm'),R('1_bm_rl')),D.note(R('4_bm'),R('4.1_bm')),D.note(R('1'),R('1')));
        x=R('1-ab_wn');o.push([x.count,x.wait,x.type.slug]);console.log(JSON.stringify(o))"""
        self.assertEqual(run(code, {"data": self.data}), [
            "4_bm_k", "3-u_bm_k_tt", "1.5_k", "1.4_bm_k", "1.4_bm", False, True,
            "", "1こ へりました", "金額が絞れました", "約22,000円 へりました", "10こ ふえました", "", [0, 8, "zero"]])

    @unittest.skipUnless(NODE, "node がありません")
    def test_urls(self):
        """URL には答えた分だけ入り、読み直しても同じ。知らない文字は、答えていないことにする"""
        keep = ["1", "1-", "1-ab", "3.a", "3-c.a-_bm_k", "b_tph", "1_wn_sy_rl_nfa", "1_wa_sn_rs_n", "a.b.1_bh"]
        self.assertEqual([x["back"] for x in self.ask(*keep)], [k.replace("nfa", "naf") for k in keep])
        self.assertEqual([x["back"] for x in self.ask("1-zz?_bx_w_q9_r1", "1_bmm", "1_t%F0")], ["1-", "1", "1_t"])
        bad = ["", "_bm", "9", "1.1.1.1", "1-a-b", "1..1", "%F0", "m.1"]
        self.assertEqual(self.ask(*bad), [None] * len(bad))

    @unittest.skipUnless(NODE, "node がありません")
    def test_pile(self):
        r = run("const D=require(S+'/shindan.js');console.log(JSON.stringify(q.map(n=>D.pile(Array(n).fill('x'),28).map(a=>a.length))))", [0, 1, 4, 10, 28, 33])
        self.assertEqual(r, [[], [1], [1, 3], [1, 2, 3, 4], [1, 2, 3, 4, 5, 6, 7], [1, 2, 3, 4, 5, 6, 7]])

    def test_links_and_targets(self):
        for s in self.data["stages"]:
            for b in s["buy"]:
                self.assertTrue(b["url"] is None or b["url"].startswith("https://a.r10.to/"))
                self.assertRegex(b["code"], "^[A-Za-z]$")
        js = (ROOT / "static/shindan.js").read_text("utf-8")
        self.assertIn('rel: "sponsored noopener"', js)
        self.assertNotRegex(js, r"localStorage|sessionStorage|cookie|fetch|XMLHttp|sendBeacon|innerHTML")
        text = js + self.page.replace("まとめ買いお得", "")
        self.assertNotRegex(text, r"最安|お得|おすすめ|必ず|安心|平均的な|足ります|拡散|(?<!お)うちの")
        for n in self.data["next"]:
            self.assertTrue((self.out / n["href"] / "index.html").exists(), n["href"])
            self.assertLessEqual(set(n["for"]), set(self.stage))

    def test_type_cards(self):
        for t in self.data["types"]:
            h = (self.out / "shindan" / t["slug"] / "index.html").read_text("utf-8")
            self.assertIn(f"og_shindan_{t['slug']}.png", h)
            self.assertIn(t["name"].replace(" ", ""), re.search(r'og:title" content="([^"]+)"', h)[1])
        self.assertEqual(self.data["types"][0]["min"], 0)
        self.assertEqual([t["min"] for t in self.data["types"]], sorted(t["min"] for t in self.data["types"]))


if __name__ == "__main__":
    unittest.main()
