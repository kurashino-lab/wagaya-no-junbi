"""「1位の単価の推移」の折れ線グラフ(SVG)に使う座標を計算する。描くのは templates/_trend.html。

- 1位の単価だけの1本線。日付の間隔どおりに置き、記録がない日は点を打たない(値を補わない)
- 縦軸は変化が見えるよう0から始めない(ページにもそう書く)
- 記録が2日分に満たないときは None(ページには「たまったら表示」と出す)
"""
from __future__ import annotations

import math
from datetime import date

MAX_DAYS = 90
W, H = 360, 190
LEFT, RIGHT, TOP, BOTTOM = 50, 14, 24, 26


def merge_today(points: list[tuple[str, float]], day: str, value: float) -> list[tuple[str, float]]:
    """保存ずみの記録に今回の値を足す(同じ日は今回の値で置き換え、先の日付は使わない)。"""
    return sorted([(d, v) for d, v in points if d < day] + [(day, value)])


def trend_chart(points: list[tuple[str, float]], max_days: int = MAX_DAYS) -> dict | None:
    if not points:
        return None
    pts = [(date.fromisoformat(d), float(v)) for d, v in sorted(points)]
    last = pts[-1][0]
    pts = [(d, v) for d, v in pts if (last - d).days < max_days]
    if len(pts) < 2:
        return None

    values = [v for _, v in pts]
    ticks, decimals = _ticks(min(values), max(values))
    lo, hi = ticks[0], ticks[-1]
    first, span = pts[0][0], (last - pts[0][0]).days

    def x(d: date) -> float:
        return round(LEFT + (W - LEFT - RIGHT) * (d - first).days / span, 1)

    def y(v: float) -> float:
        return round(TOP + (H - TOP - BOTTOM) * (hi - v) / (hi - lo), 1)

    dots = [{"x": x(d), "y": y(v), "date": d.isoformat(), "value": v} for d, v in pts]
    return {
        "w": W, "h": H, "left": LEFT, "right": W - RIGHT, "base": H - BOTTOM,
        "line": " ".join(f"{p['x']},{p['y']}" for p in dots), "dots": dots,
        "yticks": [{"y": y(t), "text": f"{t:,.{decimals}f}"} for t in ticks],
        "start": _md(first), "end": _md(last), "days": len(dots), "last": dots[-1],
    }


def _md(d: date) -> str:
    return f"{d.month}/{d.day}"


def _ticks(lo: float, hi: float) -> tuple[list[float], int]:
    """切りのよい目盛り(1・2・5×10^n)と小数の桁数。値がずっと同じときは上下に少し幅を持たせる。"""
    if hi - lo < hi * 0.02:
        pad = (hi * 0.02 - (hi - lo)) / 2
        lo, hi = lo - pad, hi + pad
    raw = (hi - lo) / 3
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw * 0.999)
    a, b = math.floor(lo / step + 1e-9), math.ceil(hi / step - 1e-9)
    decimals = max(0, -math.floor(math.log10(step) + 1e-9))
    return [round(i * step, 10) for i in range(a, b + 1)], decimals
