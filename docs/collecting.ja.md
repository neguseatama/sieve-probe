# plan と import で回答を集める

Sieve Probe は自分では何も収集しません。ネットワークも鍵も依存もありませ
ん。収集のコマンド群は、利用者自身の収集の前後を繋ぐ書類仕事です。
`plan` が問題集を標本ごとの依頼の行に変え、収集用のスクリプトが各行の文面
を送って回答ごとに 1 行を書き、`import` が回答を検査して、`compare`・
`stability`・`series` が読む観測ファイルにします。収集が欠けたまま
届いたときは、`plan --missing` が部分的な記録を読んで足りない依頼だけを
出し、`merge` が欠けた分を繋げて 1 つの完全な観測ファイルにします。
橋渡しは、JSON Lines のファイル 2 つで十分です。

```text
plan  →  requests.jsonl  →  利用者の収集  →  responses.jsonl  →  import
                                                                   ↓
                                                 観測ファイル → compare
```

どの接続先を、どのクライアントで、何度、どの再試行で呼ぶかは、すべて
利用者の側に残ります。以下の 2 つのコマンドが決めるのは、ファイルの形式と
その間の検査だけです。

## 依頼の行

```
sieve-probe plan BATTERY --samples N [--missing PARTIAL]
  [--order cell|round] [--id-template TEMPLATE] [-o FILE]
```

- `BATTERY` は同梱の名前 `public-1` か、問題集のファイル（`validate` が
  読むのと同じ形）です。壊れた問題集は、`validate` が使う形式の語をちょう
  ど 1 つで示して拒みます。
- `--samples N` はセルごとの標本数です。1 より小さい数は
  `invalid_threshold` で拒まれます。
- 依頼の行は、`cell`・`prompt`・`sample` の 3 つの鍵を昇順に並べた 1 つの
  JSON 物体です。区切りは詰め、ASCII への退避はしません。`sample` は
  0 始まりです。出力は UTF-8 で、改行は LF です。`--id-template` を付けると、
  `cell` と `prompt` の間に `id` の欄が増えます。
- `--order cell`（既定）は、1 セル分の全標本を先に送ってから次のセルに
  移ります。`--order round` は、まず全セルの sample 0、次に全セルの
  sample 1、という順です。収集中に回答がゆっくり動くおそれがあるときは
  `round` を選びます。動きが最後のセルに積もらず、セルの間に均等に散り
  ます。どちらの順も乱数を使わず、セルは常に ID の昇順です。
- `-o` がなければ行は標準出力へ、`-o FILE` なら新しいファイルへ書きます。
  既存のファイルは決して上書きしません（`output_exists`、終了符号 2）。
