## [0.6.0] - 2026-12-07

### Added

- `plan --id-template TEMPLATE` adds an `id` column to each request line, derived from `{cell}` and `{sample}`, so a collection can carry the cell and the sample back in its own id form. Without `--id-template`, the output of `plan` is unchanged.
- `import --id-field NAME --id-template TEMPLATE --answer-path PATH` reads a wrapped response file: the cell and the sample come from the id field via the template, and the answer comes from a dotted path into each line. The plain `import` output is unchanged. Three new findings (`id_unparsable`, `answer_missing`, `answer_not_text`) and four new usage words (`bad_template`, `bad_path`, `id_template_required`, `id_field_required`) keep the closed-vocabulary shape; `--allow-partial` still forgives only `missing_response`.
- `docs/collecting.md` (English and Japanese) gains the section on importing a collection in its own shape, with the shipped `examples/responses_wrapped.jsonl` as the worked example.

## [0.5.0] - 2026-12-07

### Added

- `coverage OBS --reference NAME=FILE [...]` counts, per reference, the observation samples whose answer never appears in the reference on the shared cells (the cells present in both, with no sample-count filter), so a large distance can be read as either a different shape or an answer the reference never shows. The output carries cell ids, sample counts and shares only; no answer string is ever printed, and the exit code is 0 unless the input is wrong.
- `series --gaps` appends `room` (the allowance slack `s_obs + s_ref − distance`) and `room_change` (the row-to-row difference of `room`) to every row, computed from exact fractions and rounded once. A `too_few_samples` row carries `none` for both; the plain `series` output is unchanged.
- `docs/reading.md` (English and Japanese) gains the reading of `coverage` and `--gaps`, with the example output from the shipped recordings.

## [0.4.0] - 2026-12-05

### Added

- `plan --missing PARTIAL` prints only the request lines a partial recording lacks: the expected set (every cell of the battery, samples 0 to N−1) minus the (cell, sample) pairs the recording carries, arranged in the `--order cell` or `--order round` order. `PARTIAL` is read with a separate gap-allowing reader, so a recording written with `import --allow-partial` continues its collection without starting over; a cell the battery does not know is refused with `unknown_cell`, a sample number at or above N with the new usage word `sample_out_of_range` (both exit code 2), and nothing to ask prints no lines and exits 0. Without `--missing`, the output of `plan` is unchanged.
- The new `merge` command joins two or more observation files into one (`probe_obs_version: 1`, the samples sorted by (cell, sample), the answers exactly as the inputs carry them, the `meta` from `--label` and `--collected-on`, and bytes that do not depend on the input order). Its two finding words keep the writing away unless the input is wrong: `overlapping_sample` when the same (cell, sample) arrived in two or more inputs (even when the answers are equal), and `missing_response` when a merged sequence still holds a hole — with `--allow-partial`, `missing_response` alone is forgiven, like in `import`. The inputs are read with the gap-allowing reader; every strict command keeps refusing a partial recording with `sample_sequence_gap`.
- `docs/collecting.md` (English and Japanese) gains the Filling the gap section with the whole flow running on shipped files (`examples/responses_gap.jsonl`, `examples/responses_one.jsonl`, and the partial recording `examples/partial.json` whose merge output is byte-identical to `examples/O.json`), and both READMEs lead with the same flow: a short collection is completed from where it stopped, not recollected.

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
