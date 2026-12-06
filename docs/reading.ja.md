# マージンと上位のセルの読み方

以下は Sieve Probe 0.5.0 の読み方の規則です。`compare` の `margin` の行と
上位のセルが何を言っているか、`stability` と `series` がどの数を足すか、
`coverage` コマンドと `series` の `--gaps` が何を足すか。出力例は同梱の
`examples/` の記録からのもので、数はすべて厳密な分数で計算され、出力の直前
に 1 回だけ六桁へ丸められます。

## マージン

参照が 2 つ以上のとき、`compare` は `status` と `nearest` の行の前に
`margin` の 1 行を出します。距離だけでは分からない問い、つまり宣言した
参照と、次に近い参照が、ノイズの中で区別できるか、に答える行です。

- 宣言した参照を `D`、`D` 以外で距離が最も小さい参照を `N` とします
  （同じ距離なら名前の昇順で先）。
- `m` は、`N` までの距離から `D` までの距離を引いたものです。
- `n` は、`s_obs` と `D` のノイズの和です。許容の規則と同じ量です。
- 語は、`m > n` なら `declared_separated`、`m < -n` なら
  `other_separated`、それ以外は `confusable` です。境界のちょうど
  `m = n` と `m = -n` も `confusable` になります。

マージンの語は、状態語と終了符号を変えません。言うのは、上位 2 件の参照
の間の隔たりがノイズとどちらが大きいかであって、観測が許容の中にあるか
どうかではありません。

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

この例では `N` は `B` で、`m = 0.113008 - 0.033327 = +0.079681`、
`n = 0.079681 + 0.034852 = 0.114533` です。隔たりがノイズの中に収まるので
語は `confusable` になります。`B` を宣言したときは `margin: A
-0.079681 confusable` と出ます。符号が負というのは宣言した参照のほうが
遠いということですが、`A` までの隔たりはまだノイズより小さい、という
意味です。

## 上位のセル

`--top N` は、宣言した参照までの距離が大きいセルから `N` 件を並べます
（同じ距離ならセル ID の昇順）。1 行が 1 セルです。

- `distance` — このセルの、宣言した参照への Jensen–Shannon 距離。
- `contribution` — 平均の距離におけるこのセルの取り分
  （`distance ÷ 共通セルの数`）。すべての共通セルの `contribution` を足すと、
  宣言した参照の距離にちょうど戻ります。
- `noise_obs` — 観測におけるこのセルの偶奇分割のノイズ（`sample` の偶数の
  半分と奇数の半分の距離）。
- `noise_ref` — 同じ偶奇分割のノイズを、宣言した参照で測ったもの。

`distance` が大きくて `noise_obs` と `noise_ref` が小さいセルは、記録が
本当に参照から離れているセルです。`noise_obs` だけが大きいセルは、記録が
自分で揺れているセルです。例では距離のすべてが `p07`..`p12` から来ていて
（`contribution` 0.005554 × 6 セル = 距離 0.033327）、同じセルが観測側の
ノイズも最も大きい（0.124511）ことが読み取れます。

## stability と series が足す数

`stability` は、セルごとに `noise`（このセルの偶奇分割の距離）、
`mode_share`（最も多い回答の割合。空の値も 1 つの回答として数える）、
`distinct`（異なる回答の種類数）を出します。判定の語は `measured` と
`too_few_samples` の状態語だけで、それ以上は付けません。しきい値は設計上
の固定で、数はすべて出力されるので、読み方は使う人の側に残ります。

`series` は、記録 1 件を 1 行に出します。行の順は、利用者がコマンドライン
で並べた順のままです。各行の数は、その記録を単独で `compare` したときの
数と同じで、マージンも付きます。日付で並べ替えず、変化点も探しません。

## coverage

`coverage` は、参照ごとに、共通セル（両方にあるセル。標本数の下限による
絞り込みはしない）の上で、観測の回答のうち参照に一度も現れないものの標本
数を数えます。距離が大きい理由は「分布の形が違う」のか「参照に無い回答が
出ている」のかのどちらかで、`coverage` はこの 2 つを分けます。

<!-- probe-example: coverage examples/O.json --reference A=examples/A.json --reference B=examples/B.json -->

```text
reference A: cells 12 samples 120 unseen_samples 0 unseen_share 0.000000
reference B: cells 12 samples 120 unseen_samples 0 unseen_share 0.000000
```

`unseen_samples` は、正規化後の回答が、そのセルの参照の回答の集合に無い
観測標本の数です。`samples` は共通セルの観測標本の合計です。
`unseen_share` はその比です。共通セルが 0 件の参照は、3 つの数値欄が
`none` になります。unseen があるセルは、その件数と標本数と割合を 1 行で
出します。

```text
cell p01 reference A unseen 3 of 10 share 0.300000
```

回答は決して出ず、判断の語は足しません。終了符号は、入力が誤っていない
かぎり 0 です。

## series --gaps

`--gaps` を付けると、`series` の各行の末尾に 2 つの数が足ります。

- `room` — 許容までの余裕（`s_obs + s_ref − distance`）。`s_ref` は宣言
  した参照のノイズ、`distance` は宣言した参照までの距離です。負なら距離が
  許容の外にあります。値は厳密な分数から計算し、1 回だけ丸めます。丸めた
  値どうしの引き算は、最後の桁で 1 つずれることがあります。
- `room_change` — 前の行の `room` との差（今の行 − 前の行）。最初の行と、
  前の行が `too_few_samples` の行は `none` です。

<!-- probe-example: series examples/O.json examples/A.json --reference A=examples/A.json --reference B=examples/B.json --declare A --gaps -->

```text
row 1 O.json label=O collected_on=2026-12-01 common_cells 12 s_obs 0.079681 distance 0.033327 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.079681 confusable room +0.081206 room_change none
row 2 A.json label=A collected_on=2026-12-01 common_cells 12 s_obs 0.034852 distance 0.000000 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.191165 declared_separated room +0.069703 room_change -0.011503
```

行 1: `room = 0.079681 + 0.034852 − 0.033327 = 0.081206`。行 2:
`room = 0.034852 + 0.034852 − 0.000000 = 0.069703`、`room_change =
0.069703 − 0.081206 = −0.011503`。符号はマージンと同じ流儀で、正は `+`、
負は `−`、零は符号なしです。`too_few_samples` の行は
`room none room_change none` で、`--gaps` を付けない `series` の出力は
変わりません。
