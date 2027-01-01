"""公開の直前に、出すもの(dist)と上げるコードを機械で点検する。何も書きかえず、外にもつながない。

使い方:python tools/precheck.py [dist] [--ref <上げるコミット>]
1件でも見つかれば終了コード 1。--ref を付けると、origin/main からそのコミットまでの履歴も見る。
--ref のときは、名前など外に出さない言葉のファイル(1行に1つ。リポジトリの外に置く)も要る。見つけても、その言葉は画面に出さない。
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ME = "tools/precheck.py"
SELF = {ME, "tests/test_render.py"}   # 探す言葉そのものが書いてあるファイル

# まだ公開しないページの言葉、確認用の印
NOT_YET = r"確認用|noindex|リンクの場所|リメイク|見本"
# 「まとめ買いお得」だけは、値段の差を確かめた物の印として使う(config/bulk.yaml)
NG_WORDS = r"最安|(?<!まとめ買い)お得|おすすめ|必ず|絶対|クリックして|今すぐ|\{\{|\{%"
SECRET = (r"[A-Za-z]:[\\/]+Users|OneDrive|-----BEGIN|gh[pousr]_[A-Za-z0-9]{20}"
          r"|RAKUTEN_(?:APP_ID|ACCESS_KEY|AFFILIATE_ID)\s*[=:]\s*['\"]?[A-Za-z0-9][A-Za-z0-9.\-]{7,}"
          r"|[0-9a-f]{8}\.[0-9a-f]{8}\.[0-9a-f]{8}\.[0-9a-f]{8}")
MAIL = r"\b\w[\w.+-]*@[\w-]+(?:\.[\w-]+)+"
MAIL_OK = r"@users\.noreply\.github\.com$|^noreply@anthropic\.com$|@example\.(?:com|jp)$"
INSIDE = r"\bCEO\b|\bCOO\b|CEO「|CEO決定|社長|事業部|副業"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8", "replace")


WORDS_FILE = ROOT.parent / "private_words.txt"
PRIVATE = [Path.home().name]   # PCのユーザー名と、WORDS_FILE の言葉


def squeeze(s: str) -> str:
    return re.sub(r"\s", "", s).casefold()   # 空白・大文字小文字のちがいをならす


def load_words() -> list[str]:
    try:
        words = [w.strip() for w in WORDS_FILE.read_text("utf-8-sig").splitlines() if w.strip()]
    except (OSError, UnicodeDecodeError):
        words = []
    PRIVATE.extend(words)
    return [] if words else [f"名前の確認ができていません({WORDS_FILE.name} がない、空、または読めない)"]


def leaks(text: str) -> list[str]:
    flat = squeeze(text)
    private = [f"外に出さない言葉({i}番目)" for i, w in enumerate(PRIVATE) if squeeze(w) in flat]
    mails = [m for m in re.findall(MAIL, text) if not re.search(MAIL_OK, m)]
    return sorted(set(re.findall(SECRET, text)) | set(mails)) + private


def check_dist(d: Path) -> list[str]:
    out = []
    pages = sorted(d.rglob("*.html"))
    if not pages:
        return [f"{d}: ページがありません"]
    for p in pages:
        name, html = p.relative_to(d).as_posix(), p.read_text("utf-8")
        for label, pat in (("公開前の言葉", NOT_YET), ("使わない言葉", NG_WORDS)):
            out += [f"{name}: {label}「{w}」" for w in sorted(set(re.findall(pat, html)))]
        if 'class="pr-badge"' not in html:
            out.append(f"{name}: PR表記がありません")
        for u in re.findall(r'(?:href|src)="([^"]+)"', html):
            if u.startswith(("http:", "https:")):
                if "rakuten" in u and "github.com" not in u:
                    out.append(f"{name}: 短縮URLでない楽天のリンク {u}")
                continue
            path = u.split("#")[0].split("?")[0]
            if not path:
                continue
            t = d / path.lstrip("/") if path.startswith("/") else p.parent / path
            t = t / "index.html" if path.endswith("/") else t
            if not t.resolve().is_file():
                out.append(f"{name}: リンク切れ {u}")
    for p in d.rglob("*"):
        if p.is_file():
            out += [f"{p.relative_to(d).as_posix()}: もれ {x}" for x in leaks(p.read_text("utf-8", "replace"))]
    return out


def check_code() -> list[str]:
    out = []
    for f in git("ls-files", "-z").split("\0"):
        if not f or f == ME or not (ROOT / f).is_file():
            continue
        text = (ROOT / f).read_text("utf-8", "replace")
        out += [f"{f}: もれ {x}" for x in leaks(text)]
        out += [] if f in SELF else [f"{f}: 社内の言葉「{w}」" for w in sorted(set(re.findall(INSIDE, text)))]
        if Path(f).name == ".env":
            out.append(".env が git に入っています")
    return out


def check_history(ref: str) -> list[str]:
    out = []
    # 1回の git log で全部読む。消した行と前後の行は見ない(足したときのコミットで見ている)
    log = git("log", "-p", "--full-diff", "--format=%x00%h%n%an <%ae>%n%cn <%ce>%n%B", f"origin/main..{ref}")
    for block in log.split("\0")[1:]:
        h, _, body = block.partition("\n")
        head, *files = re.split(r"(?m)^diff --git ", body)
        files = [x for x in files if not x.startswith(f"a/{ME} ")]
        text = head + "\n".join(x for f in files for x in f.splitlines() if x.startswith("+") and "assertNotRegex" not in x)
        out += [f"履歴 {h}: もれ {x}" for x in leaks(text)]
        if n := len(re.findall(INSIDE, text)):
            out.append(f"履歴 {h}: 社内の言葉 {n}か所")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dist", nargs="?", default=str(ROOT / "dist"))
    ap.add_argument("--ref", help="上げる予定のコミット(例:main)")
    a = ap.parse_args()
    found = load_words() if a.ref else []
    found += check_dist(Path(a.dist).resolve()) + check_code() + (check_history(a.ref) if a.ref else [])
    print("\n".join(found) if found else "問題なし")
    return 1 if found else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
