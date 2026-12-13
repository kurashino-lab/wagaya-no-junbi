# rakuten-tanka(楽天 日用品の単価比較 × セール連動サイト)

楽天市場の日用品を「1単位あたりの実質価格」でランキングする静的サイトのコード。
計画・運営メモは別の場所(非公開)で管理し、このリポジトリにはコードと設定だけを置く。

## フォルダ
| 場所 | 中身 |
|-|-|
| `config/items.yaml` | 対象品目(検索語・ジャンルID・単位・除外語) |
| `config/events.yaml` | セール日程(人が手で更新) |
| `src/tanka/` | 取得・単価計算・ランキング・HTML生成のコード |
| `templates/` | Jinja2 テンプレート |
| `static/` | CSS など |
| `data/history/` | 日ごとの価格JSON(リポジトリに残す) |
| `logs/` | unparsed.csv など(git には入れない) |
| `dist/` | 生成したサイト(GitHub Pages に出す。git には入れない) |
| `.github/workflows/` | 毎日の自動更新(作業の進め方 6 で作る) |

## 守ること
- データは楽天ウェブサービスの公式APIだけ。楽天のページはスクレイピングしない
- キー・IDは `.env`(手元)か GitHub Secrets(本番)。コードに直接書かない
- APIは1秒に1回以下。失敗したら待って最大3回まで

## 手元で動かす(作業の進め方 3 以降)
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # 値はCEOが入れる
```
