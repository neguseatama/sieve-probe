# Collecting answers with plan and import

Sieve Probe never collects anything itself: no network, no keys, no
dependencies. What version 0.3.0 adds is the paperwork around your own
collection. `plan` turns a battery into one request line per sample, your
collection script sends each prompt and writes one response line per
answer, and `import` checks the responses and writes the observation file
that `compare`, `stability` and `series` read. The whole bridge is two
JSON Lines files:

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
sieve-probe plan BATTERY --samples N [--order cell|round] [-o FILE]
```

- `BATTERY` is the bundled name `public-1` or a battery file (the same
  shape `validate` reads). A broken battery is refused with exactly one
  of the format words `validate` uses.
- `--samples N` is the number of samples per cell. A count below one is
  refused with `invalid_threshold`.
- Every request line is one JSON object with the keys `cell`, `prompt`
  and `sample` in ascending order, compact separators and no ASCII
  escaping. `sample` starts at 0. The output is UTF-8 with line feeds.
- `--order cell` (the default) asks every sample of one cell before the
  next cell. `--order round` asks sample 0 of every cell first, then
  sample 1 of every cell, and so on. Choose `round` when the answers
  could drift while the collection runs: it spreads that drift evenly
  over the cells instead of piling it onto the last cells. Neither order
  uses a random source, and the cells are always in ascending id order.
- Without `-o` the lines go to the standard output; with `-o FILE` they
  go to a new file. An existing file is never overwritten
  (`output_exists`, exit code 2).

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
  compare. Finish the collection and import the complete set.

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

## What the import does not do

It collects nothing (no network, no keys), it does not retry or wait, it
does not run requests in parallel, it does not trim or rewrite answers
(the normalization contract is unchanged), it does not look for change
points, and it carries no collection code — the calls to your endpoint
stay in your own scripts.