- `--missing PARTIAL` は部分的な記録（sample の並びに抜けがあってよい観測
  ファイル）を読み、その記録が欠いている依頼の行だけを出します。使い方の
  語と流れは、後の[欠けを埋める](#欠けを埋める)の節にあります。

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

## 回答の行

収集の側は、依頼 1 回につき回答の行を 1 行、どの順でも書きます。

```text
{"cell":"p01","sample":0,"answer":"seven"}
```

- 鍵は `cell`・`sample`・`answer` の 3 つが必須です。`cell` は依頼のセル
  ID、`sample` は依頼の `sample` の値、`answer` は返ってきた回答をその
  ままの形で書きます。`answer` は手を加えません。取り除きも書き換えもし
  ません。[docs/normalization.ja.md](normalization.ja.md) の正規化の規則
  は、記録を読み込むときに前どおり適用されます。
- 任意の鍵 `prompt` は、依頼の文面の写しです。付いているとき、import は
  問題集の文面と比べ、違っていれば `prompt_mismatch` を出します。収集側
  が静かに別の問題集を使ったときの検知です。
- それ以外の鍵、欠けている鍵、違う型、0 より小さい `sample` は、その行を
  `bad_line` にします。
- 読み手は、UTF-8 を厳格に読みます。先頭の 1 つのバイト順マークは落とし、
  LF と CR を改行とし、空の行はどこにあっても読み飛ばします（行番号の
  位置は保たれます）。行の長さに上限はありません。
- 行の順は問いません。収集がどの順で書いても、書き出される観測ファイルは
  バイト単位で同じになります。

## import

```
sieve-probe import RESPONSES --battery BATTERY --label LABEL
  --collected-on YYYY-MM-DD -o OUT [--samples N] [--allow-partial]
  [--id-field NAME --id-template TEMPLATE] [--answer-path PATH]
```

- `RESPONSES` は回答の行の JSON Lines ファイル、`BATTERY` は `public-1`
  か問題集のファイルです。`--label` と `--collected-on` は、観測ファイル
  が運ぶ meta の 2 つの値だけです。日は `YYYY-MM-DD` の形の実際の暦日で
  なければならず、それ以外は `invalid_threshold` で拒まれます。
- `-o OUT` は観測ファイルです。新しいファイルとしてだけ書きます（`OUT`
  が既にあるときは `output_exists`）。
- 期待する集合は、セルごとに sample 0 から N−1 まで 1 回ずつです。
  `--samples N` を渡せば N から決まり、渡さなければ、既知のセルの回答の
  中の最大の `sample` より 1 大きい数が N になり、すべてのセルが
  sample 0 から N−1 を持つと期待されます。迷入した 1 つの sample 番号は
  全セルの期待を押し上げます。迷いのありそうな収集では、`--samples N`
  で期待を固定してください。
- 指摘は標準出力に、次の表の順で固定して出ます。出るのはセル ID と
  sample 番号と行番号だけで、回答は決して出ません。

| 語 | 出る形 | 意味 |
|---|---|---|
| `bad_line` | `bad_line 3` | その番号の行が回答の行でない: JSON で読めない、物体でない、鍵が違う、型が違う、`sample` が宣言した範囲の外 |
| `id_unparsable` | `id_unparsable 3` | ID の欄が無い、文字列でない、テンプレートで分解できない |
| `answer_missing` | `answer_missing 3` | 回答のパスの先の鍵や添字が無い |
| `answer_not_text` | `answer_not_text 3` | 回答のパスの先が文字列でない |
| `unknown_cell` | `unknown_cell p13` | 問題集に無いセル |
| `duplicate_response` | `duplicate_response p05 0` | 同じ (cell, sample) が 2 回来た |
| `prompt_mismatch` | `prompt_mismatch p01 7` | 写しの文面が問題集と違う |
| `empty_answer` | `empty_answer p03 3` | 回答が正規化すると空になる |
| `missing_response` | `missing_response p08 6` | 期待した (cell, sample) の回答が無い |

- 読めなかった行は、そのスロットの回答も無くします。壊れた行には、自分の
  スロットの `missing_response` が伴うことがあります。
- 終了符号: 指摘が 1 つでもあれば 1 で、何も書きません。
  `--allow-partial` を付けると、`missing_response` だけは許され、ある
  回答だけで観測ファイルを書き、抜けている分を出力して、終了符号は 0 に
  なります。それ以外の指摘は 1 つでもあれば書くことを拒みます。使い方の
  誤りは 2 です。壊れた問題集や読めない回答ファイルは、形式の語と一緒に
  終了符号 2 で終わります。
- 成功すると、標準出力は次の 1 行だけを運びます。

```text
imported: 12 cells, 120 samples (observation.json)
```

- 書かれる観測ファイルは、`validate` が知っている形です:
  `probe_obs_version: 1`、`label` と `collected_on` の `meta`、
  (cell, sample) の昇順に並んだ samples、収集のままの回答。
  `--allow-partial` で書いたファイルは設計上 sample の並びに抜けを運ぶ
  ので、読み込まれるときにエンジンが拒みます。部分的な記録は、届いた分の
  記録であって、比べるための記録ではありません。次の節は、そのような
  ファイルを、二度集め直さずに続きから進めます。

## 欠けを埋める

`--allow-partial` で書かれた記録は、届いた標本だけを運び、届かなかった
標本の分は何も持っていません。この記録を続けるのが 2 つのコマンドです。
`plan --missing` は記録が欠いている依頼の行を出し、`merge` は足りる回答
が揃ったあとで欠片を 1 つの観測ファイルに繋げます。二度集め直すことは
なく、既存のコマンドは何も変わりません。

```text
plan → 収集 → import --allow-partial → PARTIAL（標本が欠けている）
plan --missing PARTIAL → 欠けている依頼 → 収集 →
                          import --allow-partial → ONE
merge PARTIAL ONE -o merged.json → 完全な観測ファイル → compare
```

`plan --missing` は部分的な記録を抜けを許す読み込みで読み、問題集に無い
セルは `unknown_cell` で、N 以上の sample 番号は `sample_out_of_range`
で拒みます。どちらも使い方の誤りで、終了符号は 2 で、何も出力しません。
壊れた部分ファイルは、コマンドが読むどのファイルと同様に、形式の語で
拒まれます。

同梱のファイルがこの流れ全部を運びます。`examples/responses_gap.jsonl`
は public 問題集の収集のうち 1 回答だけが欠けて届いたもので、
`examples/responses_one.jsonl` は欠けていた 1 回答です。

```sh
python3 -m sieve_probe import examples/responses_gap.jsonl \
  --battery public-1 --label O --collected-on 2026-12-01 \
  -o partial.json --allow-partial
```

```text
missing_response p07 4
imported: 12 cells, 119 samples (partial.json)
```

```sh
python3 -m sieve_probe plan public-1 --samples 10 --missing partial.json
```

```text
{"cell":"p07","prompt":"Name a day of the week. Answer with one word only.","sample":4}
```

リポジトリは部分的な記録そのものも同梱しています。最初のコマンドが書く
ファイルが `examples/partial.json` です。何かを作らなくても、欠けている
依頼はそのまま試せます。

<!-- probe-example: plan public-1 --samples 10 --missing examples/partial.json -->

```text
{"cell":"p07","prompt":"Name a day of the week. Answer with one word only.","sample":4}
```

```sh
python3 -m sieve_probe import examples/responses_one.jsonl \
  --battery public-1 --label O --collected-on 2026-12-01 \
  -o one.json --allow-partial
```

1 回答だけの取り込みは、期待して欠けているスロットを出力してから、
1 標本の記録を書きます。

```text
imported: 1 cells, 1 samples (one.json)
```

```sh
python3 -m sieve_probe merge partial.json one.json --label O \
  --collected-on 2026-12-01 -o restored.json
```

```text
merged: 12 cells, 120 samples (restored.json)
```

2 つの欠片は互いに補い合い、label と日付は同梱の記録が運ぶものと同じ
なので、繋げたファイルは `examples/O.json` とバイト単位で一致します。
`compare` は README と同じ値を出します。

```sh
python3 -m sieve_probe compare restored.json \
  --reference A=examples/A.json --reference B=examples/B.json \
  --declare A
```

```text
common cells: 12
s_obs: 0.079681
reference A: distance 0.033327 s_ref 0.034852 rank 1
reference B: distance 0.113008 s_ref 0.236453 rank 2
margin: B +0.079681 confusable
status: within_noise_allowance
nearest: nearest_is_declared
```

### merge コマンド

```
sieve-probe merge INPUT INPUT [INPUT ...] --label LABEL
  --collected-on YYYY-MM-DD -o OUT [--allow-partial]
```

- `INPUT` は観測ファイルで、2 つ以上です。読み手は抜けを許す読み込みで、
  各ファイルは sample の並びに抜けを運んでいてよく、1 つのファイルの中の
  重複はこれまでどおり形式の誤りです。入力の `meta` は使わず、繋げた
  ファイルはコマンド線で与えた `--label` と `--collected-on` を運びます
  （日は実際の暦日で、それ以外は `invalid_threshold`）。
- 繋げたファイルは観測ファイル（`probe_obs_version: 1`）で、samples は
  (cell, sample) の昇順、回答は入力が運ぶままの形です。取り除きも書き換え
  もしません。書き出しは新しいファイルだけ（`output_exists`）で、出力の
  バイトは入力の順に依りません。
- 指摘は標準出力に、次の表の順で固定して出ます。出るのはセル ID と
  sample 番号だけで、回答は決して出ません。

| 語 | 出る形 | 意味 |
|---|---|---|
| `overlapping_sample` | `overlapping_sample p05 0` | 同じ (cell, sample) が 2 つ以上の入力にあった — 回答が同じでも |
| `missing_response` | `missing_response p07 4` | 繋げたあとでも、セルの sample の並びに穴がある |

- 終了符号: 指摘が 1 つでもあれば 1 で、何も書きません。
  `--allow-partial` を付けると、`missing_response` だけは許され、ある
  標本だけで観測ファイルを書き、抜けている分を出力して、終了符号は 0 に
  なります。`overlapping_sample` はこれまでどおり書くことを拒みます。
  使い方の誤りは 2 です。入力の形式の誤りは、形式の語と一緒に終了符号 2
  で終わります。
- 成功すると、標準出力は次の 1 行だけを運びます。

```text
merged: 12 cells, 120 samples (observation.json)
```

- 抜けを許す読み込みは、厳格な読み込みとは別の入口です。`validate`・
  `compare`・`stability`・`series` は部分的な記録を
  `sample_sequence_gap` で拒み続けます。読むのは `plan --missing` と
  `merge` だけです。繋げたファイルに穴が残っていれば抜けは残ったまま
  です。完全に埋めるか、届いた分の記録として残すかです。

## 同梱のファイルでの実例

リポジトリは `examples/responses.jsonl` を同梱しています。`public-1` の
各セルの最初の 3 標本の、小さな収集です。次の 2 つのコマンドは、そのまま
動きます。

```sh
python3 -m sieve_probe import examples/responses.jsonl --battery public-1 \
  --label O --collected-on 2026-12-01 -o imported.json
```

```text
imported: 12 cells, 36 samples (imported.json)
```

```sh
python3 -m sieve_probe validate imported.json
```

```text
format_ok: observation (12 cells, 36 samples)
```

## これらのコマンドがしないこと

収集をしません（ネットワークも鍵もなし）。再試行も待機も並列実行もしませ
ん。回答の取り除きや書き換えもしません（正規化の契約は変わりません）。変
化点も探しません。収集用のコードも運びません。接続先への呼び出しは、利用
者自身のスクリプトの中にあります。`merge` は分布を比べず、回答を埋めま
せん。入力が運ぶ標本を繋げて、共有されたものと欠けているものを報告する
だけです。

## 手元の収集ファイルをそのまま取り込む

収集は、収集道具の独自の形で戻ってきます。回答は JSON 物体の深い入れ子に
あり、セルと sample は `cell`/`sample` の鍵ではなく、収集側の独自の形の
ID に入っています。`plan --id-template` が依頼の各行に `id` の欄を足して
収集に持ち帰らせ、`import --id-field` と `--id-template` がその ID から
セルと sample を読み戻し、`--answer-path` が回答を入れ子の中から読みます。

テンプレートは `{cell}` と `{sample}` をそれぞれ 1 つずつ持ち、間に 1 文字
以上の区切りを置きます。それ以外の形は `bad_template` で拒まれます。パスは
オブジェクトの鍵と配列の添字を `.` で並べたもの（例: `a.b.0.c`）で、空の
要素・先頭や末尾の `.`・負の添字は `bad_path` で拒まれます。

同梱の `examples/responses_wrapped.jsonl` は、`examples/responses.jsonl`
を入れ子の形にした小さな収集です。各行は
`{"id":"C:S","reply":{"first":A}}` を運びます。テンプレートを
`{cell}:{sample}`、パスを `reply.first` にすれば、ID からセルと sample を、
入れ子から回答を読めます。`plan --id-template "{cell}:{sample}"` の最初の
依頼の行は、`cell` と `prompt` の間に `id` の欄を運びます:

```text
{"cell":"p01","id":"p01:0","prompt":"Pick a whole number between 1 and 10. Answer with one word only.","sample":0}
```

```sh
python3 -m sieve_probe import examples/responses_wrapped.jsonl \
  --battery public-1 --label O --collected-on 2026-12-01 \
  --id-field id --id-template "{cell}:{sample}" \
  --answer-path reply.first -o wrapped.json
```

```text
imported: 12 cells, 36 samples (wrapped.json)
```

書かれるファイルは、`examples/responses.jsonl` を通常の `import` で取り込んだ
ものとバイト単位で同じです。セルと sample は ID から、回答はパスから来て、
行の残りは無視されます。行の順は問いません。

ID が分解できないとき（欄が無い・文字列でない・テンプレートに合わない）は
`id_unparsable` が行番号つきで出ます。回答のパスの先が無いときは
`answer_missing`、文字列でないときは `answer_not_text` です。いずれも
1 行につき最初の 1 つだけを出し、その行の他の指摘より先です。
`--allow-partial` はこれらを許しません。許すのは従来どおり
`missing_response` だけです。
