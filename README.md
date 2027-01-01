# アドレス・ベース・レジストリ

デジタル庁の[アドレス・ベース・レジストリ](https://dataset.address-br.digital.go.jp/)の、都道府県・市区町村・町字のマスタと、住居表示の街区・住居、地番のマスタを、SQL で検索・集計できるテーブルにしたデータセットです。それぞれ代表点の座標を持ち、住所の正規化やジオコーディング、町字ごとの集計に使えます。

## 出典と利用条件

- 「アドレス・ベース・レジストリ」（デジタル庁）の各マスタデータと位置参照拡張を加工して作成しています
- アドレス・ベース・レジストリの利用規約に従います

## テーブル

| テーブル | 内容 | 行数 |
| --- | --- | ---: |
| `addresses.prefectures` | 都道府県マスタ | 47 |
| `addresses.cities` | 市区町村マスタ（政令指定都市は市と区の両方の行） | 1,918 |
| `addresses.towns` | 町字マスタ（大字・町・丁目・小字） | 727,396 |
| `addresses.residential_blocks` | 住居表示の街区マスタ（「1番」） | 924,884 |
| `addresses.residences` | 住居表示の住居マスタ（「3号」） | 21,984,788 |
| `addresses.parcels` | 地番マスタ（「○番地」「○番○」） | — |
| `addresses.source_file` | 取得したファイル（都道府県・市区町村・町字のマスタと位置参照拡張の zip） | 6 |

テーブルの結合キーは次のとおりです。

- 町字: `local_government_code`・`street_address_id`
- 街区: 町字のキーと `block_id`
- 住居: 街区のキーと `residence_id`・`residence_branch_id`
- 地番: 町字のキーと `land_id`

`prefectures`・`cities`・`towns` の `source_sha256` は、その行の名称とコードを読んだファイルの SHA-256 です。`addresses.source_file` の `sha256` と結合すると、配信元の URL と掲載ページを確認できます。

`local_government_code` は 6 桁（チェックディジット付き）なので、lg_code・zipcode・houjin_bangou と結合できます。5 桁のコードとは `cities.city_code` で結合してください。

## 使い方

千代田区の町字ごとに、住居表示の街区の数を出す:

```sql
SELECT t.larger_section_town, t.chome, count(*) AS blocks
FROM address_br.addresses.towns AS t
JOIN address_br.addresses.residential_blocks AS b USING (local_government_code, street_address_id)
WHERE t.local_government_code = '131016'
GROUP BY ALL
ORDER BY blocks DESC;
```

テーブルは `local_government_code` の順に並んでいるので、`local_government_code` で絞ると読み込む量が小さくなります。

## 注意

- 住所の「○番」は `block_number`、「○号」は `residence_number` です。地番は本番が `land_number_1`、枝番が `land_number_2`・`land_number_3` です。ほとんどは半角数字の文字列ですが、文字を含む値もあります（「南2」「ア」など）
- 住居表示を実施している町字（`towns.displayed_address_flag` が true）は、街区と住居まで座標を引けます。ただし 6 万 1,375 件のうち 2,322 件は街区の行が無く、町字の代表点までしか引けません
- 住居表示を実施していない町字は、地番を `parcels` で引けます。地番の代表点は一部の筆にしか無く（日野市で 10%、千代田区で 1%）、無ければ町字の代表点までしか引けません
- 町字の代表点は 19 万 7,363 件で、大字・丁目の 9 割にあり、小字にはほとんどありません
- 丁目の表記は市区町村ごとに違います（「１丁目」「三丁目」）。住所の文字列と照合するときは正規化してください。丁目の有無や大字・字の扱いも、照合で表記の揺れが出やすいところです
- `towns.land_numbering_code` が 1 の小字では、地番はその小字の中でだけ一意です。小字を省いた地番の住所を大字で検索すると、別の小字の地番に当たることがあります
- 代表点の測地系は元データのままで、変換していません（`towns` は JGD2011 と JGD2000 が混在、`residential_blocks` は JGD2000、それ以外は JGD2011）
- ある時点のバージョンで、廃置分合の履歴は持ちません

## 更新

```bash
uv sync
bash scripts/build.sh
```

## ライセンス

このリポジトリのコードのライセンスは [MIT](LICENSE.md) です。データには適用されません。データの利用条件は、出典の説明を確認してください。

### 町字CSVの新形式を検査する

デジタル庁は[町字CSVの形式変更](https://www.digital.go.jp/policies/base_registry_address/csv-format-change)を2027年1月27日以降に予定しています。公開用ビルドは引き続き既存の ZIP と位置参照拡張を読みます。新しい全国版を取得したら、リポジトリ直下で次のコマンドを実行してください。検査はローカルで完結します。

```bash
uv run python scripts/check_machiaza.py /path/to/mt_machiaza.csv.gz
uv run python -m unittest discover -s tests
```

[変更内容の詳細](https://www.digital.go.jp/policies/base_registry_address/csv-format-change/summary)に沿って、列名と順序、町字キーの一意性、コード値、日付の前後、座標の対と範囲を検査します。全国版には47都道府県が必要です。結果を `data/abr/check/mt_machiaza.parquet` に書きます。原典の44列に、入力ファイルの SHA-256 を加えます。検査に失敗したときは前回のファイルを残します。

非圧縮の[公式サンプル](https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/f786e144-633b-4c9e-a52e-5e3f5ebfd990/07ca96c6/20261215_policies_base-registry-address_sample-data_01.csv)は `uv run python scripts/check_machiaza.py --sample /path/to/sample.csv` で確認できます。このときの出力は `data/abr/check/sample.parquet` です。

標準出力には既存の `data/mt_town_all.csv.zip` と比較した市区町村別の町字キーの追加・消失数、住居表示の変更数、混在数、廃止日のある行数、代表点数と新形式の行数を JSON で出します。サンプルは収録された市区町村に絞って旧版と比較します。サンプルに市区町村の一部だけを収録しているとき、比較上の消失は廃止を意味しません。

切り替え前に次の点を確認してください。

- 住居表示の実施と非実施が同じ町字にある場合、旧版の2行を新しいコード `2` として比較します。混在を一律に実施か非実施のどちらかに置き換えると、片方の住所が検索から漏れます。
- 新形式では起番フラグの `0` は非起番、空欄は登記情報にないことを表します。自治体の確認状態も意味が変わります。旧版の値を前提にした処理を確認してください。
- 京都の通り名、同一大字と同一小字の識別情報、行政事務標準文字はそれぞれ新しい列に残します。郵便番号は新形式にありません。既存の列や、代表点・旧フルセットと結合している処理への影響を確認してください。
