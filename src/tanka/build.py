"""静的サイトを dist/ に生成する(src を PYTHONPATH に入れて実行する。tests/ も参照)。

  python -m tanka.build --sample   見本:samples/sample_products.json(架空)から生成。APIを呼ばない
  python -m tanka.build --fake     仮のAPI:samples/fake_api/(架空の応答)を通して「取得→変換→単価→ランキング→HTML」
                                   ネットに出ない。履歴は data/history_fake/ に書く(git に入れない)
  python -m tanka.build --guides   読みものだけ:APIもキーも要らない。publish: false の読みものと、ランキングは作らない
  python -m tanka.build            本番:楽天の商品検索APIから取得。履歴は data/history/YYYY-MM-DD.json
                                   キーが無いときは何もせず終了コード 3 で止まる

キー・アフィリエイトID・サイトURLは環境変数(.env)からだけ読む(fetch.py)。
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from .history import load_series
from .cost import cost_page, lessons_page, sim_page
from .rank import Ranking, rank_item
from .shindan import shindan_page
from .trend import merge_today, trend_chart

ROOT = Path(__file__).resolve().parents[2]
JST = timezone(timedelta(hours=9))

SITE = {
    "name": "わが家のじゅんび",
    "url": "https://wagaya-no-junbi.pages.dev/",
    "description": "楽天市場の日用品を、送料込み・ポイント差し引き後の「1単位あたりの実質価格」で比べるサイト",
    "pr_text": "本ページは楽天アフィリエイトを利用しています",
    "price_note": "価格は変動します。購入前に楽天市場でご確認ください",
    # お問い合わせ:GitHub の Issues(運営者の表記は「<サイト名> 運営者(個人)」)
    "contact_url": "https://github.com/kurashino-lab/wagaya-no-junbi/issues",
    "contact_label": "GitHub の Issues(要GitHubアカウント)",
    # アクセス解析(Cloudflare Web Analytics)の計測タグの場所。Pages の画面で有効にすると自動で入るので、
    # そのときは None のままにする(両方入れると二重に数える)。手で入れるときだけトークンを書く
    "analytics_token": None,
}

GUIDES_DESCRIPTION = "小学校の入学準備・進級準備のチェックリストと、費用・習い事・宿題・ます計算の無料の道具。登録なしで使えます。"

TOOLS = ("cost", "lessons", "masu", "homework", "shindan")   # 道具のページ(config/<名前>.yaml、templates/<名前>.html、static/<名前>.js)

TOOL_GROUPS = (("お金の道具", ("cost", "lessons")), ("おうち学習の道具", ("masu", "homework")))   # トップの「べんりな道具」のくくり

# 読みものだけのサイトのトップの入口(道具は、下の「べんりな道具」に出す)。
# 1つあたり計算(calc/)は、トップとページ一覧からは外した(2027-01-02)。ページは残してある
TOP_DOORS = [
    {"href": "guides/nyuen/", "name": "入園準備", "text": "年齢ごとの物", "icon": "🐣", "color": "c-blue"},
    {"href": "guides/nyugaku/", "name": "入学準備", "text": "いつ・いくら", "icon": "🎒", "color": "c-orange"},
    {"href": "guides/shinkyu/", "name": "進級準備", "text": "見直す物", "icon": "📚", "color": "c-green"},
]


def load_config(root: Path = ROOT) -> dict:
    return yaml.safe_load((root / "config/items.yaml").read_text("utf-8"))


def load_guides(root: Path = ROOT, drafts: bool = False) -> list[dict]:
    """読みもの(config/guides/*.yaml)。値段は持たない。リンクは rakuten_url があるときだけ出す。"""
    d = root / "config/guides"
    gs = [yaml.safe_load(p.read_text("utf-8")) for p in sorted(d.glob("*.yaml"))] if d.is_dir() else []
    # publish: draft は公開のOK待ち。確認用(--preview)にだけ、いちばん後ろに出す
    return [g for g in gs if g.get("publish") != "draft"] + [g for g in gs if drafts and g.get("publish") == "draft"]


def _env(root: Path) -> Environment:
    env = Environment(loader=FileSystemLoader(root / "templates"),
                      autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)
    env.filters["yen"] = lambda v: f"{v:,.0f}"
    env.filters["num"] = lambda v: f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}".rstrip("0").rstrip(".")
    env.filters["uprice"] = _fmt_unit_price
    return env


def _fmt_unit_price(v: float) -> str:
    """単価の表示桁:1円以上は小数1桁、1円未満は小数2〜3桁。"""
    if v >= 100:
        return f"{v:,.0f}"
    if v >= 1:
        return f"{v:,.1f}"
    if v >= 0.1:
        return f"{v:.2f}"
    return f"{v:.3f}"


def build(products_by_slug: dict[str, list[dict]], fetched_at: datetime, out: Path,
          root: Path = ROOT, sample: bool = False, log_dir: Path | None = None,
          series: dict | None = None) -> list[Ranking]:
    cfg = load_config(root)
    defaults = cfg.get("defaults", {})
    items = [i for i in cfg["items"] if i["slug"] in products_by_slug]
    rankings = [rank_item(i, products_by_slug[i["slug"]], defaults) for i in items]
    _add_trends(rankings, series or {}, fetched_at)

    _reset_out(out, root)
    env = _env(root)
    common = {"site": SITE, "sample": sample,
              "fetched_at": fetched_at.astimezone(JST).strftime("%Y-%m-%d %H:%M"),
              "nav": [{"slug": r.item["slug"], "name": r.item.get("nav_name") or r.item["name"]}
                     for r in rankings]}
    guides = load_guides(root)
    common["guides"] = [{"slug": g["slug"], "name": g.get("nav_name") or g["title"]} for g in guides]

    _write(out / "index.html", env.get_template("index.html").render(
        **common, root="./", rankings=rankings, page_title=None))
    for r in rankings:
        _write(out / "items" / r.item["slug"] / "index.html", env.get_template("item.html").render(
            **common, root="../../", r=r, page_title=r.item["name"] + "の単価ランキング", current=r.item["slug"],
            top_n=r.item.get("top_n", defaults.get("top_n", 10))))
    _write(out / "about" / "index.html", env.get_template("about.html").render(
        **common, root="../", page_title="このサイトについて",
        items=cfg["items"], defaults={"min_review_count": defaults.get("min_review_count", 10),
                                      "top_n": defaults.get("top_n", 10)},
        outlier_ratio=_ratio_text()))
    for g in guides:
        _write(out / "guides" / g["slug"] / "index.html", _guide_template(env, g).render(
            **common, root="../../", page_title=g.get("search_title") or g["title"], g=g))

    _write_unparsed(rankings, log_dir or (root / "logs"), fetched_at, sample)
    return rankings


GUIDE_LINK_PREFIX = "https://a.r10.to/"   # 楽天アフィリエイトの画面で作った短縮URLだけを許す


GUIDE_LINK_KINDS = ("item", "search", "store", "none")   # 商品1点/検索結果/店のページ/リンクを出さない


def build_guides(out: Path, root: Path = ROOT, preview: bool = False) -> list[dict]:
    """読みものだけのサイトを作る(楽天APIが使えるまでの公開用)。

    ランキングは中身が架空のデータしかないので、ページもメニューも作らない。
    preview=True は手元の確認用:リンクを作っていない所に「リンクの場所」を出し、noindex を付ける(公開には使わない)。
    """
    guides = [g for g in load_guides(root, drafts=preview) if g.get("publish", True)]
    entries = [e for g in guides for grp in g["groups"] for e in grp["entries"]]
    for e in entries:
        url = e.get("rakuten_url")
        if url and not url.startswith(GUIDE_LINK_PREFIX):
            raise ValueError(f"{e['name']}: rakuten_url は {GUIDE_LINK_PREFIX} で始まるものだけ使えます")
        if e.get("rakuten_item") and not url:
            raise ValueError(f"{e['name']}: rakuten_item があるのに rakuten_url がありません")
        kind = e.get("link")
        if kind is not None and kind not in GUIDE_LINK_KINDS:
            raise ValueError(f"{e['name']}: link は {'/'.join(GUIDE_LINK_KINDS)} のどれかにしてください")
        if url and (kind == "none" or (kind == "item") != bool(e.get("rakuten_item")) and kind is not None):
            raise ValueError(f"{e['name']}: link: {kind} と rakuten_url / rakuten_item が合っていません")

    has_nyuen = any(g["slug"] == "nyuen" for g in guides)   # 入園準備を出すときは、トップの題と説明も合わせる
    description = GUIDES_DESCRIPTION.replace("小学校の入学準備", "入園準備・小学校の入学準備") if has_nyuen else GUIDES_DESCRIPTION

    _reset_out(out, root)
    env = _env(root)
    # 道具:公開のOKが出るまで(publish: draft)、確認用にだけ出す。公開用には部品のファイルも残さない
    tools = {}
    for name in TOOLS:
        f = root / "config" / f"{name}.yaml"
        c = yaml.safe_load(f.read_text("utf-8")) if f.exists() else None
        if c and (preview or c.get("publish") != "draft"):
            tools[name] = c
        else:
            (out / "static" / f"{name}.js").unlink(missing_ok=True)
    if "shindan" not in tools:
        (out / "static/shindan.css").unlink(missing_ok=True)
        for f in (out / "static").glob("og_shindan*.png"):
            f.unlink()
    if not tools:
        for f in ("tool.js", "tool.css"):
            (out / "static" / f).unlink(missing_ok=True)
    common = {"site": {**SITE, "description": description}, "sample": False, "guides_only": True, "preview": preview, "nav": [], "tools": [{"slug": k, "name": c["nav_name"], **c["door"]} for k, c in tools.items()],
              "chara": yaml.safe_load((root / "config/chara.yaml").read_text("utf-8")),
              "guides": [{"slug": g["slug"], "name": g.get("nav_name") or g["title"]} for g in guides]}
    _write(out / "index.html", env.get_template("index_guides.html").render(
        **common, root="./", path="", page_title="入園準備・小学校の入学準備・進級準備" if has_nyuen else "小学校の入学準備・進級準備",
        has_nyuen=has_nyuen, shindan=next((t for t in common["tools"] if t["slug"] == "shindan"), None), top_title="入園・入学・進級の準備" if has_nyuen else "小学生の準備と買い物",
        tool_groups=[{"name": n, "tools": ts} for n, slugs in TOOL_GROUPS if (ts := [t for s in slugs for t in common["tools"] if t["slug"] == s])],
        doors=[d for d in TOP_DOORS if d["href"] in {f"guides/{g['slug']}/" for g in guides}]))
    _write(out / "about" / "index.html", env.get_template("about_guides.html").render(
        **common, root="../", path="about/", page_title="このサイトについて", og_title="わが家のじゅんびについて", page_description="このサイトの運営者、一覧と値段の目安の作り方、広告(PR)、免責事項の説明です。",
        has_items=any(e.get("rakuten_item") for e in entries)))
    # 404.html がないと、Cloudflare Pages は無いURLにもトップを出す
    _write(out / "404.html", env.get_template("404.html").render(**common, root="/", page_title="ページが見つかりません"))
    for g in guides:
        _write(out / "guides" / g["slug"] / "index.html", _guide_template(env, g).render(
            **common, root="../../", path=f"guides/{g['slug']}/", page_title=g.get("search_title") or g["title"], og_title=g["title"], g=g,
            sim=sim_page(g, yaml.safe_load((root / "config/bulk.yaml").read_text("utf-8"))) if g.get("sim") else None))
    _write(out / "calc" / "index.html", env.get_template("calc.html").render(
        **common, root="../", path="calc/", page_title="1つあたり計算", page_description="2つの商品の値段・送料・数を入れると、1つあたりの値段と差が出る計算のページです。"))
    for name, c in tools.items():
        if name == "cost":
            data = cost_page(c, next(g for g in guides if g["slug"] == "nyugaku"))
        elif name == "shindan":
            data = shindan_page(c, {g["slug"]: g for g in guides}, *(yaml.safe_load((root / f"config/{n}.yaml").read_text("utf-8")) for n in ("cost", "bulk", "lessons")), common["chara"]["icons"])
            # 結果を送ったときに、タイプの名前と絵のカードが出るページ。中身は shindan/ と同じで、検索には shindan/ だけを知らせる
            for t in c["types"]:
                _write(out / name / t["slug"] / "index.html", env.get_template("shindan.html").render(
                    **common, root="../../", path=f"shindan/{t['slug']}/", canonical="shindan/", og_image=f"og_shindan_{t['slug']}.png", og_alt=t["name"],
                    page_title=c["title"], og_title=f"「{t['name'].replace(' ', '')}」でした", page_description=c["description"], **data))
        else:
            for x in c.get("goods", []):       # 楽天のリンクの決まりは、読みものと同じ
                if x["rakuten_url"] and not x["rakuten_url"].startswith(GUIDE_LINK_PREFIX):
                    raise ValueError(f"{x['name']}: rakuten_url は {GUIDE_LINK_PREFIX} で始まるものだけ使えます")
            data = lessons_page(c) if name == "lessons" else {"c": c}
        _write(out / name / "index.html", env.get_template(f"{name}.html").render(
            **common, root="../", path=f"{name}/", page_title=c.get("search_title") or c["title"], og_title=c["title"],
            page_description=c.get("search_description") or c["description"], og_image="og_shindan.png" if name == "shindan" else None, **data))
    if not preview:
        _write_sitemap(out)
        # 検索エンジンに、ページの一覧の場所を知らせる。どのページも、読むのを止めない
        _write(out / "robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE['url']}sitemap.xml\n")
    return guides


def _write_sitemap(out: Path) -> None:
    """検索エンジンに渡すページの一覧。作ったページから拾うので、足し忘れが起きない(404 は入らない)。"""
    paths = sorted(p.parent.relative_to(out).as_posix() for p in out.rglob("index.html"))
    paths = [p for p in paths if not p.startswith("shindan/")]      # しんだんのタイプ別のページは、shindan/ と同じ中身
    urls = "".join(f"  <url><loc>{SITE['url']}{'' if p == '.' else p + '/'}</loc></url>\n" for p in paths)
    _write(out / "sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n')


def _guide_template(env: Environment, g: dict):
    """layout: short は1品目1行の形(入学準備・進級準備など)。書いていないものは、ポイントの文つきの形。"""
    return env.get_template("guide_short.html" if g.get("layout") == "short" else "guide.html")


def _reset_out(out: Path, root: Path) -> None:
    """dist/ の中身だけを入れ替える(フォルダ自体は残す。手元の確認用サーバーが開いていても動くように)"""
    out.mkdir(parents=True, exist_ok=True)
    for child in out.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    shutil.copytree(root / "static", out / "static", ignore=shutil.ignore_patterns(".gitkeep"))


def _add_trends(rankings: list[Ranking], series: dict, fetched_at: datetime) -> None:
    """各表に「1位の単価の推移」を付ける。保存ずみの記録に今回の1位を足して描く。"""
    day = fetched_at.astimezone(JST).date().isoformat()
    for r in rankings:
        for t in r.tables:
            past = [(d, v) for d, v in series.get(r.item["slug"], {}).get(t["unit"], [])]
            t["trend"] = trend_chart(merge_today(past, day, t["rows"][0].unit_price)) if t["rows"] else None


def _ratio_text() -> str:
    """外れ値の倍率(calc.split_outliers の既定値)を about に出す。"""
    import inspect
    from .calc import split_outliers
    v = inspect.signature(split_outliers).parameters["ratio"].default
    return f"{v:g}"


def _write(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8", newline="\n")


def _write_unparsed(rankings: list[Ranking], log_dir: Path, fetched_at: datetime, sample: bool) -> None:
    """量が読めない・不自然で外した商品を記録する(送料別・レビュー少は filter として同じ表に残す)。"""
    log_dir.mkdir(parents=True, exist_ok=True)
    name = "unparsed_sample.csv" if sample else "unparsed.csv"
    with (log_dir / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["fetched_at", "item", "kind", "reason", "shop", "name"])
        for r in rankings:
            for e in r.excluded:
                w.writerow([fetched_at.astimezone(JST).isoformat(timespec="minutes"),
                            r.item["slug"], e.kind, e.reason, e.shop, e.name])


EXIT_NO_KEYS = 3


def run(mode: str, out: Path, root: Path = ROOT, history_dir: Path | None = None,
        log_dir: Path | None = None, client=None, now: datetime | None = None,
        environ: dict | None = None) -> tuple[list[Ranking], Path | None]:
    """mode: "sample" / "fake" / "api"。戻り値:(ランキング, 書いた履歴ファイル or None)。"""
    from .fetch import fake_client, fetch_all, load_settings, RakutenClient
    from .history import save_history

    if mode == "sample":
        data = json.loads((root / "samples/sample_products.json").read_text("utf-8"))
        return build(data["items"], datetime.fromisoformat(data["fetched_at"]), out,
                     root=root, sample=True, log_dir=log_dir,
                     series=json.loads((root / "samples/sample_history.json").read_text("utf-8"))["series"]), None

    cfg = load_config(root)
    if client is None:
        client = fake_client(cfg, root / "samples/fake_api") if mode == "fake" \
            else RakutenClient(load_settings(environ))
    fetched_at = now or datetime.now(JST)
    products = fetch_all(client, cfg)
    is_fake = mode == "fake"
    hdir = history_dir or (root / ("data/history_fake" if is_fake else "data/history"))
    rankings = build(products, fetched_at, out, root=root, sample=is_fake, log_dir=log_dir,
                     series=load_series(hdir))
    path = save_history(rankings, fetched_at, hdir, source="fake" if is_fake else "rakuten-api")
    return rankings, path


def main(argv: list[str] | None = None) -> int:
    from .fetch import ApiError, MissingKeys

    ap = argparse.ArgumentParser(description="わが家のじゅんびを dist/ に生成する")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--sample", action="store_true", help="架空のデータで見本を作る(APIを呼ばない)")
    g.add_argument("--fake", action="store_true", help="架空のAPI応答で取得から通す(ネットに出ない)")
    g.add_argument("--guides", action="store_true", help="読みものだけを作る(APIもキーも要らない)")
    ap.add_argument("--preview", action="store_true", help="--guides と使う。未作成のリンクの場所を出す(手元の確認用。公開しない)")
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--history-dir", default=None, help="履歴の保存先(既定:本番 data/history、--fake data/history_fake)")
    a = ap.parse_args(argv)
    if a.preview and not a.guides:
        ap.error("--preview は --guides と一緒に使ってください")
    if a.guides:
        for x in build_guides(Path(a.out), preview=a.preview):
            print(f"{x['slug']}: {sum(len(grp['entries']) for grp in x['groups'])}品目")
        print(f"→ {a.out}")
        return 0
    mode = "sample" if a.sample else "fake" if a.fake else "api"
    try:
        rs, hist = run(mode, Path(a.out), history_dir=Path(a.history_dir) if a.history_dir else None)
    except MissingKeys as e:
        print(f"{e}。.env か GitHub Secrets を設定してください。何もせずに止めます")
        return EXIT_NO_KEYS
    except ApiError as e:
        print(f"取得に失敗したため、ページは作りませんでした:{e}")
        return 1
    for r in rs:
        n = sum(len(t["rows"]) for t in r.tables)
        print(f"{r.item['slug']}: {r.total_count}件中 {n}件を掲載、{len(r.excluded)}件を除外")
    if hist:
        print(f"履歴 → {hist.relative_to(ROOT) if hist.is_relative_to(ROOT) else hist}")
    print(f"→ {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
