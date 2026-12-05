# The example files

- `A.json`, `B.json` and `O.json` are the three recordings that the README
  and the docs use in their output examples: the cells `p01`..`p12` with
  ten one-word samples each, `collected_on` 2026-12-01. `A` answers every
  cell with one fixed pattern, `B` with another, and `O` follows `A` in
  `p01`..`p06` and switches to the second pattern in `p07`..`p12`.
- `battery.json` is a byte-for-byte copy of the bundled battery
  `public-1`, shipped as a file so that `validate --lint` can be tried
  without extracting the package data.
- `responses.jsonl` is a small collection: the first three samples of
  every cell, as response lines in the JSON Lines form that `import`
  reads. The README and [docs/collecting.md](../docs/collecting.md) run
  their `import` examples on it.

The commands that produced the outputs shown in the README:

```sh
python3 -m sieve_probe compare examples/O.json \
  --reference A=examples/A.json --reference B=examples/B.json \
  --declare A --top 3
python3 -m sieve_probe stability examples/O.json --top 3
python3 -m sieve_probe series examples/O.json examples/A.json \
  --reference A=examples/A.json --reference B=examples/B.json --declare A
python3 -m sieve_probe validate examples/O.json --against public-1
python3 -m sieve_probe import examples/responses.jsonl \
  --battery public-1 --label O --collected-on 2026-12-01 -o imported.json
```
