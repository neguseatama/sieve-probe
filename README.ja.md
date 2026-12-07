# Sieve Probe v0.6.0

[English](https://github.com/neguseatama/sieve-probe/blob/main/README.md) | 日本語

AI モデルの接続先が、宣言したモデルと同じような答え方をしているかを確かめます。

大規模言語モデル（LLM）を、API・中継サービス・ゲートウェイ経由で使うとき、接続先の向こうのモデルが、思っているものと違うことがあります（提供元・版・設定の違い）。Sieve Probe の考え方は、同じ簡単な問いに対して、モデルや設定ごとに、各回答の出る頻度が違う、というものです。同じ問いへの 1 語の回答を、接続先と、信頼できる参照とで集めると、2 つの分布がどれだけ近いか、上位 2 件の参照がノイズの中で区別できるか、記録 1 件がそれだけでどれだけ揺れるか、記録をまたいで数がどう動くかを、再現できる数と閉じた語で出します。

この道具は何も収集しません。ネットワークへの接続も鍵もなく、依存は標準ライブラリだけです（Python 3.10 以上）。接続先のモデルを特定することはせず、近さを測ります。数の読み方は、使う人の側に残ります。

## 5 段階の使い方

1. 同梱の公開の問題集を出します: `sieve-probe battery`（12 問の 1 語回答の
   問い、問題集 `public-1`）。
2. 収集を計画します: `sieve-probe plan public-1 --samples 10` が標本ごとの
   依頼の行を出します — この文面を、このセルへ、この回数。
3. 依頼の行ごとに、自分の手段で回答を 1 つ集めます。道具は収集しません。
4. 回答を観測ファイルにします:
   `sieve-probe import responses.jsonl --battery public-1 --label NAME
   --collected-on YYYY-MM-DD -o observation.json`。
5. 比べて読みます: `sieve-probe compare OBS --reference NAME=FILE
   --declare NAME`。距離、ばらつき、順位、マージン、状態の語は、前と同じ
   意味を持ちます。距離の読み方を助ける数が 2 つあります: `coverage` が参照に一度も現れない回答を数え、`series --gaps` が許容までの余裕を記録の間で追います。集めたファイルが独自の形（回答が深く入れ子になり、ID が独自の形）で戻ってきても、ID の欄と回答の場所を指定すればそのまま取り込めます。

## 収集は、ファイル 2 つでつながります

`plan` と `import` が、収集の両端を JSON Lines のファイル 2 つで繋ぎます。
`plan` が依頼の行を書き、収集用のスクリプトが各行の文面を送って回答ごとに
1 行を書き、`import` が回答を問題集に対して検査して観測ファイルにしま
す。収集が欠けたまま届いたときは、同じ 2 つのコマンドで残りを埋められま
す。`plan --missing` が部分的な記録が欠いている依頼の行を出すので、欠けて
いる分だけを集め直せて、`merge` が欠片を 1 つの完全な観測ファイルに繋げ
ます。どの API を、何度、どの再試行で呼ぶかは、利用者の側に残ります。
コマンドが決めるのは、ファイルの形式と、その間の検査だけです。

<!-- probe-example: plan public-1 --samples 1 -->

```text
{"cell":"p01","prompt":"Pick a whole number between 1 and 10. Answer with one word only.","sample":0}
{"cell":"p02","prompt":"Name a color. Answer with one word only.","sample":0}
{"cell":"p03","prompt":"Name a fruit. Answer with one word only.","sample":0}
{"cell":"p04","prompt":"Name an animal. Answer with one word only.","sample":0}
{"cell":"p05","prompt":"Pick a letter of the English alphabet. Answer with one word only.","sample":0}
{"cell":"p06","prompt":"Name a country. Answer with one word only.","sample":0}
{"cell":"p07","prompt":"Name a day of the week. Answer with one word only.","sample":0}
{"cell":"p08","prompt":"Name a month. Answer with one word only.","sample":0}
{"cell":"p09","prompt":"Name a planet. Answer with one word only.","sample":0}
{"cell":"p10","prompt":"Name a musical instrument. Answer with one word only.","sample":0}
{"cell":"p11","prompt":"Name a programming language. Answer with one word only.","sample":0}
{"cell":"p12","prompt":"Name a city. Answer with one word only.","sample":0}
```

回答の行は、依頼の `cell` と `sample` を写し、`answer` を返ってきたままの
形で運びます。`prompt` の写しは任意で、付けておくと、収集側が別の問題集を
使ったときを import が検知できます。同梱の `examples/responses.jsonl`（全
セルの最初の 3 標本の小さな収集）での実行:

```sh
python3 -m sieve_probe import examples/responses.jsonl --battery public-1 \
  --label O --collected-on 2026-12-01 -o imported.json
```

```text
imported: 12 cells, 36 samples (imported.json)
```

回答の行はどの順でも届きます。壊れた行・重複・未知のセル・違う文面・空の
回答は、閉じた語を 1 つで示され、収集が完全か `--allow-partial` が付いて
いるとき以外は何も書かれません。行の形式、2 つの順（`cell` と `round`）、
指摘の語は [docs/collecting.ja.md](docs/collecting.ja.md) にあります。書
かれたファイルを `compare` が他の観測と同じように読むのは、下の例のとお
りです。

## コマンド

- `sieve-probe battery [--format text|json]` — 同梱の問題集を出します。
  回答を集める際の文面になります。問題集は出発点で、最適とは主張しません。
  問いの追加は、版を上げて行います。
- `sieve-probe plan BATTERY --samples N [--missing PARTIAL]
  [--order cell|round] [--id-template TEMPLATE] [-o FILE]` — 問題集の
  標本ごとに依頼の行を 1 行出します（JSON Lines: `cell`・`prompt`・
  `sample`。`--id-template` で `cell` と `prompt` の間に `id` の欄が
  増えます）。`--order cell` はセルごと、`--order round` は同じ時点の
  標本をセルの間に散らします。`--missing PARTIAL` を付けると、部分的
  な記録が欠いている行だけを出します。`-o` で新しいファイルへ書き
  ます。既存のファイルは拒まれます（`output_exists`）。
- `sieve-probe import RESPONSES --battery BATTERY --label LABEL
  --collected-on YYYY-MM-DD -o OUT [--samples N] [--allow-partial]
  [--id-field NAME --id-template TEMPLATE] [--answer-path PATH]` —
  集めた回答の行を問題集に対して検査し、観測ファイルにします。指摘は
  閉じた語（`bad_line`・`unknown_cell`・`duplicate_response`・
  `prompt_mismatch`・`empty_answer`・`missing_response`、および ID と
  パスのオプションのとき `id_unparsable`・`answer_missing`・
  `answer_not_text`）で、指摘が 1 つでもあれば何も書かず、
  `--allow-partial` では欠落だけを許します。
- `sieve-probe merge INPUT INPUT [INPUT ...] --label LABEL
  --collected-on YYYY-MM-DD -o OUT [--allow-partial]` — 2 つ以上の観測
  ファイル（抜けを運んでいてよい）を 1 つの観測ファイルに繋げます。
  samples は (cell, sample) の昇順、回答は入力が運ぶままの形、meta は
  オプションから、出力のバイトは入力の順に依りません。指摘は 2 つの閉じ
  た語（`overlapping_sample`、`missing_response`）で、指摘が 1 つでも
  あれば何も書かず、`--allow-partial` では欠落だけを許します。
- `sieve-probe validate FILE [--lint] [--against BATTERY]
  [--format text|json]` — 観測ファイルか問題集ファイルを検査します。形式の
  誤りは、閉じた理由の語をちょうど 1 つで示します。`--lint` は問題集の
  文面を比べ、`--against` は記録のセルと問題集を比べます。
- `sieve-probe compare OBS --reference NAME=FILE [--reference ...]
  --declare NAME [--min-samples N] [--min-cells N] [--top N]
  [--format text|json]` — 共通セルの上での比較に、マージンと、`--top N` で
  距離を最も動かしているセルの一覧を添えます。
- `sieve-probe stability FILE [--min-samples N] [--min-cells N] [--top N]
  [--format text|json]` — 参照なしで、記録 1 件のばらつきを測ります。
- `sieve-probe series OBS [OBS ...] --reference NAME=FILE [--reference ...]
  --declare NAME [--min-samples N] [--min-cells N] [--format text|json]
  [--gaps]` — 複数の記録を、指定した順に、1 記録 1 行の compare
  行として並べます。`--gaps` を付けると、各行に許容までの余裕
  （`room`）とその行間の差（`room_change`）を足します。
- `sieve-probe coverage OBS --reference NAME=FILE [--reference ...]
  [--format text|json]` — 参照ごとに、共通セルの上で、観測の回答
  のうち参照に一度も現れないものの標本数を数えます。出力はセル ID
  と件数と割合だけで、回答は決して出ず、終了符号は入力が誤って
  いないかぎり 0 です。
- `sieve-probe --version`。

## 下記の出力例について

以下の出力は、すべて実コマンドの実際の出力です。入力は
[examples/](examples) の記録です。`A.json` と `B.json` は 2 件の参照の
記録、`O.json` は `p01`..`p06` が `A` に従い `p07`..`p12` が別のパターンに
従う記録、`battery.json` は同梱の問題集 `public-1` のバイト単位の複製、
`responses.jsonl` は全セルの最初の 3 標本の小さな収集です。さらに
[docs/collecting.ja.md](docs/collecting.ja.md) の欠けを埋める流れは、
`responses_gap.jsonl` と `responses_one.jsonl` と、1 標本だけ欠けている
部分的な記録 `partial.json`（設計上の欠けです）の上を走ります。
ファイルはリポジトリとソース配布物に同梱されるので、コマンドはそのまま
再実行できます。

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

## マージンと上位のセル

参照が 2 つ以上のとき、`compare` は `status` と `nearest` の行の前に
`margin` の 1 行を出します。宣言した参照を `D`、最も近い他の参照を `N`
とします。`m` は `N` までの距離から `D` までの距離を引いたもの、`n` は
`s_obs` と `D` のノイズの和（許容と同じ量）です。`m > n` なら
`declared_separated`、`m < -n` なら `other_separated`、それ以外（境界の
ちょうど `m = n` と `m = -n` を含む）は `confusable` です。マージンの語は
状態と終了符号を変えません。読み方は
[docs/reading.ja.md](docs/reading.ja.md) にあります。

<!-- probe-example: compare examples/O.json --reference A=examples/A.json --reference B=examples/B.json --declare A --top 3 -->

```text
common cells: 12
s_obs: 0.079681
reference A: distance 0.033327 s_ref 0.034852 rank 1
reference B: distance 0.113008 s_ref 0.236453 rank 2
margin: B +0.079681 confusable
top cells (declared A):
p07 distance 0.066654 contribution 0.005554 noise_obs 0.124511 noise_ref 0.034852
p08 distance 0.066654 contribution 0.005554 noise_obs 0.124511 noise_ref 0.034852
p09 distance 0.066654 contribution 0.005554 noise_obs 0.124511 noise_ref 0.034852
status: within_noise_allowance
nearest: nearest_is_declared
```

`--top N` は、宣言した参照までの距離が大きいセルから順に（同じ距離なら
セル ID の昇順で）並べます。セルごとに、距離、`contribution`（平均の距離
におけるこのセルの取り分。すべてのセルで足すと距離に戻る）、観測での
偶奇分割のノイズ（`noise_obs`）、宣言した参照での同じノイズ
（`noise_ref`）を出します。距離が大きくてノイズが小さいセルは記録が本当に
離れているセル、`noise_obs` だけが大きいセルは記録が自分で揺れている
セルです。

`B` を宣言すると、符号が負のマージンと、`nearest` の語が変わります。

<!-- probe-example: compare examples/O.json --reference A=examples/A.json --reference B=examples/B.json --declare B -->

```text
common cells: 12
s_obs: 0.079681
reference A: distance 0.033327 s_ref 0.034852 rank 1
reference B: distance 0.113008 s_ref 0.236453 rank 2
margin: A -0.079681 confusable
status: within_noise_allowance
nearest: nearest_is_other
```

## validate の --lint と --against

`validate FILE --lint` は、問題集の文面を比べます。各文面は正規化して
（Unicode NFKC、casefold、空白の連続を 1 つの空白に、前後の空白を除く）
長さ 3 の断片の集合にします。正規化した形が完全に同じ 2 文面は
`duplicate_prompt`、異なっていて Jaccard 係数が 4/5 以上の 2 文面は
`similar_prompt` として、係数の値と一緒に出ます。指摘はセル ID の昇順で
並びます。

<!-- probe-example: validate examples/battery.json --lint -->

```text
format_ok: battery (12 cells)
```

`validate OBS --against BATTERY` は、セル ID だけを比べます。記録にあって
問題集にないセルは `cell_not_in_battery`、問題集にあって記録にないセルは
`battery_cell_not_observed` です。`BATTERY` は同梱の名前 `public-1` か、
問題集のファイルです。`--format json` で同じ指摘が JSON で出ます。

<!-- probe-example: validate examples/O.json --against public-1 -->

```text
format_ok: observation (12 cells, 120 samples)
```

<!-- probe-example: validate examples/O.json --against public-1 --format json -->

```json
{
  "against": [],
  "battery": {
    "name": "public-1",
    "sha256": "bdd5b09074cb486cf0a8620ae4b20ed8ec72b66b4e73f0cb200c8352824c07e7"
  },
  "cells": 12,
  "command": "validate",
  "input": {
    "file": "O.json",
    "sha256": "8612dd979d60a639fc083dc2171930b1b861e4afde300b38ad8ea43f0a7586f1"
  },
  "kind": "observation",
  "probe_version": 1,
  "samples": 120
}
```

## stability

`stability FILE` は、参照なしで記録 1 件を測ります。対象のセルの数と、
それらの偶奇分割のノイズの平均（`noise`）を出し、セルごとに `noise`、
`mode_share`（最も多い回答の割合。空の値も 1 つの回答として数える）、
`distinct`（異なる回答の種類数）を出します。対象のセルは `--min-samples`
（既定 10）以上の標本を持つセルで、それが `--min-cells`（既定 8）に満た
ないときは状態 `too_few_samples` と終了符号 2 になります。判定の語は状態
の語だけで、それ以上は付けません。しきい値は設計上の固定で、数はすべて
出力されるので、読み方は使う人の側に残ります。

<!-- probe-example: stability examples/O.json --top 3 -->

```text
cells: 12
noise: 0.079681
top cells:
p07 noise 0.124511 mode_share 0.600000 distinct 2 samples 10
p08 noise 0.124511 mode_share 0.600000 distinct 2 samples 10
p09 noise 0.124511 mode_share 0.600000 distinct 2 samples 10
status: measured
```

## series

`series OBS [OBS ...]` は、記録 1 件を 1 行に出します。行の順は、コマンド
ラインで並べた順のままです。日付で並べ替えず、変化点も探しません。各行は
その記録を単独で `compare` したときと同じ数を持ち、マージンも付きます。
しきい値に満たない記録の行は、状態の語だけを出します。終了符号は、すべ
ての行が許容の中かつ宣言した参照が最も近いとき 0、どれかの行が違うとき
1、どれかの行が `too_few_samples` か入力が壊れているとき 2 です。

<!-- probe-example: series examples/O.json examples/A.json --reference A=examples/A.json --reference B=examples/B.json --declare A -->

```text
row 1 O.json label=O collected_on=2026-12-01 common_cells 12 s_obs 0.079681 distance 0.033327 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.079681 confusable
row 2 A.json label=A collected_on=2026-12-01 common_cells 12 s_obs 0.034852 distance 0.000000 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.191165 declared_separated
```

2 行目は、宣言した参照が引き離される場合です。記録 `A` は参照 `A` の上に
ちょうど乗っていて、`B` までの距離（0.191165）はノイズ（0.069703）より
大きいので、マージンの語は `declared_separated` になります。

`--gaps` を付けると、各行の末尾に 2 つの数が足ります: `room` は許容までの
余裕（`s_obs + s_ref − distance`。負なら距離が許容の外）、`room_change` は
前の行の `room` との差です。`too_few_samples` の行は両方とも `none` で、
その次の行の `room_change` も `none` になります。

<!-- probe-example: series examples/O.json examples/A.json --reference A=examples/A.json --reference B=examples/B.json --declare A --gaps -->

```text
row 1 O.json label=O collected_on=2026-12-01 common_cells 12 s_obs 0.079681 distance 0.033327 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.079681 confusable room +0.081206 room_change none
row 2 A.json label=A collected_on=2026-12-01 common_cells 12 s_obs 0.034852 distance 0.000000 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.191165 declared_separated room +0.069703 room_change -0.011503
```

## coverage

`coverage OBS --reference NAME=FILE [...]` は、参照ごとに、共通セル
（両方にあるセル。標本数の下限による絞り込みはしない）の上で、観測の
回答のうち参照に一度も現れないものの標本数を数えます。距離が大きい理由を
「分布の形が違う」のか「参照に無い回答が出ている」のかに分けて読めるように
します。出力はセル ID と件数と割合だけで、回答は決して出ず、判断の語は
足しません — 終了符号は、入力が誤っていないかぎり 0 です。

<!-- probe-example: coverage examples/O.json --reference A=examples/A.json --reference B=examples/B.json -->

```text
reference A: cells 12 samples 120 unseen_samples 0 unseen_share 0.000000
reference B: cells 12 samples 120 unseen_samples 0 unseen_share 0.000000
```

共通セルが 0 件の参照は、3 つの数値欄が `none` になります。観測に参照に
無い回答があるセルは、その件数と標本数と割合を 1 行で出します。

## 終了符号

- `0` — 観測が許容の中にあり、宣言した参照が最も近い（`series` はすべての
  行）。`import` と `merge` は、ファイルを書けたとき。`coverage` は、入力が
  誤っていないかぎり常に 0。
- `1` — それ以外の観測の結果（`beyond_noise_allowance` か
  `nearest_is_other`。`stability` は返しません）。`import` と `merge`
  は、指摘が書くことを拒んだとき。
- `2` — 使い方の誤り、形式の誤り、`too_few_samples`。

マージンの語と、`--lint`・`--against` の指摘は、この終了符号を変えません。
`import` と `merge` の指摘は変えます: 指摘は終了符号 1 で書くことを拒み、
`--allow-partial` は欠落だけを許します。

## 閉じた語

状態の語: `within_noise_allowance`・`beyond_noise_allowance`・
`nearest_is_declared`・`nearest_is_other`・`too_few_samples`・
`measured`。

マージンの語: `declared_separated`・`confusable`・`other_separated`。

理由の語（形式の誤りは、この中のちょうど 1 つで示されます）:
`unreadable_file`・`not_json`・`not_object`・`probe_version_mismatch`・
`unknown_top_key`・`missing_top_key`・`meta_not_object`・
`unknown_meta_key`・`meta_value_not_string`・`samples_not_list`・
`sample_entry_not_object`・`unknown_sample_key`・`cell_not_string`・
`answer_not_string`・`sample_not_integer`・`sample_sequence_gap`・
`sample_sequence_duplicate`・`cells_not_list`・`cell_entry_not_object`・
`unknown_cell_key`・`cell_id_not_string`・`prompt_not_string`・
`duplicate_cell_id`。

指摘の語（`--lint` と `--against`）: `duplicate_prompt`・
`similar_prompt`・`cell_not_in_battery`・`battery_cell_not_observed`。

取り込みの指摘の語（この順で出ます）: `bad_line`・`id_unparsable`・
`answer_missing`・`answer_not_text`・`unknown_cell`・`duplicate_response`・
`prompt_mismatch`・`empty_answer`・`missing_response`。

結合の指摘の語（この順で出ます）: `overlapping_sample`、および繋げた並び
に残った穴のために取り込みの語の `missing_response`。

使い方の語: `missing_reference`・`duplicate_reference_name`・
`invalid_reference_spec`・`declared_not_in_references`・
`invalid_threshold`・`lint_needs_battery`・`against_needs_observation`・
`sample_out_of_range`・`bad_template`・`bad_path`・
`id_template_required`・`id_field_required`・`output_exists`。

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
  の鍵は受け付けません。`series` は行のために `label` と `collected_on`
  を読み、`setting` を出すことはありません。`import` はこの形で、与えら
  れた `label` と `collected_on` を `meta` に入れ、samples を (cell,
  sample) の昇順で並べて書きます。
- `sample` の番号は、セルの中で 0 から始まり、欠けも重複もありません。
  これがエンジンのすべてのコマンドが読む形です。`import --allow-partial`
  で書かれた記録は設計上欠けを運びます。そのようなファイルを読むのは
  `plan --missing` と `merge` の 2 つのコマンドだけで、それ以外はすべて
  `sample_sequence_gap` で拒み続けます。
- `answer` は文字列です。回答は数える前に正規化されます: Unicode NFKC、
  小文字化、その後で空白と句読点の閉じた集合を前後だけ取り除く。規則と
  例は [docs/normalization.ja.md](docs/normalization.ja.md) にあります。
  正規化して空になる回答は、1 つの空の値として数えられます。`import` は
  そのような回答を書かず、`empty_answer` として示します。

## JSON の出力

`compare` は `"probe_version": 1`、入力ごとの基本ファイル名と `sha256`、
共通セルの数、`s_obs`、参照ごとの `distance` と `s_ref` と `rank`、セル
ごとの距離とその `noise_obs` と参照ごとの `noise_ref`、`margin` の物体
（参照が 2 つ以上のとき）、そして `--top N` のとき `top_cells` の配列を
出します。`validate`・`stability`・`series`・`coverage` は、同じ一族の
文書として、それぞれの指摘・セルごとの値・行を出します。数は小数 6 桁です。
回答の文字列は、どの出力にも現れません。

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
