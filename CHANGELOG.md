## [0.2.0] - 2026-12-03

### Added

- `compare` reports the margin between the declared reference and the nearest other one (`margin` line and JSON object, with the words `declared_separated`, `confusable`, `other_separated`), and the JSON carries the observed and per-reference parity noise of every shared cell; `--top N` lists the cells with the largest distance to the declared reference, with their contribution.
- `validate` gains `--lint`, which compares the prompts of a battery (`duplicate_prompt`, `similar_prompt` with the exact Jaccard coefficient), and `--against BATTERY`, which compares the cell ids of a recording with the bundled `public-1` or a battery file (`cell_not_in_battery`, `battery_cell_not_observed`).
- The new `stability` command measures one recording without references: the parity noise, the mode share and the number of distinct answers per cell, with `--top N`.
- The new `series` command arranges several recordings, in the order they are given, as one compare row each, with the same numbers a standalone `compare` prints.
- The release workflow retries the draft-asset check up to six times, five seconds apart, before it fails.
