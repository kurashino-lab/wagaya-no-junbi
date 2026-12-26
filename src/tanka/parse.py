"""商品名から内容量・個数を読み取り、比べる単位の総量を出す。

方針(計画の「単価の計算ルール」1・2):
  - 正規表現で読み取れたものだけを使う。読めない・あいまい・不自然なものは推測せず、
    ok=False と理由(reason)を返す。呼び出し側が logs/unparsed.csv に記録する。
  - 読み取りの根拠(detail)を返し、ページの「計算根拠」にそのまま出せるようにする。

例:
  「2L×9本」            → 18 L
  「18ロール×4パック」    → 72 ロール
  「150組 5箱入 ×12パック」→ 9000 組
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from math import prod

# ---------------------------------------------------------------- 単位の定義
# 読み取る単位の表記 → (基本単位, 基本単位への倍率)
_UNIT_ALIASES: dict[str, tuple[str, float]] = {
    "l": ("L", 1.0), "リットル": ("L", 1.0), "ℓ": ("L", 1.0),
    "ml": ("ml", 1.0), "ミリリットル": ("ml", 1.0), "cc": ("ml", 1.0),
    "kg": ("kg", 1.0), "キロ": ("kg", 1.0), "キログラム": ("kg", 1.0),
    "g": ("g", 1.0), "グラム": ("g", 1.0),
    "m": ("m", 1.0), "メートル": ("m", 1.0),
    "ロール": ("roll", 1.0), "巻": ("roll", 1.0),
    "組": ("組", 1.0),
    "枚": ("枚", 1.0),
}

# 基本単位どうしの換算(from, to) → 倍率
_CONVERT: dict[tuple[str, str], float] = {
    ("L", "ml"): 1000.0, ("ml", "L"): 0.001,
    ("kg", "g"): 1000.0, ("g", "kg"): 0.001,
    ("枚", "組"): 0.5, ("組", "枚"): 2.0,  # ティッシュは2枚で1組(換算したことを detail に出す)
}

# items.yaml の unit / alt_unit の書き方 → 基本単位
_CFG_UNIT = {"kg": "kg", "g": "g", "L": "L", "ml": "ml", "m": "m",
             "roll": "roll", "set": "組", "組": "組", "枚": "枚"}

# 単位ごとの「同じ物差し」のグループ(液体と粉末を混ぜないため、g と ml は別)
_FAMILY = {"L": "vol", "ml": "vol", "kg": "wt", "g": "wt", "m": "len",
           "roll": "roll", "組": "tissue", "枚": "tissue"}

_NUM = r"(\d+(?:\.\d+)?)"
# 長い表記から先に試す(「ml」より先に「m」が当たらないように)
_UNIT_RE = "|".join(sorted((re.escape(k) for k in _UNIT_ALIASES), key=len, reverse=True))
# 数量+単位。「m」は「mm」「ml」の一部では当たらないようにする
_BASE = re.compile(_NUM + r"\s*(" + _UNIT_RE + r")(?![a-zぁ-んァ-ヶ])", re.IGNORECASE)

_COUNTER = r"(?:本|個|コ|点|袋|パック|箱|ケース|セット|缶|p)"
_SUFFIX = r"(?:\s*(?:入り?|セット|パック))?"      # 「5箱入」「2個パック」「6個セット」
# ×の後の個数(「×9本」「×2」)
_MUL_X = re.compile(r"\s*×\s*(\d+)\s*(" + _COUNTER + r"|入り?)?" + _SUFFIX, re.IGNORECASE)
# ×なしの個数(「 9本」「5箱入」)。数え方の語が必須
_MUL_WORD = re.compile(r"\s*(\d+)\s*(" + _COUNTER + r")" + _SUFFIX, re.IGNORECASE)
# 「2個以上で送料無料」「1本あたり」は個数ではない
_NOT_COUNT = re.compile(r"\s*(?:以上|まで|から|口|あたり|当たり)")
# 「計12本」「合計12本」
_TOTAL_COUNT = re.compile(r"(?:合計|計)\s*(\d+)\s*(" + _COUNTER + r")", re.IGNORECASE)
# 量の表記から離れた個数(「2ケース」「【6個セット】」「8本+1本」)と、数え方の語のない「×6」
_STRAY_COUNT = re.compile(r"(\+\s*)?(?<![\d.])(\d+)\s*(" + _COUNTER + r")", re.IGNORECASE)
_STRAY_X = re.compile(r"×\s*(\d+)(?![\d.]|\s*(?:mm|cm|×|" + _COUNTER + r"))", re.IGNORECASE)
_PLY = re.compile(r"(シングル|ダブル)")
# 洗剤の「濃縮」「超濃縮」(items.yaml の show_concentrate が true の品目だけ表に出す)
_CONCENTRATE = re.compile(r"(超濃縮|濃縮)")


@dataclass
class Quantity:
    """商品名1つから読み取った総量。"""

    ok: bool
    total: float | None = None      # 比べる単位での総量
    unit: str | None = None         # 基本単位(kg / L / ml / g / m / roll / 組)
    detail: str = ""                # 読み取りの根拠(画面に出す)
    reason: str = ""                # ok=False のときの理由(unparsed.csv に書く)
    extra: dict = field(default_factory=dict)  # ロール数・シングル/ダブルなど


def normalize(name: str) -> str:
    """全角→半角、×の表記ゆれ、括弧、桁区切りをそろえる。"""
    s = unicodedata.normalize("NFKC", name)
    s = s.replace("ℓ", "l")
    s = re.sub(r"(?<=[\dLlgmc本個袋組枚])\s*[xX*✕✖]\s*(?=\d)", "×", s)
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)
    s = re.sub(r"[()\[\]【】「」{}<>〔〕]", " ", s)
    # 「2Lペットボトル×6本」の「ペットボトル」は量と個数の間の説明なので外す
    s = re.sub(r"(?<=[Ll])\s*(?:ペットボトル|PET)\s*", " ", s)
    # 「2個/4個」は選択肢のことがあるので、区切りを残して掛け算がつながらないようにする
    s = re.sub(r"\s*[/|]\s*", " / ", s)
    return s


@dataclass
class _Match:
    unit: str
    per: float        # 1つあたりの量(基本単位)
    count: int        # 掛けた個数
    text: str         # 根拠の元の表記
    start: int        # チェーンの始まりの位置
    end: int          # チェーンの終わりの位置
    head: str = ""    # 最初の「量+単位」だけの表記(言いかえをまとめるときに使う)
    problem: str = ""  # 掛けてよいか決められないときの理由


@dataclass
class _Step:
    n: int            # 掛ける個数
    counter: str      # 数え方の語(ないときは "")
    times: bool       # 「×」でつながっているか
    text: str


def _resolve(steps: list[_Step]) -> tuple[list[_Step], str]:
    """同じ個数の言いかえを二重に掛けないようにする。

    「12本(6本×2ケース)」→ 12本だけを使う。「6個【6個セット】」のように、言いかえか
    掛け算か決められないものは、理由を返して外す。
    """
    for i in range(1, len(steps)):
        left, right = steps[:i], steps[i:]
        if (not right[0].times and len(steps) >= 3
                and prod(t.n for t in left) == prod(t.n for t in right)):
            return left, ""
    for i, t in enumerate(steps):
        if not t.times and t.counter in {u.counter for u in steps[:i]}:
            return steps, f"同じ数え方の個数が並び決められない({' '.join(u.text for u in steps)})"
    return steps, ""


def _chains(s: str) -> list[_Match]:
    """「量+単位」と、その直後に続く個数を掛けたものを全部拾う。"""
    out: list[_Match] = []
    for m in _BASE.finditer(s):
        value = float(m.group(1))
        unit, factor = _UNIT_ALIASES[m.group(2).lower()]
        pos, head = m.end(), m.group(0).strip()
        steps: list[_Step] = []
        while True:
            mx = _MUL_X.match(s, pos)
            mm = mx or _MUL_WORD.match(s, pos)
            if not mm or int(mm.group(1)) == 0 or (not mx and _NOT_COUNT.match(s, mm.end())):
                break
            if int(mm.group(1)) > 1:      # 「×1ケース」は掛けても変わらないので根拠にも出さない
                steps.append(_Step(int(mm.group(1)), (mm.group(2) or "").lower(),
                                   mx is not None, mm.group(0).strip()))
            pos = mm.end()
        steps, problem = _resolve(steps)
        text = " ".join([head] + [t.text for t in steps])
        out.append(_Match(unit, value * factor, prod(t.n for t in steps), text,
                          m.start(), pos, head, problem))
    return out


def _convert(value: float, src: str, dst: str) -> float | None:
    if src == dst:
        return value
    rate = _CONVERT.get((src, dst))
    return None if rate is None else value * rate


def _fmt(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def parse_quantity(name: str, item: dict) -> Quantity:
    """商品名から総量を読み取る。show_concentrate の品目は「濃縮」の表記も extra に入れる。"""
    q = _parse_quantity(name, item)
    if q.ok and item.get("show_concentrate"):
        c = _CONCENTRATE.search(normalize(name))
        if c:
            q.extra = {**q.extra, "concentrate": c.group(1)}
    return q


def _parse_quantity(name: str, item: dict) -> Quantity:
    """商品名から、品目の比べる単位(unit / alt_unit)での総量を読み取る。

    item は items.yaml の1品目(unit, alt_unit, accept_units, sanity, alt_sanity を使う)。
    """
    s = normalize(name)
    main = _CFG_UNIT[item["unit"]]
    alt = _CFG_UNIT.get(item.get("alt_unit") or "")
    accept = {_UNIT_ALIASES.get(u.lower(), (_CFG_UNIT.get(u, u), 1))[0]
              for u in item.get("accept_units", [])}

    matches = _merge_equivalent([m for m in _chains(s) if m.unit in accept])
    problem = next((m.problem for m in matches if m.problem), "")
    if problem:
        return Quantity(False, reason=problem)
    if main == "m":
        return _parse_toilet(s, matches, item)

    families = {_FAMILY[m.unit] for m in matches}
    if len(families) > 1:
        return Quantity(False, reason="単位の違う量が混在(" + " / ".join(m.text for m in matches) + ")")

    # 主の単位に換算できるもの → なければ別表の単位
    for target in [main] + ([alt] if alt else []):
        cands = [m for m in matches if _FAMILY[m.unit] == _FAMILY[target]
                 and _convert(1, m.unit, target) is not None]
        if cands:
            break
    else:
        return Quantity(False, reason="量の表記が見つからない")

    totals = {}
    for m in cands:
        per = _convert(m.per, m.unit, target)
        totals[round(per * m.count, 6)] = m
    # 「計12本」があれば、1本あたり × 計の本数 を正とする
    tc = _TOTAL_COUNT.search(s)
    if tc and len({round(_convert(m.per, m.unit, target), 6) for m in cands}) == 1:
        m0 = max(cands, key=lambda m: m.count)
        per = _convert(m0.per, m0.unit, target)
        n = int(tc.group(1))
        # 「5箱入 計12パック」のように、1つあたりの量と「計」の数え方が違うものは決められない
        if m0.count > 1 and (n % m0.count or tc.group(2).lower() not in m0.text.lower()):
            return Quantity(False, reason=f"「計」の個数と合わない({m0.text} {tc.group(0)})")
        total = per * n
        detail = f"{m0.text.split()[0]} × 計{n} = {_fmt(total)}{_label(target)}"
        return _check(Quantity(True, total, target, detail), item, target, main)

    if len(totals) > 1:
        shown = " / ".join(m.text for m in totals.values())
        return Quantity(False, reason=f"量の表記が複数あり決められない({shown})")

    total, m = next(iter(totals.items()))
    # チェーンの外に「2ケース」などが残っていたら、掛けるべきか分からないので外す
    stray = _stray(s, cands)
    if stray:
        return Quantity(False, reason=f"個数の位置が不明({' '.join(stray)})")

    detail = _detail(m, target, total)
    return _check(Quantity(True, total, target, detail), item, target, main)


def _merge_equivalent(ms: list[_Match]) -> list[_Match]:
    """「160組(320枚)×60箱」のように、同じ量の言いかえが並んでいたら1つにまとめる。"""
    out: list[_Match] = []
    for m in ms:
        if out:
            p = out[-1]
            same = _convert(p.per, p.unit, m.unit)
            if same is not None and abs(same - m.per) < 1e-9 and p.count == 1:
                # 括弧には言いかえの量だけを入れ、個数(×5箱など)は括弧の外に出す
                rest = m.text[len(m.head):].strip() if m.head else ""
                text = f"{p.text}({m.head or m.text})" + (f" {rest}" if rest else "")
                out[-1] = _Match(p.unit, p.per, m.count, text, p.start, m.end, p.head, m.problem)
                continue
        out.append(m)
    return out


def _stray(s: str, ms: list[_Match]) -> list[str]:
    """読み取ったチェーンの外にある「2ケース」「【6個】」「×6」などを返す。

    「【9本】天然水 2L×9本」のように、掛けた個数と同じ数の本・個などは言いかえとして見逃す。
    ケース・箱・セットは、同じ数でも掛けるべきか分からないので見逃さない。
    """
    chars = list(s)
    for m in ms:
        for i in range(m.start, m.end):
            chars[i] = " "
    rest = "".join(chars)
    counts = {m.count for m in ms if m.count > 1}
    found = []
    for x in _STRAY_COUNT.finditer(rest):
        plus, n, counter = x.group(1), int(x.group(2)), x.group(3)
        if _NOT_COUNT.match(rest, x.end()) or (n < 2 and not plus):
            continue
        if n in counts and not plus and counter not in ("ケース", "箱", "セット"):
            continue
        found.append(x.group(0).strip())
    return found + [x.group(0) for x in _STRAY_X.finditer(rest) if int(x.group(1)) >= 2]


def _label(u: str) -> str:
    return {"roll": "ロール"}.get(u, u)


# 表示用:「160組 60箱」のように×なしで並ぶ個数に「×」を補う(数値の計算には使わない)
_BARE_COUNT = re.compile(r"(?<=[^\s×])\s+(?=\d+\s*(?:本|個|袋|パック|箱|ケース|セット|缶|コ|点|p)(?:入り?|セット|パック)?(?:\s|$|×))")


def _detail(m: _Match, target: str, total: float) -> str:
    note = ""
    if m.unit == "枚" and target == "組" and "組" not in m.text:
        note = "(2枚=1組で換算)"
    text = _BARE_COUNT.sub(" ×", m.text) if m.count > 1 else m.text
    return f"{text} = {_fmt(total)}{_label(target)}{note}"


def _check(q: Quantity, item: dict, target: str, main: str) -> Quantity:
    """不自然な量(sanity の範囲外)は外す。"""
    rng = item.get("sanity") if target == main else item.get("alt_sanity")
    if rng and not (rng["min"] <= q.total <= rng["max"]):
        return Quantity(False, reason=f"量が範囲外({_fmt(q.total)}{_label(target)}、"
                                      f"{rng['min']}〜{rng['max']})")
    return q


def _parse_toilet(s: str, matches: list[_Match], item: dict) -> Quantity:
    """トイレットペーパー:ロール数 × 1ロールの長さ。長さが読めなければロール数の別表へ。"""
    # 「1ロール60m」の「1ロール」は長さの説明なので、ほかにロール数があれば除く
    roll_ms = [m for m in matches if m.unit == "roll"]
    if len(roll_ms) > 1:
        roll_ms = [m for m in roll_ms if m.per * m.count != 1] or roll_ms
    rolls = {m.per * m.count for m in roll_ms}
    lengths = {m.per for m in matches if m.unit == "m"}
    ply = _PLY.findall(s)
    extra = {"ply": ply[0] if len(set(ply)) == 1 else None}

    if not rolls:
        return Quantity(False, reason="ロール数が見つからない")
    if len(rolls) > 1:
        return Quantity(False, reason=f"ロール数の表記が複数({', '.join(_fmt(r) for r in sorted(rolls))})")
    n = rolls.pop()
    extra["rolls"] = n
    roll_text = _BARE_COUNT.sub(" ×", roll_ms[0].text)
    stray = _stray(s, matches)
    if stray:
        return Quantity(False, reason=f"個数の位置が不明({' '.join(stray)})")

    # 「12ロール 30m×8パック」のように、長さの側に個数が付いていて総ロール数と合わない
    odd = [m.text for m in matches if m.unit == "m" and m.count not in (1, n)]
    if odd:
        return Quantity(False, reason=f"個数の位置が不明({' '.join(odd)})")

    if len(lengths) == 1:
        L = lengths.pop()
        total = n * L
        extra["length_per_roll"] = L
        q = Quantity(True, total, "m", f"{roll_text} × {_fmt(L)}m = {_fmt(total)}m", extra=extra)
        return _check(q, item, "m", "m")
    reason_len = "長さが複数" if lengths else "長さの表記なし"
    q = Quantity(True, n, "roll", f"{roll_text} = {_fmt(n)}ロール({reason_len}のためロール数で比較)",
                 extra=extra)
    return _check(q, item, "roll", "m")
