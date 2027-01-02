"""確認用(dist_preview)を、1つのHTMLにまとめる。使い方:python tools/onefile.py <dist_preview> <出力.html> [最初に開くページ]

全ページを1ファイルに入れ、リンクは中で切り替える。公開には使わない。
"""
import base64
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTE = "確認用。点線の枠は、あとで楽天のリンクになります。楽天のボタンは、ここでは押しても開きません。戻るときは「わが家のじゅんび」を押します。"
DESC = "わが家のじゅんびの確認用プレビュー。入園・入学・進級の準備と、しんだん・4つの道具の入口があるトップと、リメイクを含む各ページを見られる。点線の枠は、あとで商品リンクを入れる場所。"


def key(path: str) -> str:
    return "top" if path in ("", "index.html") else Path(path).name if not path.endswith("index.html") else Path(path).parent.name


def page(html: str) -> str:
    body = html[html.index(">", html.index("<body")) + 1:html.index("</body>")]
    body = re.sub(r"<script(?! type=\"application/json\").*?</script>", "", body, flags=re.S)      # しんだんのデータは残す
    body = re.sub(r'(<div class="sample-bar" role="note">).*?(</div>)', lambda m: m[1] + NOTE + m[2], body, flags=re.S)

    # 絵は、ファイルの中に入れる
    body = re.sub(r'src="[./]*static/(chara/[^"]+)"', lambda m: 'src="data:image/svg+xml;base64,' + base64.b64encode((ROOT / "static" / m[1]).read_bytes()).decode() + '"', body)

    def link(m):
        p = re.sub(r"^(\.\.?/)+|^/", "", m[2]).rstrip("/")
        return f'href="#" data-go="{key(p)}"'
    # サイトの中へのリンクは、書き方(./ ../ / guides/…)によらず全部、中の移動に変える
    return re.sub(r'(?<=<a )([^>]*?)href="(?!https?:|#|mailto:)([^"]*)"', lambda m: m[1] + link(m), body)


def main(src: str, out: str, start: str = "top") -> None:
    d = Path(src)
    pages = {key(p.relative_to(d).as_posix()): page(p.read_text("utf-8")) for p in sorted(d.rglob("index.html"))}
    for k, h in pages.items():
        for go in re.findall(r'data-go="([^"]+)"', h):
            if go not in pages:
                raise SystemExit(f"{k}: 行き先がありません: {go}")
        for a in re.findall(r"<a [^>]*>", h):
            if "data-go=" not in a and not re.search(r'href="(https?:|#)', a):
                raise SystemExit(f"{k}: 押しても動かないリンクがあります: {a}")
    data = json.dumps(pages, ensure_ascii=False).replace("</", "<\\/")
    css, js = ((ROOT / "static" / n).read_text("utf-8") for n in ("style.css", "guide.js"))
    css += (ROOT / "static/look.css").read_text("utf-8")
    css += (ROOT / "static/tool.css").read_text("utf-8")
    css += (ROOT / "static/sim.css").read_text("utf-8") + (ROOT / "static/shindan.css").read_text("utf-8")
    js += "".join("\n" + (ROOT / "static" / f"{n}.js").read_text("utf-8") for n in ("cost", "lessons", "homework", "masu", "sim"))
    # しんだん:絵は中に入れた物を使い、URL の書きかえは、できない場所では何もしない
    sd = (ROOT / "static/shindan.js").read_text("utf-8").replace("history.replaceState(", "keepUrl(")
    sd = re.sub(r'base \+ "static/chara/" \+ (\w+|\([^()]+\)) \+ "\.svg"', r"CHARA[\1]", sd)
    if "static/chara" in sd:
        raise SystemExit("しんだんの絵を、中に入れられません")
    js += "\n" + sd
    chara = json.dumps({p.stem: "data:image/svg+xml;base64," + base64.b64encode(p.read_bytes()).decode() for p in (ROOT / "static/chara").glob("*.svg")})
    common = (ROOT / "static/tool.js").read_text("utf-8")
    Path(out).write_text(f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<title>わが家のじゅんび(確認用)</title>
<meta name="claude:search" content="{DESC}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
{css}</style>
</head>
<body>
<div id="app"></div>
<script>
{common}
var PAGES = {data}, CHARA = {chara};
function keepUrl(a, b, c) {{ try {{ history.replaceState(a, b, c); }} catch (e) {{ /* 見本の中では、URL は変わらなくてよい */ }} }}
function runGuide() {{
{js}
}}
function show(k) {{ document.getElementById("app").innerHTML = PAGES[k]; window.scrollTo(0, 0); runGuide(); }}
document.addEventListener("click", function (e) {{
  var a = e.target.closest("a"); if (!a) return;
  var h = a.getAttribute("href") || "";
  if (/^https:\\/\\/a\\.r10\\.to\\//.test(h)) {{ e.preventDefault(); return; }}
  if (!a.dataset.go && /^\\.\\.\\//.test(h)) a.dataset.go = h.replace(/\\/$/, "").split("/").pop();
  if (a.dataset.go) {{ e.preventDefault(); show(a.dataset.go); }}
  else if (h.charAt(0) === "#") {{ e.preventDefault(); var t = document.getElementById(h.slice(1)); if (t) t.scrollIntoView(); }}
}});
show("{start}");
</script>
</body>
</html>
""", encoding="utf-8", newline="\n")
    print(", ".join(pages))


if __name__ == "__main__":
    main(*sys.argv[1:4])
