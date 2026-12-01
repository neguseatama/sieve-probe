## [0.1.0] - 2026-12-01

### Added

- The `battery` command prints the bundled public battery `public-1`: twelve one-word prompts, as text or JSON, so answers can be collected with the user's own means.
- The `validate` command checks an observation or battery file and reports every format problem as one closed reason word.
- The `compare` command measures the Jensen-Shannon distance (base 2, no square root) between a recording and each reference on the shared cells, the parity-split noise of every input, the ranks and the closed status words, with the allowance rule and the exit codes.
- Exact fraction arithmetic with a fixed-point logarithm: identical inputs give byte-identical outputs on every operating system, rounded to six decimals once before the output; the JSON output carries the input hashes and never an answer string.
- The structure tests pin the import set of the package, the release workflow (the staged-files check runs before the draft is attached) and the metadata.
