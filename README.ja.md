# Sieve Probe v0.1.0

[English](https://github.com/neguseatama/sieve-probe/blob/main/README.md) | 日本語

AI モデルの接続先が、宣言したモデルと同じような答え方をしているかを確かめます。

大規模言語モデル（LLM）を、API・中継サービス・ゲートウェイ経由で使うとき、接続先の向こうのモデルが、思っているものと違うことがあります（提供元・版・設定の違い）。Sieve Probe の考え方は、同じ簡単な問いに対して、モデルや設定ごとに、各回答の出る頻度が違う、というものです。同じ問いへの 1 語の回答を、接続先と、信頼できる参照とで集めると、2 つの分布がどれだけ近いかを、各記録のばらつきと一緒に、再現できる数と閉じた語で出します。

この道具は何も収集しません。ネットワークへの接続も鍵もなく、依存は標準ライブラリだけです（Python 3.10 以上）。接続先のモデルを特定することはせず、近さを測ります。数の読み方は、使う人の側に残ります。

## 5 段階の使い方

1. 同梱の公開の問題集を出します: `sieve-probe battery`（12 問の 1 語回答の
   問い、問題集 `public-1`）。
2. 自分の手段で、標本ごとに回答を 1 つ集めます。道具は収集しません。
3. 回答を観測ファイル（JSON、形は下記）に記録します。参照の記録も
   同じ形で記録します。
4. 比べます: `sieve-probe compare OBS --reference NAME=FILE --declare NAME`。
5. 距離、ばらつき、順位、状態の語を読みます。終了符号が同じ意味を
   持ちます。

## コマンド

- `sieve-probe battery [--format text|json]` — 同梱の問題集を出します。
  回答を集める際の文面になります。問題集は出発点で、最適とは主張しません。
  問いの追加は、版を上げて行います。
- `sieve-probe validate FILE` — 観測ファイルか問題集ファイルを検査します。
  形式の誤りは、閉じた理由の語をちょうど 1 つで示します。
- `sieve-probe compare OBS --reference NAME=FILE [--reference ...]
  --declare NAME [--min-samples N] [--min-cells N] [--format text|json]` —
  共通セルの上での比較です。
- `sieve-probe --version`。

## 距離とばらつき

- 距離は Jensen–Shannon ダイバージェンス（底 2、値は 0 から 1、平方根は
  取らない）です。セルごとに計算し、共通セルで平均します。
- 共通セルは、観測とすべての参照にあり、標本数の合計が `--min-samples`
  （既定 20）に届くセルです。共通セルが `--min-cells`（既定 8）に満たない
  ときは、状態 `too_few_samples` と終了符号 2 になります。
- ばらつきは、記録 1 件の各セルを `sample` の偶数と奇数に分け、2 つの半分
  の距離を共通セルで平均したものです（観測は `s_obs`、参照は `s_ref`）。
- 許容: 宣言した参照との距離を `s_obs + s_ref` と比べます。以下なら状態は
  `within_noise_allowance`、上なら `beyond_noise_allowance` です。閾値は
  設計上の固定で、数はすべて出力されるので、読み方は使う人の側に
  残ります。
- 最も近い参照は距離が最小のものです。差が 0.000000001 未満の距離は
  同じ順位になります。宣言した参照がその最も近い集まりに含まれるとき
  状態は `nearest_is_declared`、含まれないとき `nearest_is_other` です。

## 終了符号

- `0` — 観測が許容の中にあり、宣言した参照が最も近い。
- `1` — それ以外の観測の結果（`beyond_noise_allowance` か
  `nearest_is_other`）。
- `2` — 使い方の誤り、形式の誤り、`too_few_samples`。

## 閉じた語

状態の語: `within_noise_allowance`・`beyond_noise_allowance`・
`nearest_is_declared`・`nearest_is_other`・`too_few_samples`。

理由の語（形式の誤りは、この中のちょうど 1 つで示されます）:
`unreadable_file`・`not_json`・`not_object`・`probe_version_mismatch`・
`unknown_top_key`・`missing_top_key`・`meta_not_object`・
`unknown_meta_key`・`meta_value_not_string`・`samples_not_list`・
`sample_entry_not_object`・`unknown_sample_key`・`cell_not_string`・
`answer_not_string`・`sample_not_integer`・`sample_sequence_gap`・
`sample_sequence_duplicate`・`cells_not_list`・`cell_entry_not_object`・
`unknown_cell_key`・`cell_id_not_string`・`prompt_not_string`・
`duplicate_cell_id`。

使い方の語: `missing_reference`・`duplicate_reference_name`・
`invalid_reference_spec`・`declared_not_in_references`・`invalid_threshold`。

## 観測ファイルの形

```json
{
  "probe_obs_version": 1,
  "meta": {"label": "my-endpoint", "collected_on": "2026-11-29",
           "setting": "temperature 1.0"},
  "samples": [
    {"cell": "p01", "sample": 0, "answer": "seven"},
    {"cell": "p01", "sample": 1, "answer": "Seven."}
  ]
}
```

- `meta` の 3 つの鍵は任意の文字列で、どれも省けます。それ以外の `meta`
  の鍵は受け付けません。
- `sample` の番号は、セルの中で 0 から始まり、欠けも重複もありません。
- `answer` は文字列です。回答は数える前に正規化されます: Unicode NFKC、
  小文字化、その後で空白と句読点の閉じた集合を前後だけ取り除く。規則と
  例は [docs/normalization.ja.md](docs/normalization.ja.md) にあります。
  正規化して空になる回答は、1 つの空の値として数えられます。

## compare の JSON 出力

`"probe_version": 1`、入力ごとの基本ファイル名と `sha256`、共通セルの数、
`s_obs`、参照ごとの `distance` と `s_ref` と `rank`、セルごとの距離、
状態の語。数は小数 6 桁です。回答の文字列は、どの出力にも現れません。

## 決定論

エンジンは正確な分数と固定小数点の対数で計算します。距離の計算に
浮動小数は入りません。同じ入力は、どの OS でもバイト単位で同じ出力に
なります。小数 6 桁への丸めは、出力の直前に 1 か所だけです
（0.5 は切り上げ）。

## 開発

```
python3 -m unittest discover -s tests
```

## ライセンス

MIT License。[LICENSE](https://github.com/neguseatama/sieve-probe/blob/main/LICENSE) を参照してください。

Copyright (c) 2026 Kai IWASAKI
