"""楽天 日用品の単価比較サイト。

予定のモジュール(作業の進め方 3 で作る):
  fetch.py   楽天市場商品検索API(公式APIのみ。1秒1回以下、失敗時は待って最大3回)
  parse.py   商品名から内容量・個数を読み取り、単価を出す(読めないものは logs/unparsed.csv)
  rank.py    送料込み・レビュー10件以上で絞り、実質単価の安い順に上位10件
  history.py data/history/YYYY-MM-DD.json の保存と最安値の推移
  build.py   Jinja2 で dist/ に静的HTMLを出力
キーやIDは環境変数(RAKUTEN_APP_ID, RAKUTEN_ACCESS_KEY, RAKUTEN_AFFILIATE_ID, SITE_URL)からだけ読む。
"""
