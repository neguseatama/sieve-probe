# Sieve Probe v0.6.0

English | [日本語](https://github.com/neguseatama/sieve-probe/blob/main/README.ja.md)

Check whether an AI model endpoint answers like the model it is declared to be.

When you call a large language model (LLM) through an API, a relay service or a gateway, the model behind the endpoint can differ from the one you expect: another provider, another version, another setting. The idea behind Sieve Probe is that models and settings differ in how often they give each answer to the same simple question. You collect one-word answers to the same questions from your endpoint and from references you trust, and the tool prints how close the two distributions are, whether the two best references can be told apart inside the noise, how steady one recording is on its own, and how the numbers move from recording to recording — all as reproducible numbers and closed words.

The tool collects nothing: no network access, no keys, no dependencies beyond the standard library (Python 3.10 or later). It does not name the model behind an endpoint; it measures closeness, and the reading of the numbers is yours.

## The five steps

1. Print the bundled public battery: `sieve-probe battery` (twelve one-word
   prompts, battery `public-1`).
2. Plan the collection: `sieve-probe plan public-1 --samples 10` prints one
   request line per sample — this prompt, this cell, this many times.
3. Collect one answer per request line with your own means. The tool never
   collects anything.
4. Turn the answers into an observation file:
   `sieve-probe import responses.jsonl --battery public-1 --label NAME
   --collected-on YYYY-MM-DD -o observation.json`.
5. Compare and read: `sieve-probe compare OBS --reference NAME=FILE
   --declare NAME`. The distances, the noise values, the ranks, the margin
   and the status words carry the same meaning as before. Two more numbers help read the distance: `coverage` counts the observation answers a reference never shows, and `series --gaps` tracks the allowance slack from recording to recording. A collection that comes back in its own shape — answers nested deep, ids in their own form — can be imported as is, with the cell and the sample read back from an id field and the answer read from a dotted path.

## The collection, as two files

`plan` and `import` join the two ends of a collection with two JSON Lines
files. `plan` writes the request lines; your collection script sends the
prompt of each line and writes one response line per answer; `import`
checks the responses against the battery and writes the observation file.
If a collection came back short, the same two commands fill the rest in:
`plan --missing` prints the request lines the partial recording lacks, so
only the absent part is collected, and `merge` joins the pieces into one
complete observation file. Which API to call, how often, and with which
retries stay on your side — the commands fix only the file formats and
the checks between them.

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

A response line repeats the `cell` and the `sample` of its request and
carries the `answer` exactly as it came back; echoing the `prompt` is
optional and lets the import detect a collection that used another
battery. With the shipped `examples/responses.jsonl`, a small collection
of the first three samples of every cell:

```sh
python3 -m sieve_probe import examples/responses.jsonl --battery public-1 \
  --label O --collected-on 2026-12-01 -o imported.json
```

```text
imported: 12 cells, 36 samples (imported.json)
```

The response lines can arrive in any order, a broken line, a duplicate, an
unknown cell, a wrong prompt or an empty answer is reported as one closed
word, and nothing is written unless the collection is complete or
`--allow-partial` is given. The line formats, the two orders (`cell` and
`round`) and the finding words are documented in
[docs/collecting.md](docs/collecting.md); `compare` reads the written file
like any other observation, as the examples below show.

## Commands

- `sieve-probe battery [--format text|json]` — print the bundled battery,
  so answers can be collected against it. The battery is a starting point,
  not a claimed-best set; new questions arrive with a version bump.
- `sieve-probe plan BATTERY --samples N [--missing PARTIAL]
  [--order cell|round] [--id-template TEMPLATE] [-o FILE]` — print one
  request line per sample of the battery (JSON Lines: `cell`, `prompt`,
  `sample`; with `--id-template`, an `id` column between `cell` and
  `prompt`). `--order cell` goes cell by cell, `--order round` spreads
  the samples of a moment over the cells. With `--missing PARTIAL` only
  the lines a partial recording lacks are printed. With `-o` the lines
  go to a new file; an existing file is refused (`output_exists`).
- `sieve-probe import RESPONSES --battery BATTERY --label LABEL
  --collected-on YYYY-MM-DD -o OUT [--samples N] [--allow-partial]
  [--id-field NAME --id-template TEMPLATE] [--answer-path PATH]` —
  check the collected response lines against the battery and write the
  observation file. The findings are closed words (`bad_line`,
  `unknown_cell`, `duplicate_response`, `prompt_mismatch`,
  `empty_answer`, `missing_response`, and, with the id and path
  options, `id_unparsable`, `answer_missing`, `answer_not_text`); with
  any finding nothing is written, with `--allow-partial` only missing
  responses are forgiven.
- `sieve-probe merge INPUT INPUT [INPUT ...] --label LABEL
  --collected-on YYYY-MM-DD -o OUT [--allow-partial]` — join two or more
  observation files (each may carry gaps) into one observation file: the
  samples sorted by (cell, sample), the answers exactly as the inputs
  carry them, the meta from the options, and bytes that do not depend on
  the input order. The findings are two closed words (`overlapping_sample`,
  `missing_response`); with any finding nothing is written, with
  `--allow-partial` only the missing samples are forgiven.
- `sieve-probe validate FILE [--lint] [--against BATTERY]
  [--format text|json]` — check an observation or battery file; a format
  problem is reported as exactly one closed reason word. `--lint` compares
  the prompts of a battery; `--against` compares the cell ids of a
  recording with a battery.
- `sieve-probe compare OBS --reference NAME=FILE [--reference ...]
  --declare NAME [--min-samples N] [--min-cells N] [--top N]
  [--format text|json]` — the comparison on the shared cells, with the
  margin and, on `--top N`, the cells that move the distance the most.
- `sieve-probe stability FILE [--min-samples N] [--min-cells N] [--top N]
  [--format text|json]` — the noise of one recording, without references.
- `sieve-probe series OBS [OBS ...] --reference NAME=FILE [--reference ...]
  --declare NAME [--min-samples N] [--min-cells N] [--format text|json]
  [--gaps]` — several recordings as one compare row each, in the order
  they are given. `--gaps` appends the allowance slack (`room`) and its
  row-to-row change (`room_change`) to every row.
- `sieve-probe coverage OBS --reference NAME=FILE [--reference ...]
  [--format text|json]` — count, per reference, the observation samples
  whose answer never appears in the reference on the shared cells. The
  output carries cell ids, sample counts and shares only; no answer
  string is ever printed, and the exit code is 0 unless the input is
  wrong.
- `sieve-probe --version`.

## The examples used below

Every output shown below is the real output of the command, run on the
recordings in [examples/](examples): `A.json` and `B.json` are two
reference recordings, `O.json` follows `A` in the first six cells and a
second pattern in the last six, `battery.json` is a byte-for-byte copy
of the bundled battery `public-1`, `responses.jsonl` is a small
collection of the first three samples of every cell, and the gap-filling
flow of [docs/collecting.md](docs/collecting.md) runs on
`responses_gap.jsonl`, `responses_one.jsonl` and the partial recording
`partial.json` (one sample short, by design). The files ship with
the repository and with the source distribution, so the commands can be
replayed as they are.

## The distance and the noise

- The distance is the Jensen-Shannon divergence (base 2, values from 0 to
  1, no square root), computed per cell and averaged over the shared cells.
- The shared cells are the cells present in the observation and in every
  reference whose total number of samples reaches `--min-samples` (default
  20). Fewer than `--min-cells` (default 8) shared cells gives the status
  `too_few_samples` and exit code 2.
- The noise of one recording splits every cell into even-index and
  odd-index samples, measures the distance between the two halves, and
  averages it over the shared cells (`s_obs` for the observation, `s_ref`
  for a reference).
- The allowance: the distance to the declared reference is compared with
  `s_obs + s_ref`. Within it, the status is `within_noise_allowance`;
  above it, `beyond_noise_allowance`. The thresholds are fixed by design
  and every number is printed, so the reading stays yours.
- The nearest reference is the one with the smallest distance; distances
  within 0.000000001 of each other share a rank. The declared reference
  inside that nearest group gives the status `nearest_is_declared`,
  otherwise `nearest_is_other`.

## The margin and the top cells

With two or more references, `compare` prints one margin line before the
`status` and `nearest` lines. The declared reference is `D` and the
nearest other reference is `N`. `m` is the distance of `N` minus the
distance of `D`; `n` is `s_obs` plus the noise of `D` (the same quantity
the allowance uses). `m > n` prints `declared_separated`, `m < -n` prints
`other_separated`, everything else — including the exact boundaries —
prints `confusable`. The margin word never changes the status or the exit
code. The reading rules are in
[docs/reading.md](docs/reading.md).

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

`--top N` lists the cells with the largest distance to the declared
reference (equal distances in ascending cell id order). Per cell it prints
the distance, the `contribution` (the cell's share of the average
distance; all contributions add up to that distance), the parity noise of
the cell in the observation (`noise_obs`) and in the declared reference
(`noise_ref`). A large distance with small noises points at a cell where
the recording really moves away; a large `noise_obs` points at a cell
where the recording wobbles by itself.

Declaring the other reference prints the negative margin and the other
nearest word:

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

## validate --lint and validate --against

`validate FILE --lint` compares the prompts of a battery. Every prompt is
normalized (Unicode NFKC, casefold, whitespace runs to one space, both
ends stripped) and turned into the set of its length-3 fragments; two
prompts are `duplicate_prompt` when the normalized forms are equal, and
`similar_prompt` with the exact Jaccard coefficient when they are not
equal and the coefficient reaches four fifths. The findings are sorted by
cell id.

<!-- probe-example: validate examples/battery.json --lint -->

```text
format_ok: battery (12 cells)
```

`validate OBS --against BATTERY` compares cell ids only:
`cell_not_in_battery` for cells of the recording that the battery does not
know, `battery_cell_not_observed` for battery cells the recording never
touched. `BATTERY` is the bundled name `public-1` or a battery file. With
`--format json` the same findings come as JSON:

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

`stability FILE` measures one recording alone, without references. It
prints the number of target cells and their average parity noise
(`noise`), and per cell the `noise`, the `mode_share` (the share of the
most frequent answer; the empty value counts as one answer) and `distinct`
(the number of different answers). The target cells are the cells with at
least `--min-samples` samples (default 10); fewer than `--min-cells`
(default 8) of them gives the status `too_few_samples` and exit code 2.
There is no judgment word beyond the status: the thresholds are fixed and
every number is printed, so the reading stays yours.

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

`series OBS [OBS ...]` prints one row per recording, in the order the
recordings are given on the command line — it does not sort by date and it
does not look for change points. Every row carries the same numbers a
standalone `compare` prints for that recording, including the margin; a
recording below the thresholds prints only its status word. The exit code
is 0 when every row sits within the allowance with the declared reference
nearest, 1 when any row does not, and 2 when any row has too few samples
or an input is broken.

<!-- probe-example: series examples/O.json examples/A.json --reference A=examples/A.json --reference B=examples/B.json --declare A -->

```text
row 1 O.json label=O collected_on=2026-12-01 common_cells 12 s_obs 0.079681 distance 0.033327 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.079681 confusable
row 2 A.json label=A collected_on=2026-12-01 common_cells 12 s_obs 0.034852 distance 0.000000 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.191165 declared_separated
```

Row 2 shows the case where the declared reference separates: recording `A`
sits exactly on reference `A`, and the distance to `B` (0.191165) is larger
than the noise (0.069703), so the margin word is `declared_separated`.

`--gaps` appends two numbers to every row: `room`, the allowance slack
(`s_obs + s_ref − distance`, so a negative value means the distance sits
outside the allowance), and `room_change`, the difference from the
previous row's `room`. A `too_few_samples` row carries `none` for both,
and the row after it carries `none` for `room_change` as well.

<!-- probe-example: series examples/O.json examples/A.json --reference A=examples/A.json --reference B=examples/B.json --declare A --gaps -->

```text
row 1 O.json label=O collected_on=2026-12-01 common_cells 12 s_obs 0.079681 distance 0.033327 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.079681 confusable room +0.081206 room_change none
row 2 A.json label=A collected_on=2026-12-01 common_cells 12 s_obs 0.034852 distance 0.000000 s_ref 0.034852 status within_noise_allowance nearest nearest_is_declared margin +0.191165 declared_separated room +0.069703 room_change -0.011503
```

## coverage

`coverage OBS --reference NAME=FILE [...]` counts, per reference, the
observation samples whose answer never appears in the reference on the
shared cells (the cells present in both, with no sample-count filter). It
separates the two reasons a distance can be large: a different shape, or
an answer the reference never shows. The output carries cell ids, sample
counts and shares only; no answer string is ever printed, and no judgment
word is added — the exit code is 0 unless the input is wrong.

<!-- probe-example: coverage examples/O.json --reference A=examples/A.json --reference B=examples/B.json -->

```text
reference A: cells 12 samples 120 unseen_samples 0 unseen_share 0.000000
reference B: cells 12 samples 120 unseen_samples 0 unseen_share 0.000000
```

A reference with no shared cells prints `none` for the three numeric
columns. A cell whose observation carries answers the reference does not
is listed with its unseen count, its sample count and its share.

## Exit codes

- `0` — the observation sits within the allowance and the declared
  reference is nearest (`series`: every row); `import` and `merge`: the
  file was written; `coverage`: always, unless the input is wrong.
- `1` — any other observation result (`beyond_noise_allowance` or
  `nearest_is_other`; `stability` never returns it); `import` and
  `merge`: findings denied the writing.
- `2` — a usage error, a format error, or `too_few_samples`.

The margin word and the findings of `--lint` and `--against` do not change
these codes. The findings of `import` and `merge` do: they deny the
writing with exit code 1, or forgive the missing ones with
`--allow-partial`.

## Closed words

Status words: `within_noise_allowance`, `beyond_noise_allowance`,
`nearest_is_declared`, `nearest_is_other`, `too_few_samples`, `measured`.

Margin words: `declared_separated`, `confusable`, `other_separated`.

Reason words (a format problem is reported as exactly one of these):
`unreadable_file`, `not_json`, `not_object`, `probe_version_mismatch`,
`unknown_top_key`, `missing_top_key`, `meta_not_object`, `unknown_meta_key`,
`meta_value_not_string`, `samples_not_list`, `sample_entry_not_object`,
`unknown_sample_key`, `cell_not_string`, `answer_not_string`,
`sample_not_integer`, `sample_sequence_gap`, `sample_sequence_duplicate`,
`cells_not_list`, `cell_entry_not_object`, `unknown_cell_key`,
`cell_id_not_string`, `prompt_not_string`, `duplicate_cell_id`.

Finding words (`--lint` and `--against`): `duplicate_prompt`,
`similar_prompt`, `cell_not_in_battery`, `battery_cell_not_observed`.

Import findings, printed in this order: `bad_line`, `id_unparsable`,
`answer_missing`, `answer_not_text`, `unknown_cell`,
`duplicate_response`, `prompt_mismatch`, `empty_answer`,
`missing_response`.

Merge findings, printed in this order: `overlapping_sample`, then the
import word `missing_response` for the holes the merged sequences still
hold.

Usage words: `missing_reference`, `duplicate_reference_name`,
`invalid_reference_spec`, `declared_not_in_references`,
`invalid_threshold`, `lint_needs_battery`, `against_needs_observation`,
`sample_out_of_range`, `bad_template`, `bad_path`,
`id_template_required`, `id_field_required`, `output_exists`.

## The shape of an observation file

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

- The three `meta` keys are optional strings; no other `meta` key is
  accepted. `series` reads `label` and `collected_on` for its rows and
  never prints `setting`. The `import` command writes this shape with
  the `meta` holding the `label` and the `collected_on` it was given,
  and the samples sorted by (cell, sample).
- `sample` numbers run from 0 upward within a cell, without gaps or
  duplicates — this is the shape every command of the engine reads. A
  recording written with `import --allow-partial` carries gaps by
  design; `plan --missing` and `merge` are the two commands that read
  such a file, and everything else keeps refusing it with
  `sample_sequence_gap`.
- `answer` is a string. Answers are normalized before counting: Unicode
  NFKC, lower case, then the closed sets of whitespace and punctuation are
  stripped at both ends only. The rules and the examples are in
  [docs/normalization.md](docs/normalization.md). An answer that normalizes
  to nothing counts as one single empty value; `import` reports such an
  answer as `empty_answer` instead of writing it.

## The JSON outputs

`compare` prints `"probe_version": 1`, the inputs with their base file
names and `sha256`, the number of shared cells, `s_obs`, per reference the
`distance`, `s_ref` and `rank`, the distance of every shared cell together
with its `noise_obs` and its `noise_ref` per reference, the `margin`
object (when there are two or more references) and, on `--top N`, the
`top_cells` array. `validate`, `stability`, `series` and `coverage` print
documents of the same family, with their findings, per-cell values and
rows. The numbers carry six decimals. Answer strings are never part of
any output.

## Determinism

The engine computes with exact fractions and a fixed-point logarithm; no
floating point is involved in a distance. Identical inputs give
byte-identical outputs on every operating system. Rounding to six decimals
happens once, right before the output (round half up).

## Development

```
python3 -m unittest discover -s tests
```

## License

MIT License. See [LICENSE](https://github.com/neguseatama/sieve-probe/blob/main/LICENSE).

Copyright (c) 2026 Kai IWASAKI
