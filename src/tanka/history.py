"""日ごとの結果を data/history/YYYY-MM-DD.json に保存する(同じ日は上書き)。

最安単価の推移を後でグラフにできるよう、品目・単位ごとに min_unit_price と上位の数字だけを残す。
日付は日本時間。API のデータ保存の決まり(仕様メモ 未確認 6)を確かめたら、残す項目を見直す。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .rank import Ranking

JST = timezone(timedelta(hours=9))
FORMAT_VERSION = 1


def snapshot(rankings: list[Ranking], fetched_at: datetime, source: str) -> dict:
    items = {}
    for r in rankings:
        tables = []
        for t in r.tables:
            rows = t["rows"]
            tables.append({
                "unit": t["unit"],
                "label": t["label"],
                "count": len(rows),
                "min_unit_price": round(rows[0].unit_price, 4) if rows else None,
                "median_unit_price": round(_median([x.unit_price for x in rows]), 4) if rows else None,
                "top": [{"rank": x.rank, "name": x.name, "shop": x.shop, "price": x.price,
                         "point_rate": x.point_rate, "total": x.total,
                         "unit_price": round(x.unit_price, 4)} for x in rows],
            })
        items[r.item["slug"]] = {"name": r.item["name"], "total_count": r.total_count,
                                 "excluded_count": len(r.excluded), "tables": tables}
    jst = fetched_at.astimezone(JST)
    return {"format": FORMAT_VERSION, "date": jst.date().isoformat(),
            "fetched_at": jst.isoformat(timespec="minutes"), "source": source, "items": items}


def save_history(rankings: list[Ranking], fetched_at: datetime, history_dir: Path, source: str) -> Path:
    """その日のファイルに書く。同じ日にもう一度動かしたら上書き(1日1ファイル)。"""
    data = snapshot(rankings, fetched_at, source)
    history_dir.mkdir(parents=True, exist_ok=True)
    path = history_dir / f"{data['date']}.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)
    return path


def load_series(history_dir: Path) -> dict[str, dict[str, list[tuple[str, float]]]]:
    """グラフ用:{slug: {unit: [(日付, 最安単価), ...]}}(日付の古い順)。"""
    series: dict[str, dict[str, list[tuple[str, float]]]] = {}
    for path in sorted(history_dir.glob("????-??-??.json")):
        d = json.loads(path.read_text("utf-8"))
        for slug, it in d.get("items", {}).items():
            for t in it.get("tables", []):
                if t.get("min_unit_price") is None:
                    continue
                series.setdefault(slug, {}).setdefault(t["unit"], []).append((d["date"], t["min_unit_price"]))
    return series


def _median(v: list[float]) -> float:
    s = sorted(v)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
