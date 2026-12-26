# わが家のじゅんび(小学校の入学準備・進級準備のチェックリスト)

チェックリストと、1つあたりの値段の計算を出す静的サイトのコード(`python -m tanka.build --guides`)。
日用品の単価比較(楽天API)のコードも入っているが、そのページはまだ公開していない。
計画・運営メモは別の場所(非公開)で管理し、このリポジトリにはコードと設定だけを置く。

## フォルダ
| 場所 | 中身 |
|-|-|
| `config/items.yaml` | 対象品目(検索語・ジャンルID・単位・除外語) |
| `config/events.yaml` | セール日程(人が手で更新) |
| `src/tanka/` | 取得・単価計算・ランキング・HTML生成のコード |
| `templates/` | Jinja2 テンプレート |
| `static/` | CSS など |
| `data/history/` | 日ごとの結果JSON `YYYY-MM-DD.json`(品目・単位ごとの最安単価と上位。同じ日は上書き。リポジトリに残す) |
| `samples/` | 架空のデータ(`sample_products.json` = 見本、`sample_history.json` = 推移グラフの見本、`fake_api/` = 楽天APIの形に似せた架空の応答) |
| `logs/` | unparsed.csv など(git には入れない) |
| `dist/` | 生成したサイト(Cloudflare Pages に出す。git には入れない) |
| `.github/workflows/daily.yml` | 毎日の自動更新の下書き(いまは手動実行だけ。schedule はコメント) |

## 守ること
- データは楽天ウェブサービスの公式APIだけ。楽天のページはスクレイピングしない
- キー・IDは `.env`(手元)か GitHub Secrets(本番)。コードに直接書かない
- APIは1秒に1回以下。失敗したら待って最大3回まで

## 手元で動かす(作業の進め方 3 以降)
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # 値は自分で入れる
```

## 動かし方(4つのモード)
`src` に移ってから実行する。どれも `dist/` にサイトを作る。

| コマンド | データ | ネット | 履歴 |
|-|-|-|-|
| `..\.venv\Scripts\python -m tanka.build --sample` | `samples/sample_products.json`(架空) | 出ない | 書かない |
| `..\.venv\Scripts\python -m tanka.build --fake` | `samples/fake_api/`(架空のAPI応答)を取得→変換から通す | 出ない | `data/history_fake/`(git に入れない) |
| `..\.venv\Scripts\python -m tanka.build --guides` | `config/guides/`(読みものだけ。ランキングは作らない) | 出ない | 書かない |
| `..\.venv\Scripts\python -m tanka.build --guides --preview --out ../dist_preview` | 同上。まだ作っていないリンクの場所を点線で出す(手元の確認用。公開しない) | 出ない | 書かない |
| `..\.venv\Scripts\python -m tanka.build` | 楽天の商品検索API(本番) | 出る | `data/history/YYYY-MM-DD.json` |

- 本番モードは `.env`(または環境変数)の `RAKUTEN_APP_ID`・`RAKUTEN_ACCESS_KEY`・`SITE_URL` が無いと、何もせずに終了コード 3 で止まる。`RAKUTEN_AFFILIATE_ID` は空でも動く(そのときはアフィリエイトIDを付けずに呼ぶ)
- APIは1秒に1回以下。429・5xx・通信エラーは 2→4→8 秒待って最大3回まで再試行。400・403 は再試行しない。取得に失敗したら `dist/` は前のまま
- `--sample` と `--fake` のページは「見本」の帯と noindex が付く

テスト(HTTPはすべてモック。楽天には出ない):
```
.venv\Scripts\python -m unittest discover -s tests
```

## キーが届いたら
1. `.env` に4つの値を書く(`copy .env.example .env`)。`src` で `..\.venv\Scripts\python -m tanka.build` を1回だけ動かし、`dist/` と `logs/unparsed.csv` を確かめる
2. 応答の項目名・`postageFlag` の意味が想定どおりか確かめる(違えば `src/tanka/fetch.py` の `to_product` と `POSTAGE_INCLUDED_FLAG` を直す)。ジャンルIDを `config/items.yaml` に入れる
3. GitHub の Secrets に同じ4つを登録 → Pages を「GitHub Actions」に設定 → `daily` を手動で1回動かす → 問題なければ `daily.yml` の `schedule` のコメントを外す

## 取得のコード
- `src/tanka/fetch.py`:設定の読み込み(`load_settings`)、APIクライアント(`RakutenClient`)、応答→内部の商品形式の変換(`to_product`)、仮のAPI(`FakeSession`)
- `src/tanka/history.py`:日ごとの保存(`save_history`)と、最安単価の推移の読み出し(`load_series`。グラフ用)
- `src/tanka/trend.py`:品目ページの「1位の単価の推移」の座標計算(描画は `templates/_trend.html`)
