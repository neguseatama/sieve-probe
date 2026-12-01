# Sieve Probe v0.1.0

English | [日本語](https://github.com/neguseatama/sieve-probe/blob/main/README.ja.md)

Check whether an AI model endpoint answers like the model it is declared to be.

When you call a large language model (LLM) through an API, a relay service or a gateway, the model behind the endpoint can differ from the one you expect: another provider, another version, another setting. The idea behind Sieve Probe is that models and settings differ in how often they give each answer to the same simple question. You collect one-word answers to the same questions from your endpoint and from references you trust, and the tool prints how close the two distributions are, together with the noise of each recording, as reproducible numbers and closed words.

The tool collects nothing: no network access, no keys, no dependencies beyond the standard library (Python 3.10 or later). It does not name the model behind an endpoint; it measures closeness, and the reading of the numbers is yours.

## The five steps

1. Print the bundled public battery: `sieve-probe battery` (twelve one-word
   prompts, battery `public-1`).
2. Collect one answer per sample with your own means. The tool never
   collects anything.
3. Record the answers as an observation file (JSON, the shape is below).
   Record the reference recordings in the same shape.
4. Compare: `sieve-probe compare OBS --reference NAME=FILE --declare NAME`.
5. Read the distances, the noise values, the ranks and the status words.
   The exit code carries the same meaning.

## Commands

- `sieve-probe battery [--format text|json]` — print the bundled battery,
  so answers can be collected against it. The battery is a starting point,
  not a claimed-best set; new questions arrive with a version bump.
- `sieve-probe validate FILE` — check an observation or battery file; a
  format problem is reported as exactly one closed reason word.
- `sieve-probe compare OBS --reference NAME=FILE [--reference ...]
  --declare NAME [--min-samples N] [--min-cells N] [--format text|json]` —
  the comparison on the shared cells.
- `sieve-probe --version`.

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

## Exit codes

- `0` — the observation sits within the allowance and the declared
  reference is nearest.
- `1` — any other observation result (`beyond_noise_allowance` or
  `nearest_is_other`).
- `2` — a usage error, a format error, or `too_few_samples`.

## Closed words

Status words: `within_noise_allowance`, `beyond_noise_allowance`,
`nearest_is_declared`, `nearest_is_other`, `too_few_samples`.

Reason words (a format problem is reported as exactly one of these):
`unreadable_file`, `not_json`, `not_object`, `probe_version_mismatch`,
`unknown_top_key`, `missing_top_key`, `meta_not_object`, `unknown_meta_key`,
`meta_value_not_string`, `samples_not_list`, `sample_entry_not_object`,
`unknown_sample_key`, `cell_not_string`, `answer_not_string`,
`sample_not_integer`, `sample_sequence_gap`, `sample_sequence_duplicate`,
`cells_not_list`, `cell_entry_not_object`, `unknown_cell_key`,
`cell_id_not_string`, `prompt_not_string`, `duplicate_cell_id`.

Usage words: `missing_reference`, `duplicate_reference_name`,
`invalid_reference_spec`, `declared_not_in_references`, `invalid_threshold`.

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
  accepted.
- `sample` numbers run from 0 upward within a cell, without gaps or
  duplicates.
- `answer` is a string. Answers are normalized before counting: Unicode
  NFKC, lower case, then the closed sets of whitespace and punctuation are
  stripped at both ends only. The rules and the examples are in
  [docs/normalization.md](docs/normalization.md). An answer that normalizes
  to nothing counts as one single empty value.

## The JSON output of compare

`"probe_version": 1`, the inputs with their base file names and `sha256`,
the number of shared cells, `s_obs`, per reference the `distance`, `s_ref`
and `rank`, the distance of every shared cell, and the status words. The
numbers carry six decimals. Answer strings are never part of any output.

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
