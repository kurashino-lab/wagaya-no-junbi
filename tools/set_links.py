"""楽天リンクの表(1行に「品目<TAB>短縮URL」)を、読みものの設定(config/guides/<名前>.yaml)に入れる。

使い方:python tools/set_links.py nyugaku links.txt [--root <フォルダ>] [--write]
--write を付けるまでは確かめるだけ。1つでもおかしければ、何も書きかえない。外にはつながない(リンク先は人が開いて見る)。
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
URL = r"https://a\.r10\.to/[A-Za-z0-9]+"   # 楽天アフィリエイトの画面で作った短縮URL


def read_table(text: str) -> tuple[dict[str, str], list[str]]:
    links, bad = {}, []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        name, _, url = (x.strip() for x in line.partition("\t"))
        if not re.fullmatch(URL, url):
            bad.append(f"{n}行目: 「品目<TAB>https://a.r10.to/…」の形ではありません")
        elif name in links:
            bad.append(f"{n}行目: {name} が2回あります")
        elif url in links.values():
            bad.append(f"{n}行目: {name} のURLが、ほかの品目と同じです")
        else:
            links[name] = url
    return links, bad


def apply(src: str, links: dict[str, str]) -> tuple[str, list[str]]:
    """設定の文を返す。書きかえるのは rakuten_url の値だけ(コメントや並びはそのまま)。"""
    entries = [e for g in yaml.safe_load(src)["groups"] for e in g["entries"]]
    want = {e["name"] for e in entries if e.get("link", "none") != "none"}
    bad = [f"{n}: 設定に無い品目か、リンクを出さない品目です" for n in links if n not in want]
    bad += [f"{n}: 表にURLがありません" for n in sorted(want - set(links))]
    if bad:
        return src, bad
    for name, url in links.items():
        pat = rf"(?m)^(\s*- \{{name: {re.escape(name)}, .*\brakuten_url: )[^,}}\s]+"
        src, n = re.subn(pat, lambda m: m[1] + url, src)
        if n != 1:
            bad.append(f"{name}: 書きかえる行が1つに決まりません({n}行)")
    got = {e["name"]: e.get("rakuten_url") for g in yaml.safe_load(src)["groups"] for e in g["entries"]}
    bad += [f"{n}: 入れたURLが合いません" for n, u in links.items() if got.get(n) != u]
    return src, bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("guide")
    ap.add_argument("table", type=Path)
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    f = a.root / "config/guides" / f"{a.guide}.yaml"
    links, bad = read_table(a.table.read_text("utf-8-sig"))
    new = ""
    if not bad:
        new, bad = apply(f.read_text("utf-8"), links)
    if bad:
        print("\n".join(bad) + "\n書きかえていません")
        return 1
    if a.write:
        f.write_text(new, encoding="utf-8", newline="\n")
    print(f"{len(links)}本 " + ("入れました" if a.write else "問題なし(まだ入れていません。--write で入れる)"))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
