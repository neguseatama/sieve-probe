# Collecting answers with plan and import

Sieve Probe never collects anything itself: no network, no keys, no
dependencies. The collection commands are the paperwork around your own
collection. `plan` turns a battery into one request line per sample, your
collection script sends each prompt and writes one response line per
answer, and `import` checks the responses and writes the observation file
that `compare`, `stability` and `series` read. When a collection came
back short, `plan --missing` reads the partial recording and prints the
requests that are absent, and `merge` joins the pieces into one complete
observation file. The whole bridge is two JSON Lines files:

```text
plan  →  requests.jsonl  →  your collection  →  responses.jsonl  →  import
                                                                     ↓
                                                    observation file → compare
```

Which endpoint to call, with which client, how often, and with which
retries stays entirely on your side. The two commands below only fix the
file formats and the checks between them.

## The request lines

```
sieve-probe plan BATTERY --samples N [--missing PARTIAL]
  [--order cell|round] [--id-template TEMPLATE] [-o FILE]
```

- `BATTERY` is the bundled name `public-1` or a battery file (the same
  shape `validate` reads). A broken battery is refused with exactly one
  of the format words `validate` uses.
- `--samples N` is the number of samples per cell. A count below one is
  refused with `invalid_threshold`.
- Every request line is one JSON object with the keys `cell`, `prompt`
  and `sample` in ascending order, compact separators and no ASCII
  escaping. `sample` starts at 0. The output is UTF-8 with line feeds.
  With `--id-template`, each line carries an `id` column between `cell`
  and `prompt`.
- `--order cell` (the default) asks every sample of one cell before the
  next cell. `--order round` asks sample 0 of every cell first, then
  sample 1 of every cell, and so on. Choose `round` when the answers
  could drift while the collection runs: it spreads that drift evenly
  over the cells instead of piling it onto the last cells. Neither order
  uses a random source, and the cells are always in ascending id order.
- Without `-o` the lines go to the standard output; with `-o FILE` they
  go to a new file. An existing file is never overwritten
  (`output_exists`, exit code 2).
