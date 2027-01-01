"""道具(費用・習い事・宿題)のページに渡す値を作る。"""
import re
from decimal import Decimal
from statistics import median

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


def _tiers(c: dict, name: str, price: tuple[int, int] | None) -> list[int]:
    """低め・中くらい・高めの金額。入学準備のページの目安と、ずれていたら止める。"""
    t = c["tiers"].get(name, [])
    if (price is None) != (not t):
        raise ValueError(f"{name}: 目安と、低め・高めの金額のどちらかがありません")
    if not t:
        return t
    lo, hi = price
    ok = (t[len(t) // 2] == lo) if lo == hi else (len(t) == 3 and (t[0], t[-1]) == (lo, hi))
    if len(t) not in (1, 3) or t != sorted(set(t)) or not ok:
        raise ValueError(f"{name}: 低め・高めの金額が、入学準備の目安と合っていません")
    return t


def cost_page(c: dict, guide: dict) -> dict:
    """config/cost.yaml と入学準備のデータから、ページに渡す値を作る。"""
    names = [e["name"] for g in guide["groups"] for e in g["entries"]]
    sourced = [n for s in c["sources"] for n in s["items"]]
    for n in [*c["unchecked"], *sourced, *c["tiers"]]:
        if n not in names:
            raise ValueError(f"cost.yaml の品目が入学準備にありません: {n}")
    groups = []
    for no, g in enumerate(guide["groups"], 1):
        rows = []
        for e in g["entries"]:
            tiers = _tiers(c, e["name"], price_range(e["price"]))
            if bool(tiers) != (e["name"] in sourced):
                raise ValueError(f"{e['name']}: 値段と出どころが合っていません")
            rows.append({**e, "tiers": tiers, "checked": e["name"] not in c["unchecked"], "price_text": e["price"]})
        # 「先に買わない物」は、この道具では「案内を見てから」の意味で並べる
        groups.append({"no": no, "name": "学校の案内を見てから決める物" if g["name"] == "先に買わない物" else g["name"], "entries": rows})
    groups.append({"no": len(groups) + 1, "name": "自分で足す物",
                   "entries": [{**e, "tiers": []} for e in c["extra"]]})
    on = [e for g in groups for e in g["entries"] if e["checked"]]
    totals = [f"約{sum(e['tiers'][i if len(e['tiers']) == 3 else 0] for e in on if e['tiers']):,}円" for i in range(3)]
    return {"c": c, "groups": groups, "totals": totals,
            "unknown": [e["name"] for e in on if not e["tiers"]],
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
    names = [x["name"] for x in c["lessons"]] + [c["juku"]["name"]]
    goods = [x["lesson"] for x in c["goods"]]
    if set(goods) - set(names) or len(set(goods)) != len(goods):
        raise ValueError("使う物に、習い事の名前のちがいか、重なりがあります")
    stages = c["juku"]["stages"]
    nexts = [s["from"] for s in stages[1:]] + [len(c["grades"])]
    if stages[0]["from"] != 0 or [s["to"] + 1 for s in stages] != nexts or any(len(s["years"]) != s["to"] - s["from"] + 1 for s in stages):
        raise ValueError("塾の段階に、すき間か重なりか、学年の数のちがいがあります")
    years = [y for s in stages for y in s["years"]]
    lo, hi = ((y * 1000 // 12 + 50) // 100 * 100 for y in (min(years), max(years)))
    return {"c": c, "lessons": rows, "juku": {**c["juku"], "lo": lo, "hi": hi}}


def _round(v: float, k: int = 10) -> int:
    return int((v + k / 2) // k * k)


def bulk_items(c: dict) -> dict[str, dict]:
    """まとめ買いの値段くらべ。差が確かめられない物が入っていたら止める(「お得」の根拠がなくなるため)。"""
    out = {}
    for x in c["items"]:
        one, per = median(x["one"]), [v / x["count"] for v in x["set"]]
        if len(x["one"]) < 5 or len(x["set"]) < 5:
            raise ValueError(f"{x['name']}: 値段の件数が5件より少ないので、まとめ買いの印は付けられません")
        if not median(per) < min(x["one"]):
            raise ValueError(f"{x['name']}: セットのほうが低いと確かめられないので、まとめ買いの印は付けられません")
        out[x["name"]] = {**x, "one_mid": _round(one), "per_mid": _round(median(per)), "set_mid": _round(median(x["set"])), "n_one": len(x["one"]), "n_set": len(x["set"]),
                          "one_range": (_round(min(x["one"])), _round(max(x["one"]))), "per_range": (_round(min(per)), _round(max(per))),
                          "set_range": (_round(min(x["set"]), 100), _round(max(x["set"]), 100))}
    return out


def sim_page(g: dict, bulk: dict) -> dict:
    """「買う物の合計」の行。目安の幅は、上の一覧の値段から取る。目安がない物は、金額を入れる欄だけにする。"""
    items, s = bulk_items(bulk), g["sim"]
    rows = []

    def add(name: str, price: str | None) -> None:
        b = items.get(name)
        as_set = b and price is None
        r = b["set_range"] if as_set else price_range(price)
        text = f"{b['count']}{b['unit']}セット 約{r[0]:,}〜{r[1]:,}円" if as_set else price
        rows.append({"name": name, "text": text, "range": r, "bulk": b, "start": _round(b["set_mid"] if b else (r[0] + r[1]) / 2, 50 if r[1] > 600 else 10) if r else None})
    for grp in g["groups"]:
        if grp.get("check") is not False:
            for e in grp["entries"]:
                add(e["name"], e["price"])
    for n in s["extra"]:
        add(n, None)
    names = [r["name"] for r in rows]
    if len(set(names)) != len(names):
        raise ValueError("買う物の合計に、同じ名前が2回あります")
    return {"rows": rows, "checked": bulk["checked"], "bulk": [r["bulk"] for r in rows if r["bulk"]]}
