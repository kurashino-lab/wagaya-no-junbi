"""品目ごとのランキングを作る(計画の「単価の計算ルール」1〜5)。

入力の商品は、API の応答を次の形にそろえた dict(取得部分は作業の進め方 3 で作る):
  name, price, point_rate, review_count, review_average, shop, url, postage_included
  - postage_included: 送料込みなら True(API のどの項目・値で判断するかは公式ドキュメントで確認)
  - url: アフィリエイトリンク(API が返すもの。コードにIDを書かない)
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .calc import effective_price, split_outliers, unit_price
from .parse import parse_quantity

UNIT_LABEL = {"kg": "kg", "g": "g", "L": "L", "ml": "ml", "m": "m", "roll": "ロール", "組": "組"}


@dataclass
class Row:
    name: str
    shop: str
    url: str
    price: int
    point_rate: float
    points: float
    effective: float
    total: float
    unit: str
    detail: str
    unit_price: float
    review_count: int
    review_average: float | None
    rank: int = 0
    extra: dict = field(default_factory=dict)


@dataclass
class Excluded:
    name: str
    shop: str
    reason: str
    kind: str  # "unparsed"(量が読めない・不自然)/ "filter"(送料別・レビュー少)


@dataclass
class Ranking:
    item: dict
    tables: list[dict]          # [{"unit": "L", "label": "1Lあたり", "rows": [Row...]}, ...]
    excluded: list[Excluded]
    total_count: int

    def excluded_summary(self) -> list[tuple[str, int]]:
        """除外の理由を4つに分けた件数(0件の理由は出さない)。並びは判定の順。"""
        counts = {label: 0 for label in EXCLUDE_LABELS}
        for e in self.excluded:
            counts[_exclude_label(e)] += 1
        return [(label, n) for label, n in counts.items() if n]


EXCLUDE_LABELS = ("送料別", "レビュー件数が少ない", "量が読み取れない", "単価が大きく外れる")


def _exclude_label(e: Excluded) -> str:
    if e.kind == "filter":
        return "送料別" if e.reason.startswith("送料別") else "レビュー件数が少ない"
    return "単価が大きく外れる" if e.reason.startswith("単価が") else "量が読み取れない"


def rank_item(item: dict, products: list[dict], defaults: dict) -> Ranking:
    min_review = item.get("min_review_count", defaults.get("min_review_count", 10))
    top_n = item.get("top_n", defaults.get("top_n", 10))
    excluded: list[Excluded] = []
    by_unit: dict[str, list[Row]] = {}

    for p in products:
        name, shop = p["name"], p.get("shop", "")
        if not p.get("postage_included"):
            excluded.append(Excluded(name, shop, "送料別(単価が正しく出せない)", "filter"))
            continue
        if int(p.get("review_count") or 0) < min_review:
            excluded.append(Excluded(name, shop, f"レビュー{min_review}件未満", "filter"))
            continue
        q = parse_quantity(name, item)
        if not q.ok:
            excluded.append(Excluded(name, shop, q.reason, "unparsed"))
            continue
        price, rate = int(p["price"]), float(p.get("point_rate") or 0)
        eff = effective_price(price, rate)
        by_unit.setdefault(q.unit, []).append(Row(
            name=name, shop=shop, url=p.get("url", ""), price=price, point_rate=rate,
            points=price - eff, effective=eff, total=q.total, unit=q.unit, detail=q.detail,
            unit_price=unit_price(price, rate, q.total),
            review_count=int(p.get("review_count") or 0), review_average=p.get("review_average"),
            extra=q.extra,
        ))

    tables = []
    order = [u for u in _units(item) if u in by_unit] + [u for u in by_unit if u not in _units(item)]
    for u in order:
        rows = by_unit[u]
        keep, drop = split_outliers([r.unit_price for r in rows])
        for i in drop:
            excluded.append(Excluded(rows[i].name, rows[i].shop,
                                     "単価が同じ品目の中央値から3倍以上外れる", "unparsed"))
        kept = sorted((rows[i] for i in keep), key=lambda r: (r.unit_price, -r.review_count))[:top_n]
        for n, r in enumerate(kept, 1):
            r.rank = n
        tables.append({"unit": u, "u": UNIT_LABEL.get(u, u), "label": f"1{UNIT_LABEL.get(u, u)}あたり", "rows": kept})

    return Ranking(item=item, tables=tables, excluded=excluded, total_count=len(products))


def _units(item: dict) -> list[str]:
    cfg = {"set": "組", "roll": "roll"}
    out = [cfg.get(item["unit"], item["unit"])]
    if item.get("alt_unit"):
        out.append(cfg.get(item["alt_unit"], item["alt_unit"]))
    return out
