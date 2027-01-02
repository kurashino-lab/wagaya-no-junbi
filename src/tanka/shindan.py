"""準備しんだんのページに渡す値を作る。値段は、今ある道具の数字だけを使う(新しい金額は作らない)。"""
import re

from .cost import cost_page, lessons_page, price_range, sim_page

_GRADE = re.compile(r"(\d)(?:〜(\d))?年生")


def _grades(when: str) -> range | None:
    """「2〜3年生ごろ」→ 2と3。学年が書いていない物は None。"""
    m = _GRADE.search(when)
    return range(int(m[1]), int(m[2] or m[1]) + 1) if m else None


def _tiers_of(guides: dict, cost: dict, bulk: dict) -> dict[str, dict[str, list[int]]]:
    """読みものごとの、品目 → [低め, 中くらい, 高め]。1つしか分からない物は1つだけ。"""
    page = cost_page(cost, guides["nyugaku"])
    out = {"nyugaku": {e["name"]: e["tiers"] for g in page["groups"] for e in g["entries"] if e["tiers"]}}
    for slug in ("nyuen", "shinkyu"):
        out[slug] = {r["name"]: [r["range"][0]] if r["range"][0] == r["range"][1] else [r["range"][0], r["start"], r["range"][1]]
                     for r in sim_page(guides[slug], bulk)["rows"] if r["range"]}
    return out


def shindan_page(c: dict, guides: dict, cost: dict, bulk: dict, lessons: dict, icons: dict) -> dict:
    codes = c["codes"]
    if len(set(codes.values())) != len(codes) or any(not re.fullmatch("[A-Za-z]", v) for v in codes.values()):
        raise ValueError("shindan.yaml の codes は、1文字の英字で、重ならないようにしてください")
    tiers = _tiers_of(guides, cost, bulk)
    used, stages = set(), []
    for s in c["stages"]:
        g, buy, later, other = guides[s["guide"]], [], [], []
        names = [grp["name"] for grp in g["groups"]]
        if set(s["groups"]) - set(names):
            raise ValueError(f"{s['name']}: 読みものにない組の名前があります")
        for grp in g["groups"]:
            for e in grp["entries"]:
                row = {"name": e["name"], "price": e.get("price") or "", "icon": icons.get(e["name"], "")}
                if grp["name"] in c["later_groups"]:
                    later.append(row)
                    continue
                if grp["name"] not in s["groups"]:
                    if "grade" not in s or grp.get("check") is False:
                        continue
                    grades = _grades(e["when"])
                    if grades is None and s["grade"] >= 4:      # 「学年は学校で違う」物は、合計に入れない
                        later.append({**row, "price": f"{e['when']} {row['price']}"})
                    if grades is None or s["grade"] not in grades:
                        continue
                if price_range(row["price"]) is None:
                    other.append(row)
                    continue
                if e["name"] not in codes:
                    raise ValueError(f"shindan.yaml の codes にありません: {e['name']}")
                used.add(e["name"])
                start = grp["name"] not in s["groups"]
                buy.append({**row, "wait": start or grp["name"] in c["wait_groups"], "sew": e["name"] in c["sew"],
                            "told": start or (s["guide"] == "nyuen" and e["name"] in c["told"]), "own": e["name"] == c["own_budget"], "code": codes[e["name"]], "tiers": tiers[s["guide"]][e["name"]], "url": e.get("rakuten_url"),
                            "word": e.get("link_word") or e["name"], "what": row["price"].split("約")[0].replace("平均", "").strip(),
                            "start": e["when"] if start else ""})
        stages.append({**{k: s[k] for k in ("id", "name", "short", "icon")}, "buy": buy, "later": later, "other": other})
    if set(codes) - used:
        raise ValueError(f"shindan.yaml の codes に、使っていない品目があります: {sorted(set(codes) - used)}")
    if {*c["told"], *c["sew"], c["own_budget"]} - used or set(c["wait_groups"]) - {grp["name"] for g in guides.values() for grp in g["groups"]}:
        raise ValueError("shindan.yaml の wait_groups・told・sew・own_budget に、ない名前があります")
    fees = {x["name"]: x for x in lessons_page(lessons)["lessons"]}
    if set(fees) != set(c["lesson_codes"]) or len(set(c["lesson_codes"].values())) != len(fees):
        raise ValueError("shindan.yaml の lesson_codes が、習い事の名前と合っていません")
    data = {"lessons": [{"name": n, "code": k, "icon": icons.get(n, ""), "lo": fees[n]["lo"], "hi": fees[n]["hi"]} for n, k in c["lesson_codes"].items()],
            "stages": stages, "budgets": c["budgets"], "types": c["types"], "next": c["next"]}
    return {"c": c, "data": data}
