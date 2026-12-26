"""実質価格・実質単価と、不自然な単価の除外(計画の「単価の計算ルール」2・4)。"""
from __future__ import annotations

from statistics import median


def effective_price(price: int, point_rate: int | float) -> float:
    """実質価格 = 価格 − 付与ポイント(価格 × ポイント倍率 / 100)。

    point_rate は API の pointRate(倍率。1 なら 1%)。通常時は商品ごとの倍率だけで計算する。
    """
    if price <= 0:
        raise ValueError("price must be positive")
    rate = max(float(point_rate or 0), 0.0)
    return price - price * rate / 100.0


def unit_price(price: int, point_rate: int | float, total: float) -> float:
    """1単位あたりの実質価格。"""
    if total <= 0:
        raise ValueError("total must be positive")
    return effective_price(price, point_rate) / total


def split_outliers(unit_prices: list[float], ratio: float = 3.0) -> tuple[list[int], list[int]]:
    """同じ品目の中央値から ratio 倍以上外れる単価を除く。

    戻り値:(残す添字, 外す添字)。件数が3未満のときは判定しない(全部残す)。
    """
    idx = list(range(len(unit_prices)))
    if len(unit_prices) < 3:
        return idx, []
    med = median(unit_prices)
    keep, drop = [], []
    for i, u in zip(idx, unit_prices):
        (drop if (u > med * ratio or u < med / ratio) else keep).append(i)
    return keep, drop
