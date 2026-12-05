## [0.3.0] - 2026-12-05

### Added

- The new `plan` command prints one request line per sample of a battery (`cell`, `prompt`, `sample`, as JSON Lines, in the `--order cell` or `--order round` arrangement), so a collection script can be fed the exact prompts and counts; the lines go to the standard output or, with `-o`, to a new file that is never an overwrite (`output_exists`).
- The new `import` command turns collected response lines back into an observation file, checking the (cell, sample) set and, when the collector echoes the prompt, the battery text; the six finding words `bad_line`, `unknown_cell`, `duplicate_response`, `prompt_mismatch`, `empty_answer`, `missing_response` are printed with cell ids, sample numbers and line numbers only, and with any finding nothing is written — `--allow-partial` forgives `missing_response` alone.
- `docs/collecting.md` (English and Japanese) documents the two line formats, the two orders, the finding words and the exit codes; `examples/responses.jsonl` joins the shipped examples, and the README leads with the flow `plan`, collection, `import`, `compare`.

## [0.2.0] - 2026-12-03

### Added

- `compare` reports the margin between the declared reference and the nearest other one (`margin` line and JSON object, with the words `declared_separated`, `confusable`, `other_separated`), and the JSON carries the observed and per-reference parity noise of every shared cell; `--top N` lists the cells with the largest distance to the declared reference, with their contribution.
- `validate` gains `--lint`, which compares the prompts of a battery (`duplicate_prompt`, `similar_prompt` with the exact Jaccard coefficient), and `--against BATTERY`, which compares the cell ids of a recording with the bundled `public-1` or a battery file (`cell_not_in_battery`, `battery_cell_not_observed`).
- The new `stability` command measures one recording without references: the parity noise, the mode share and the number of distinct answers per cell, with `--top N`.
- The new `series` command arranges several recordings, in the order they are given, as one compare row each, with the same numbers a standalone `compare` prints.
- The release workflow retries the draft-asset check up to six times, five seconds apart, before it fails.
