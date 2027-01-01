"""道具(費用・習い事・宿題)のページに渡す値を作る。"""
import re
from decimal import Decimal

_PRICE = re.compile(r"約([\d,]+(?:\.\d)?)(?:〜([\d,]+(?:\.\d)?))?(万)?円")


def price_range(text: str) -> tuple[int, int] | None:
    """「約1,000〜3,000円」→ (1000, 3000)。金額が書いていないものは None。円があるのに読めないものは止める。"""
    found = _PRICE.findall(text)
    if not found and "円" not in text:
        return None
    if len(found) != 1:
        raise ValueError(f"値段を読み取れません: {text}")
    lo, hi, man = found[0]
    if "." in lo + hi and not man:
        raise ValueError(f"値段を読み取れません: {text}")
    k = Decimal(10000 if man else 1)
    lo, hi = (int(Decimal(v.replace(",", "")) * k) for v in (lo, hi or lo))
    if lo > hi:
        raise ValueError(f"値段の幅が逆です: {text}")
    return lo, hi


def cost_page(c: dict, guide: dict) -> dict:
    """config/cost.yaml と入学準備のデータから、ページに渡す値を作る。"""
    names = [e["name"] for g in guide["groups"] for e in g["entries"]]
    sourced = [n for s in c["sources"] for n in s["items"]]
    for n in [*c["unchecked"], *sourced]:
        if n not in names:
            raise ValueError(f"cost.yaml の品目が入学準備にありません: {n}")
    groups = []
    for no, g in enumerate(guide["groups"], 1):
        rows = []
        for e in g["entries"]:
            r = price_range(e["price"])
            if (r is not None) != (sourced.count(e["name"]) == 1):
                raise ValueError(f"{e['name']}: 値段と出どころの数が合っていません")
            rows.append({**e, "range": r, "checked": e["name"] not in c["unchecked"],
                         "price_text": f"目安 {e['price']}" if e["price"].startswith("約") else e["price"]})
        # 「先に買わない物」は、この道具では「案内を見てから」の意味で並べる
        groups.append({"no": no, "name": "学校の案内を見てから決める物" if g["name"] == "先に買わない物" else g["name"], "entries": rows})
    groups.append({"no": len(groups) + 1, "name": "自分で足す物",
                   "entries": [{**e, "range": None} for e in c["extra"]]})
    on = [e for g in groups for e in g["entries"] if e["checked"]]
    lo, hi = (sum(e["range"][i] for e in on if e["range"]) for i in (0, 1))
    return {"c": c, "groups": groups, "total": f"約{lo:,}" + (f"〜{hi:,}" if hi != lo else "") + "円",
            "unknown": [e["name"] for e in on if not e["range"]],
            "has_links": any(e.get("rakuten_url") for g in groups for e in g["entries"])}


def lessons_page(c: dict) -> dict:
    """月謝の目安:記事ごとの金額から、低い所と高い所を取る。"""
    rows = []
    for x in c["lessons"]:
        fees = list(x["fee"].values())
        if not fees or set(x["fee"]) - set(c["articles"]) or any(lo > hi for lo, hi in fees):
            raise ValueError(f"{x['name']}: 月謝の出どころか幅が正しくありません")
        lo, hi = min(f[0] for f in fees), max(f[1] for f in fees)
        rows.append({"name": x["name"], "lo": lo, "hi": hi, "mid": (lo + hi) // 2, "single": len(fees) == 1})
    stages = c["juku"]["stages"]
    nexts = [s["from"] for s in stages[1:]] + [len(c["grades"])]
    if stages[0]["from"] != 0 or [s["to"] + 1 for s in stages] != nexts or any(len(s["years"]) != s["to"] - s["from"] + 1 for s in stages):
        raise ValueError("塾の段階に、すき間か重なりか、学年の数のちがいがあります")
    years = [y for s in stages for y in s["years"]]
    lo, hi = ((y * 1000 // 12 + 50) // 100 * 100 for y in (min(years), max(years)))
    return {"c": c, "lessons": rows, "juku": {**c["juku"], "lo": lo, "hi": hi}}