- `--missing PARTIAL` reads a partial recording (an observation file
  that may carry sample sequence gaps) and prints only the request lines
  the recording lacks; the usage words and the flow are in
  [Filling the gap](#filling-the-gap) below.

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

## The response lines

Your collection writes one response line per request, in any order:

```text
{"cell":"p01","sample":0,"answer":"seven"}
```

- The keys `cell`, `sample` and `answer` are required: `cell` is the cell
  id of the request, `sample` is its `sample` value, and `answer` is the
  answer exactly as it came back. `answer` stays raw — the import never
  trims or rewrites it, and the normalization rules of
  [docs/normalization.md](normalization.md) apply when a recording is
  loaded, as they always have.
- The optional key `prompt` echoes the prompt of the request. When it is
  present, the import compares it with the battery text and reports
  `prompt_mismatch` when the two differ — the detection for a collection
  that quietly used another battery.
- Any other key, a missing key, a wrong type, or a `sample` below 0 makes
  the line a `bad_line`.
- The reader takes strict UTF-8 with one leading byte-order mark, line
  feeds and carriage returns, and empty lines wherever they sit (they
  keep their positions for line numbers). There is no line length limit.
- The order of the lines does not matter: the imported observation file
  is byte-identical whatever order the collection wrote.

## The import

```
sieve-probe import RESPONSES --battery BATTERY --label LABEL
  --collected-on YYYY-MM-DD -o OUT [--samples N] [--allow-partial]
  [--id-field NAME --id-template TEMPLATE] [--answer-path PATH]
```

- `RESPONSES` is the JSON Lines file of the response lines; `BATTERY` is
  `public-1` or a battery file. `--label` and `--collected-on` are the
  only two meta values the observation file carries; the date must be a
  real calendar day written `YYYY-MM-DD`, and anything else is refused
  with `invalid_threshold`.
- `-o OUT` is the observation file. It is written only as a new file
  (`output_exists` when `OUT` already exists).
- The expected set is one response per cell for the samples 0 to N−1.
  With `--samples N` the set comes from N; without it, N is one more
  than the largest `sample` among the responses of known cells, so every
  cell is expected to hold the samples 0 to N−1. One stray sample number
  raises that expectation for every cell — pin the expectation with
  `--samples N` when the collection could carry a stray.
- The findings print to the standard output, in this fixed order, and
  carry only cell ids, sample numbers and line numbers — never an
  answer:

| Word | Printed as | Meaning |
|---|---|---|
| `bad_line` | `bad_line 3` | the line at that number is not a response line: not JSON, not an object, wrong keys, wrong types, or a `sample` outside the declared range |
| `id_unparsable` | `id_unparsable 3` | the id field is absent, not a string, or does not match the template |
| `answer_missing` | `answer_missing 3` | the answer path points at a key or index that is not there |
| `answer_not_text` | `answer_not_text 3` | the answer path points at a value that is not a string |
| `unknown_cell` | `unknown_cell p13` | the cell is not in the battery |
| `duplicate_response` | `duplicate_response p05 0` | the same (cell, sample) arrived twice |
| `prompt_mismatch` | `prompt_mismatch p01 7` | the echoed prompt differs from the battery text |
| `empty_answer` | `empty_answer p03 3` | the answer normalizes to nothing |
| `missing_response` | `missing_response p08 6` | the expected (cell, sample) has no response |

- A line that cannot be read also leaves its expected slot without a
  response, so a broken line can come with the `missing_response` of its
  own slot.
- Exit codes: with any finding the exit code is 1 and nothing is
  written. With `--allow-partial`, `missing_response` alone is forgiven:
  the file is written with the responses that are there, the missing
  ones are printed, and the exit code is 0 — any other finding still
  refuses the writing. Usage errors exit 2. A broken battery or an
  unreadable responses file exits 2 with its format word.
- On success the standard output carries one line and nothing else:

```text
imported: 12 cells, 120 samples (observation.json)
```

- The written observation file has the shape `validate` knows:
  `probe_obs_version: 1`, the `meta` with `label` and `collected_on`,
  and the samples sorted by (cell, sample), with the answers exactly as
  collected. A file written with `--allow-partial` carries sample
  sequence gaps by design, and the engine refuses it when it is loaded —
  a partial recording is a record of what arrived, not a recording to
  compare. The next section continues such a file without collecting
  anything twice.

## Filling the gap

A recording written with `--allow-partial` carries the samples that
arrived and nothing for the ones that did not. Two commands continue it:
`plan --missing` prints the request lines the recording lacks, and
`merge` joins the pieces into one observation file once the missing
answers are in. Nothing is collected twice, and no existing command
changes:

```text
plan → collection → import --allow-partial → PARTIAL (samples missing)
plan --missing PARTIAL → the absent requests → collection →
                          import --allow-partial → ONE
merge PARTIAL ONE -o merged.json → complete observation → compare
```

`plan --missing` reads the partial recording with the gap-allowing
reader and refuses a cell the battery does not know with `unknown_cell`,
or a sample number at or above N with `sample_out_of_range` — both are
usage errors with exit code 2 and nothing printed. A broken partial
file is refused with its format word, like every file the commands read.

The shipped files carry the whole flow. `examples/responses_gap.jsonl`
is a collection of the public battery that came back one answer short,
and `examples/responses_one.jsonl` is the answer that was missing:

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

The repository ships the partial recording itself —
`examples/partial.json` is the file the first command writes — so the
missing request can be replayed without building anything:

<!-- probe-example: plan public-1 --samples 10 --missing examples/partial.json -->

```text
{"cell":"p07","prompt":"Name a day of the week. Answer with one word only.","sample":4}
```

```sh
python3 -m sieve_probe import examples/responses_one.jsonl \
  --battery public-1 --label O --collected-on 2026-12-01 \
  -o one.json --allow-partial
```

The import of the single answer prints the slots it expects and lacks,
then writes the one-sample recording:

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

The two pieces complement each other, the label and the date match the
ones the shipped recordings carry, and the merged file comes out
byte-identical to `examples/O.json` — so `compare` prints exactly the
values of the README:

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

### The merge command

```
sieve-probe merge INPUT INPUT [INPUT ...] --label LABEL
  --collected-on YYYY-MM-DD -o OUT [--allow-partial]
```

- `INPUT` are observation files, two or more. They are read with the
  gap-allowing reader: each may carry sample sequence gaps, and a
  duplicate sample inside one file stays a format error. The `meta` of
  the inputs is ignored — the merged file carries the `--label` and the
  `--collected-on` given on the command line (a real calendar day,
  `invalid_threshold` otherwise).
- The merged file is an observation file (`probe_obs_version: 1`) with
  the samples sorted by (cell, sample) and the answers exactly as the
  inputs carry them. Nothing is trimmed or rewritten. It is written only
  as a new file (`output_exists`), and its bytes do not depend on the
  order of the inputs.
- The findings print to the standard output, in this fixed order, and
  carry only cell ids and sample numbers — never an answer:

| Word | Printed as | Meaning |
|---|---|---|
| `overlapping_sample` | `overlapping_sample p05 0` | the same (cell, sample) arrived in two or more inputs — even when the answers are equal |
| `missing_response` | `missing_response p07 4` | after the merge, the sample sequence of a cell still holds a hole |

- Exit codes: with any finding the exit code is 1 and nothing is
  written. With `--allow-partial`, `missing_response` alone is forgiven:
  the file is written with the samples that are there, the missing ones
  are printed, and the exit code is 0 — `overlapping_sample` still
  refuses the writing. Usage errors exit 2. A format problem in an
  input exits 2 with its format word.
- On success the standard output carries one line and nothing else:

```text
merged: 12 cells, 120 samples (observation.json)
```

- The gap-allowing reader is a separate entry from the strict one:
  `validate`, `compare`, `stability` and `series` keep refusing a
  partial recording with `sample_sequence_gap`. Only `plan --missing`
  and `merge` read one, and a merged file with a hole still carries
  gaps — fill it completely, or keep it as the record of what arrived.

## A worked example with the shipped files

The repository ships `examples/responses.jsonl`, a small collection of
the first three samples of every cell of `public-1`. The two commands
below run as they are:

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

## What these commands do not do

They collect nothing (no network, no keys), they do not retry or wait,
they do not run requests in parallel, they do not trim or rewrite
answers (the normalization contract is unchanged), they do not look for
change points, and they carry no collection code — the calls to your
endpoint stay in your own scripts. `merge` compares no distributions and
fills no answer in: it joins the samples the inputs carry and reports
what is shared or missing.

## Importing a collection in its own shape

A collection often comes back in its own shape: the answers sit nested
deep inside the JSON object the collection tool wrote, and the cell and
the sample are not in the `cell`/`sample` keys but in an id of the
collector's own form. `plan --id-template` adds an `id` column to each
request line so the collection can carry it back, and `import --id-field`
with `--id-template` reads the cell and the sample back from that id,
while `--answer-path` reads the answer from a dotted path into each line.

The template carries `{cell}` and `{sample}` once each, separated by at
least one character; any other shape is refused with `bad_template`. The
path is a dotted list of object keys and array indices (for example
`a.b.0.c`); an empty piece, a leading or trailing dot, or a negative
index is refused with `bad_path`.

The shipped `examples/responses_wrapped.jsonl` is the small collection
of `examples/responses.jsonl` wrapped into a nested shape: each line
carries `{"id":"C:S","reply":{"first":A}}`. With an id template of
`{cell}:{sample}` and an answer path of `reply.first`, the import reads
the cell and the sample from the id and the answer from the nested
object. The first request line of `plan --id-template "{cell}:{sample}"`
carries the id column between `cell` and `prompt`:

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

The written file is byte-identical to the one the plain import of
`examples/responses.jsonl` produces: the cell and the sample come from
the id, the answer comes from the path, and the rest of the line is
ignored. The order of the lines does not matter.

When the id cannot be parsed (the field is absent, not a string, or does
not match the template), the line is reported as `id_unparsable` with its
line number; when the answer path points at a missing key or index,
`answer_missing`; when it points at a value that is not a string,
`answer_not_text`. Each is reported once per line, before any other
finding of that line, and `--allow-partial` does not forgive them — only
`missing_response` is forgiven, as in the plain import.
