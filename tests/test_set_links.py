import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("set_links", ROOT / "tools/set_links.py")
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)

SRC = """groups:
  - name: 組   # コメント
    entries:
      - {name: 傘, link: search, link_word: 傘 キッズ, price: "例 約2,000円", rakuten_url: null}
      - {name: 水筒, link: search, rakuten_url: null}
      - {name: 連絡帳, link: none, rakuten_url: null}
"""
U = "https://a.r10.to/"


class SetLinks(unittest.TestCase):
    def test_apply(self):
        links, bad = sl.read_table(f"傘\t{U}hAAA1\n\n水筒\t{U}hBBB2\n")
        self.assertEqual(bad, [])
        new, bad = sl.apply(SRC, links)
        self.assertEqual(bad, [])
        want = SRC.replace("rakuten_url: null", f"rakuten_url: {U}hAAA1", 1).replace("rakuten_url: null", f"rakuten_url: {U}hBBB2", 1)
        self.assertEqual(new, want)   # ほかの字は1つも変わらない
        again, bad = sl.apply(new, {"傘": U + "hCCC3", "水筒": U + "hBBB2"})   # 入れ直し
        self.assertEqual((bad, again), ([], want.replace("hAAA1", "hCCC3")))

    def test_bad_table(self):
        for t in (f"傘\t{U}hA\n水筒\t{U}hA", f"傘\t{U}hA\n傘\t{U}hB", "傘\thttps://example.com/a", f"傘 {U}hA", f"傘\t{U}"):
            self.assertTrue(sl.read_table(t)[1], t)

    def test_names(self):
        for links in ({"傘": U + "h1"}, {"傘": U + "h1", "水筒": U + "h2", "連絡帳": U + "h3"},
                      {"傘": U + "h1", "水筒": U + "h2", "靴": U + "h3"}):
            new, bad = sl.apply(SRC, links)
            self.assertTrue(bad)
            self.assertEqual(new, SRC)
