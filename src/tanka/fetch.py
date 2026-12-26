"""楽天市場 商品検索API のクライアントと、応答を内部の商品形式にそろえる変換。

キー・ID・サイトURLは環境変数からだけ読む(手元は .env、本番は GitHub Secrets):
  RAKUTEN_APP_ID       applicationId(クエリで渡す)
  RAKUTEN_ACCESS_KEY   accessKey(ヘッダーで渡す)
  RAKUTEN_AFFILIATE_ID affiliateId(空なら付けない)
  SITE_URL             Referer に付ける(RAKUTEN Developers に登録したサイトURL)

守ること:
  - 1秒に1回以下(リクエストの間を min_interval 秒あける)
  - 失敗したら待って最大3回まで再試行(429・5xx・通信エラーだけ。400/403 は直さないと通らないので再試行しない)
  - キーの値はログ・例外・出力に出さない

未確認(公式ドキュメントが開けたら確かめる。仕様メモの「未確認」1〜4):
  - Referer が必須か・登録URLと完全一致が要るか
  - 入力パラメータ名(NGKeyword・genreId・hits の上限など)
  - 応答の postageFlag の値の意味(ここでは 0=送料込み と仮定。POSTAGE_INCLUDED_FLAG の1か所だけ直せばよい)
  - レート制限の正式な数字
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]

API_URL = "https://openapi.rakuten.co.jp/services/api/IchibaItem/Search/20220601"
ENV_NAMES = ("RAKUTEN_APP_ID", "RAKUTEN_ACCESS_KEY", "RAKUTEN_AFFILIATE_ID", "SITE_URL")
REQUIRED = ("RAKUTEN_APP_ID", "RAKUTEN_ACCESS_KEY", "SITE_URL")

POSTAGE_INCLUDED_FLAG = 0   # 応答の postageFlag がこの値なら送料込み(未確認 3)
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_RETRIES = 3
TIMEOUT = 20

log = logging.getLogger(__name__)


class MissingKeys(Exception):
    """必要な環境変数が空。名前だけを持つ(値は持たない)。"""

    def __init__(self, names: list[str]):
        self.names = names
        super().__init__("環境変数が設定されていません: " + ", ".join(names))


class ApiError(Exception):
    """API がエラーを返した・再試行しても通らなかった。"""

    def __init__(self, message: str, status: int | None = None):
        self.status = status
        super().__init__(message)


@dataclass(frozen=True)
class Settings:
    app_id: str
    access_key: str
    affiliate_id: str
    site_url: str

    def __repr__(self) -> str:  # 値を出さない
        return (f"Settings(app_id={'set' if self.app_id else 'empty'}, "
                f"access_key={'set' if self.access_key else 'empty'}, "
                f"affiliate_id={'set' if self.affiliate_id else 'empty'}, site_url={self.site_url!r})")

    __str__ = __repr__


def load_settings(environ: dict[str, str] | None = None, dotenv_path: Path | None = None) -> Settings:
    """環境変数から設定を読む。environ を渡さないときは .env があれば先に読む(既にある環境変数は上書きしない)。"""
    if environ is None:
        path = dotenv_path or (ROOT / ".env")
        if path.exists():
            from dotenv import load_dotenv
            load_dotenv(path, override=False)
        environ = dict(os.environ)
    vals = {k: (environ.get(k) or "").strip() for k in ENV_NAMES}
    missing = [k for k in REQUIRED if not vals[k]]
    if missing:
        raise MissingKeys(missing)
    return Settings(vals["RAKUTEN_APP_ID"], vals["RAKUTEN_ACCESS_KEY"],
                    vals["RAKUTEN_AFFILIATE_ID"], vals["SITE_URL"])


def build_params(item: dict, defaults: dict, page: int = 1) -> dict[str, Any]:
    """品目の設定(items.yaml)から検索パラメータを作る。キー類はここでは入れない。"""
    p: dict[str, Any] = {
        "keyword": item["keyword"],
        "hits": item.get("hits_per_page", defaults.get("hits_per_page", 30)),
        "page": page,
        "formatVersion": 2,
        "availability": 1,
    }
    if item.get("genre_id"):
        p["genreId"] = item["genre_id"]
    ng = item.get("ng_keywords") or []
    if ng:
        p["NGKeyword"] = " ".join(ng)
    return p


class RakutenClient:
    """商品検索API を呼ぶ。session は requests.Session 互換(get(url, params=, headers=, timeout=))。"""

    def __init__(self, settings: Settings, session: Any = None, *, url: str = API_URL,
                 min_interval: float = 1.0, max_retries: int = MAX_RETRIES, backoff: float = 2.0,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        if session is None:
            import requests
            session = requests.Session()
        self.settings, self.session, self.url = settings, session, url
        self.min_interval, self.max_retries, self.backoff = min_interval, max_retries, backoff
        self._sleep, self._clock = sleep, clock
        self._last: float | None = None
        self.calls = 0

    def _wait_turn(self) -> None:
        if self._last is not None:
            gap = self._clock() - self._last
            if gap < self.min_interval:
                self._sleep(self.min_interval - gap)
        self._last = self._clock()

    def _request_args(self, params: dict) -> tuple[dict, dict]:
        q = dict(params)
        q["applicationId"] = self.settings.app_id
        if self.settings.affiliate_id:
            q["affiliateId"] = self.settings.affiliate_id
        headers = {"accessKey": self.settings.access_key, "Referer": self.settings.site_url,
                   "User-Agent": "wagaya-no-junbi/1.0"}
        return q, headers

    def search(self, params: dict) -> dict:
        """1ページ分を取得して JSON(dict)を返す。404(該当なし)は空の結果として返す。"""
        q, headers = self._request_args(params)
        attempt = 0
        while True:
            self._wait_turn()
            self.calls += 1
            status, detail, retry_after = None, "", None
            try:
                r = self.session.get(self.url, params=q, headers=headers, timeout=TIMEOUT)
                status = r.status_code
                if status == 200:
                    return r.json()
                if status == 404:
                    return {"count": 0, "page": params.get("page", 1), "pageCount": 0, "Items": []}
                detail = _error_text(r)
                retry_after = _retry_after(r)
            except ApiError:
                raise
            except Exception as e:  # 通信エラー(requests.ConnectionError・Timeout など)
                detail = type(e).__name__
            retryable = status is None or status in RETRY_STATUS
            if not retryable or attempt >= self.max_retries:
                raise ApiError(f"商品検索APIが失敗しました(HTTP {status}、{detail}、"
                               f"keyword={params.get('keyword')!r} page={params.get('page')})", status)
            attempt += 1
            wait = retry_after if retry_after is not None else self.backoff * (2 ** (attempt - 1))
            log.warning("HTTP %s(%s)。%.1f秒待って再試行 %d/%d", status, detail, wait, attempt, self.max_retries)
            self._sleep(wait)


def _error_text(r: Any) -> str:
    """エラー本文の要点だけ(キーは含まれない想定だが、念のため長さを切る)。"""
    try:
        j = r.json()
    except Exception:
        return ""
    if isinstance(j, dict):
        if "error_description" in j or "error" in j:
            return str(j.get("error_description") or j.get("error"))[:200]
        errs = j.get("errors")
        if isinstance(errs, dict):
            return f"{errs.get('errorCode', '')} {errs.get('errorMessage', '')}".strip()[:200]
    return ""


def _retry_after(r: Any) -> float | None:
    v = (getattr(r, "headers", None) or {}).get("Retry-After")
    try:
        return min(float(v), 60.0) if v is not None else None
    except ValueError:
        return None


# ---- 応答 → 内部の商品形式(samples/sample_products.json と同じ形) ----

def to_product(raw: dict) -> dict:
    """API の商品1件を、rank.py が読む形にそろえる。formatVersion=1 の {"Item": {...}} も受ける。"""
    it = raw.get("Item", raw)
    rc = it.get("reviewCount")
    ra = it.get("reviewAverage")
    return {
        "name": str(it.get("itemName", "")).strip(),
        "price": int(it.get("itemPrice") or 0),
        "point_rate": float(it.get("pointRate") or 0),
        "review_count": int(rc or 0),
        "review_average": float(ra) if ra not in (None, "") else None,
        "shop": str(it.get("shopName", "")),
        # アフィリエイトIDを付けて呼べば affiliateUrl が入る。空なら商品ページのURL
        "url": it.get("affiliateUrl") or it.get("itemUrl", ""),
        "postage_included": _int_or_none(it.get("postageFlag")) == POSTAGE_INCLUDED_FLAG,
        "item_code": str(it.get("itemCode", "")),
    }


def _int_or_none(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def to_products(response: dict) -> list[dict]:
    out = []
    for raw in response.get("Items") or []:
        p = to_product(raw)
        if p["name"] and p["price"] > 0:
            out.append(p)
    return out


def fetch_item(client: RakutenClient, item: dict, defaults: dict) -> list[dict]:
    """1品目を最大 max_pages ページ取得し、itemCode の重複を除いて返す。"""
    max_pages = item.get("max_pages", defaults.get("max_pages", 3))
    seen, products = set(), []
    page = 1
    while page <= max_pages:
        resp = client.search(build_params(item, defaults, page))
        for p in to_products(resp):
            key = p["item_code"] or (p["shop"], p["name"])
            if key in seen:
                continue
            seen.add(key)
            products.append(p)
        if page >= int(resp.get("pageCount") or 0):
            break
        page += 1
    return products


def fetch_all(client: RakutenClient, cfg: dict) -> dict[str, list[dict]]:
    defaults = cfg.get("defaults", {})
    return {i["slug"]: fetch_item(client, i, defaults) for i in cfg["items"]}


# ---- 仮のAPI(--fake 用。ネットに出ない) ----

class FakeResponse:
    def __init__(self, status_code: int, body: Any, headers: dict | None = None):
        self.status_code, self._body, self.headers = status_code, body, headers or {}

    def json(self) -> Any:
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeSession:
    """samples/fake_api/<slug>.json(2ページ目以降は <slug>.p2.json)を返す。keyword で品目を見分ける。"""

    def __init__(self, cfg: dict, fake_dir: Path = ROOT / "samples/fake_api"):
        self.by_keyword = {i["keyword"]: i["slug"] for i in cfg["items"]}
        self.fake_dir = fake_dir
        self.requests: list[dict] = []

    def get(self, url: str, params: dict | None = None, headers: dict | None = None, timeout: Any = None):
        params = params or {}
        self.requests.append({"url": url, "params": dict(params), "headers": dict(headers or {})})
        slug = self.by_keyword.get(params.get("keyword"))
        page = int(params.get("page", 1))
        if slug is None:
            return FakeResponse(404, {"error": "not_found", "error_description": "fake: unknown keyword"})
        path = self.fake_dir / (f"{slug}.json" if page == 1 else f"{slug}.p{page}.json")
        if not path.exists():
            return FakeResponse(404, {"error": "not_found", "error_description": "fake: no page"})
        return FakeResponse(200, json.loads(path.read_text("utf-8")))


FAKE_SETTINGS = Settings(app_id="fake-app-id", access_key="fake-access-key", affiliate_id="",
                         site_url="https://example.invalid/")


def fake_client(cfg: dict, fake_dir: Path = ROOT / "samples/fake_api") -> RakutenClient:
    """ネットに出ない仮のクライアント(待ち時間なし)。"""
    return RakutenClient(FAKE_SETTINGS, FakeSession(cfg, fake_dir), min_interval=0.0,
                         sleep=lambda s: None)
