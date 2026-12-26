"""商品検索APIクライアント・変換・履歴・--fake の通しのテスト。

HTTP はすべてモック(FakeSession か、ここで作る偽の session)。実際の楽天APIには出ない。
キーの値はテスト用の架空の文字列だけを使う。
"""
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tanka import build as build_mod  # noqa: E402
from tanka.fetch import (API_URL, ApiError, FakeResponse, FakeSession, MissingKeys,  # noqa: E402
                         RakutenClient, Settings, build_params, fetch_item, load_settings,
                         to_product, to_products)
from tanka.history import load_series, save_history  # noqa: E402

CFG = build_mod.load_config()
DEFAULTS = CFG["defaults"]
ITEM = {i["slug"]: i for i in CFG["items"]}
TEST_SETTINGS = Settings("test-app", "test-key", "", "https://example.invalid/site/")
JST_NOW = datetime.fromisoformat("2026-12-15T06:00:00+09:00")


class ScriptedSession:
    """決めた順に応答を返す偽の session。例外を入れると通信エラーとして投げる。"""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.requests.append({"url": url, "params": dict(params or {}), "headers": dict(headers or {})})
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class FakeClock:
    def __init__(self):
        self.t = 1000.0
        self.sleeps = []

    def clock(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def ok(items, page=1, page_count=1):
    return FakeResponse(200, {"count": len(items), "page": page, "pageCount": page_count, "Items": items})


def client(session, settings=TEST_SETTINGS, **kw):
    c = FakeClock()
    return RakutenClient(settings, session, sleep=c.sleep, clock=c.clock, **kw), c


class SettingsTest(unittest.TestCase):
    def test_missing_keys_lists_names_only(self):
        with self.assertRaises(MissingKeys) as cm:
            load_settings({"RAKUTEN_APP_ID": "test-app", "RAKUTEN_ACCESS_KEY": " "})
        self.assertEqual(cm.exception.names, ["RAKUTEN_ACCESS_KEY", "SITE_URL"])
        self.assertNotIn("test-app", str(cm.exception))

    def test_affiliate_id_optional_and_repr_hides_values(self):
        s = load_settings({"RAKUTEN_APP_ID": "test-app", "RAKUTEN_ACCESS_KEY": "test-key",
                           "SITE_URL": "https://example.invalid/site/"})
        self.assertEqual(s.affiliate_id, "")
        self.assertNotIn("test-key", repr(s))
        self.assertNotIn("test-app", str(s))

    def test_dotenv_is_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / ".env"
            p.write_text("RAKUTEN_APP_ID=env-app\nRAKUTEN_ACCESS_KEY=env-key\nSITE_URL=https://example.invalid/\n",
                         "utf-8")
            import os
            saved = {k: os.environ.pop(k, None) for k in ("RAKUTEN_APP_ID", "RAKUTEN_ACCESS_KEY", "SITE_URL",
                                                          "RAKUTEN_AFFILIATE_ID")}
            try:
                s = load_settings(dotenv_path=p)
                self.assertEqual((s.app_id, s.access_key), ("env-app", "env-key"))
            finally:
                for k in saved:
                    os.environ.pop(k, None)
                    if saved[k] is not None:
                        os.environ[k] = saved[k]


class ClientTest(unittest.TestCase):
    def test_request_shape(self):
        sess = ScriptedSession([ok([])])
        c, _ = client(sess)
        c.search(build_params(ITEM["water-2l"], DEFAULTS))
        req = sess.requests[0]
        self.assertEqual(req["url"], API_URL)
        self.assertEqual(req["params"]["applicationId"], "test-app")
        self.assertNotIn("affiliateId", req["params"])          # 空なら付けない
        self.assertNotIn("accessKey", req["params"])            # キーはヘッダーで渡す
        self.assertEqual(req["headers"]["accessKey"], "test-key")
        self.assertEqual(req["headers"]["Referer"], "https://example.invalid/site/")
        self.assertEqual(req["params"]["formatVersion"], 2)
        self.assertIn("ウォーターサーバー", req["params"]["NGKeyword"])
        self.assertNotIn("genreId", req["params"])              # null は付けない

    def test_affiliate_id_and_genre_when_set(self):
        sess = ScriptedSession([ok([])])
        c, _ = client(sess, Settings("test-app", "test-key", "test-aff", "https://example.invalid/"))
        c.search(build_params(dict(ITEM["rice"], genre_id=123), DEFAULTS))
        self.assertEqual(sess.requests[0]["params"]["affiliateId"], "test-aff")
        self.assertEqual(sess.requests[0]["params"]["genreId"], 123)

    def test_rate_limit_one_per_second(self):
        sess = ScriptedSession([ok([]), ok([]), ok([])])
        c, clk = client(sess)
        for _ in range(3):
            c.search({"keyword": "x", "page": 1})
        self.assertEqual(clk.sleeps, [1.0, 1.0])

    def test_retry_then_success(self):
        sess = ScriptedSession([FakeResponse(503, {"error": "service_unavailable"}),
                                FakeResponse(429, {"error": "too_many_requests"}, {"Retry-After": "5"}),
                                ConnectionError("boom"),
                                ok([{"itemName": "a", "itemPrice": 1}])])
        c, clk = client(sess)
        r = c.search({"keyword": "x", "page": 1})
        self.assertEqual(len(r["Items"]), 1)
        self.assertEqual(c.calls, 4)
        # 待ち:2秒(1回目)→ Retry-After 5秒 → 8秒(3回目)。リクエストの間は1秒以上あく
        self.assertEqual([s for s in clk.sleeps if s != 1.0][:3], [2.0, 5.0, 8.0])

    def test_gives_up_after_three_retries(self):
        sess = ScriptedSession([FakeResponse(500, {})] * 5)
        c, _ = client(sess)
        with self.assertRaises(ApiError) as cm:
            c.search({"keyword": "x", "page": 1})
        self.assertEqual(c.calls, 4)  # 最初の1回 + 再試行3回
        self.assertEqual(cm.exception.status, 500)
        self.assertNotIn("test-key", str(cm.exception))

    def test_no_retry_on_client_error(self):
        sess = ScriptedSession([FakeResponse(400, {"errors": {"errorCode": 400,
                                                              "errorMessage": "HTTP_REFERRER_MISSING"}})])
        c, _ = client(sess)
        with self.assertRaises(ApiError) as cm:
            c.search({"keyword": "x", "page": 1})
        self.assertEqual(c.calls, 1)
        self.assertIn("HTTP_REFERRER_MISSING", str(cm.exception))

    def test_404_is_empty(self):
        c, _ = client(ScriptedSession([FakeResponse(404, {"error": "not_found"})]))
        self.assertEqual(c.search({"keyword": "x", "page": 1})["Items"], [])


class ConvertTest(unittest.TestCase):
    RAW = {"itemName": " 見本の水 2L×9本 ", "itemPrice": 1580, "pointRate": 2, "reviewCount": 12,
           "reviewAverage": "4.5", "shopName": "見本ショップA", "itemCode": "mihon:1",
           "itemUrl": "https://example.invalid/i/1", "affiliateUrl": "", "postageFlag": 0}

    def test_to_product_matches_sample_shape(self):
        p = to_product(self.RAW)
        sample = json.loads((ROOT / "samples/sample_products.json").read_text("utf-8"))
        sample_keys = set(sample["items"]["water-2l"][0])
        self.assertTrue(sample_keys <= set(p))
        self.assertEqual(p["name"], "見本の水 2L×9本")
        self.assertEqual((p["price"], p["point_rate"], p["review_count"], p["review_average"]),
                         (1580, 2.0, 12, 4.5))
        self.assertTrue(p["postage_included"])
        self.assertEqual(p["url"], "https://example.invalid/i/1")   # affiliateUrl が空なら itemUrl

    def test_affiliate_url_preferred_and_postage(self):
        p = to_product({"Item": dict(self.RAW, affiliateUrl="https://example.invalid/aff/1", postageFlag=1)})
        self.assertEqual(p["url"], "https://example.invalid/aff/1")
        self.assertFalse(p["postage_included"])

    def test_missing_fields_and_bad_rows(self):
        ps = to_products({"Items": [{"itemName": "x", "itemPrice": 100},
                                    {"itemName": "", "itemPrice": 100},
                                    {"itemName": "y", "itemPrice": None}]})
        self.assertEqual(len(ps), 1)
        self.assertEqual(ps[0]["review_count"], 0)
        self.assertIsNone(ps[0]["review_average"])
        self.assertFalse(ps[0]["postage_included"])  # 送料が分からないものは送料込みにしない

    def test_paging_and_dedupe(self):
        a = dict(self.RAW)
        b = dict(self.RAW, itemCode="mihon:2")
        sess = ScriptedSession([ok([a, b], 1, 5), ok([b], 2, 5), ok([], 3, 5)])
        c, _ = client(sess)
        ps = fetch_item(c, ITEM["water-2l"], DEFAULTS)
        self.assertEqual([p["item_code"] for p in ps], ["mihon:1", "mihon:2"])
        self.assertEqual([r["params"]["page"] for r in sess.requests], [1, 2, 3])  # max_pages=3 で止まる


class HistoryTest(unittest.TestCase):
    def test_save_overwrite_and_series(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            rs, path = build_mod.run("fake", base / "dist", history_dir=base / "h", log_dir=base / "logs",
                                     now=JST_NOW)
            self.assertEqual(path.name, "2026-12-15.json")
            first = json.loads(path.read_text("utf-8"))
            self.assertEqual(first["source"], "fake")
            water = first["items"]["water-2l"]["tables"][0]
            self.assertEqual(water["min_unit_price"], water["top"][0]["unit_price"])
            # 同じ日にもう一度 → 上書き(ファイルは1つ)
            later = datetime.fromisoformat("2026-12-15T23:30:00+09:00")
            save_history(rs, later, base / "h", "fake")
            self.assertEqual([p.name for p in (base / "h").glob("*.json")], ["2026-12-15.json"])
            self.assertEqual(json.loads(path.read_text("utf-8"))["fetched_at"], "2026-12-15T23:30+09:00")
            # UTC で前日でも日本時間の日付で保存。翌日分が増えると推移になる
            save_history(rs, datetime.fromisoformat("2026-12-15T16:00:00+00:00"), base / "h", "fake")
            s = load_series(base / "h")
            self.assertEqual([x[0] for x in s["water-2l"]["L"]], ["2026-12-15", "2026-12-16"])
            self.assertEqual(set(s), set(ITEM))


class FakePipelineTest(unittest.TestCase):
    def test_fake_end_to_end_matches_sample(self):
        """--fake(取得→変換→単価→ランキング→HTML)が、同じ中身の見本と同じ順位になる。"""
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            fake, _ = build_mod.run("fake", base / "fake", history_dir=base / "h", log_dir=base / "l1",
                                    now=JST_NOW)
            sample, _ = build_mod.run("sample", base / "sample", log_dir=base / "l2")
            def summary(rs):
                return {r.item["slug"]: [[(x.name, round(x.unit_price, 6)) for x in t["rows"]] for t in r.tables]
                        for r in rs}
            self.assertEqual(summary(fake), summary(sample))
            html = (base / "fake/index.html").read_text("utf-8")
            self.assertIn("2026-12-15 06:00", html)
            self.assertIn("架空のデータ", html)          # 仮データなので見本の帯と noindex
            self.assertIn('content="noindex"', html)
            self.assertTrue((base / "fake/items/water-2l/index.html").exists())

    def test_fake_session_never_uses_network(self):
        cfg = build_mod.load_config()
        sess = FakeSession(cfg)
        c = RakutenClient(TEST_SETTINGS, sess, min_interval=0, sleep=lambda s: None)
        from tanka.fetch import fetch_all
        data = fetch_all(c, cfg)
        self.assertEqual(len(data["water-2l"]), 12)   # 2ページに分かれた応答をつなぐ
        self.assertEqual([r["params"]["page"] for r in sess.requests if r["params"]["keyword"]
                          == ITEM["water-2l"]["keyword"]], [1, 2])

    def test_api_mode_without_keys_stops(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "dist"
            with self.assertRaises(MissingKeys):
                build_mod.run("api", out, environ={})   # 空の環境(.env も読まない)
            self.assertFalse(out.exists())               # 何も作らない

    def test_main_exit_code_without_keys(self):
        orig = build_mod.run

        def fake_run(*a, **k):
            raise MissingKeys(["RAKUTEN_APP_ID"])
        build_mod.run = fake_run
        try:
            self.assertEqual(build_mod.main([]), build_mod.EXIT_NO_KEYS)
        finally:
            build_mod.run = orig

    def test_api_error_keeps_previous_dist(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "dist"
            out.mkdir()
            (out / "index.html").write_text("yesterday", "utf-8")
            c, _ = client(ScriptedSession([FakeResponse(503, {})] * 4))
            with self.assertRaises(ApiError):
                build_mod.run("api", out, client=c, history_dir=Path(d) / "h", log_dir=Path(d) / "l")
            self.assertEqual((out / "index.html").read_text("utf-8"), "yesterday")
            self.assertFalse((Path(d) / "h").exists())


if __name__ == "__main__":
    unittest.main()
