# Reading the margin and the top cells

The reading rules below are those of Sieve Probe 0.4.0: what the `margin`
line and the top cells of `compare` say, and which numbers `stability` and
`series` add. The example output comes from the shipped `examples/`
recordings; every number is computed with exact fractions and rounded to
six decimals once, right before the output.

## The margin

With two or more references, `compare` prints one margin line before the
`status` and `nearest` lines. It answers a question the distance alone
cannot: can the declared reference and the next-best reference be told
apart inside the noise?

- The declared reference is `D`; the nearest other reference is `N` (the
  smallest distance outside `D`; equal distances pick the first name).
- `m` is the distance of `N` minus the distance of `D`.
- `n` is `s_obs` plus the noise of `D` — the same quantity the allowance
  rule uses.
- The word is `declared_separated` when `m > n`, `other_separated` when
  `m < -n`, and `confusable` otherwise. The exact boundaries `m = n` and
  `m = -n` are `confusable` too.

The margin word never changes the status or the exit code. It says how the
gap between the two best references compares with the noise, not whether
the observation sits inside the allowance.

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

Here `N` is `B`, and `m = 0.113008 - 0.033327 = +0.079681`, while
`n = 0.079681 + 0.034852 = 0.114533`; the gap stays inside the noise, so
the word is `confusable`. Declaring `B` instead prints `margin: A
-0.079681 confusable` — the negative margin says the declared reference is
the farther one, but its distance to `A` is still smaller than the noise.

## The top cells

`--top N` lists the `N` cells with the largest distance to the declared
reference (equal distances in ascending cell id order), one line per cell:

- `distance` — the Jensen-Shannon distance of this cell to the declared
  reference.
- `contribution` — the share of this cell in the average distance,
  `distance / number of shared cells`; the contributions of all shared
  cells add up to the distance of the declared reference.
- `noise_obs` — the parity noise of this cell in the observation, that is,
  the distance between its even-index and its odd-index samples.
- `noise_ref` — the same parity noise, measured in the declared
  reference.

A large `distance` with small `noise_obs` and `noise_ref` points at a cell
where the recording really moves away from the reference; a large
`noise_obs` points at a cell where the recording wobbles by itself. In the
example, the whole distance comes from `p07`..`p12` (contribution
0.005554 each, six cells, exactly the distance 0.033327), and those are
also the cells with the largest observed noise (0.124511).

## What stability and series add

`stability` prints, per cell, `noise` (the parity distance of the cell),
`mode_share` (the share of the most frequent answer; the empty value
counts as one answer) and `distinct` (the number of different answers).
It prints no judgment word beyond the status `measured` or
`too_few_samples`: the thresholds are fixed, every number is printed, and
the reading stays with the user.

`series` prints one row per recording, in the order the recordings are
given on the command line. Every row carries the same numbers a standalone
`compare` prints for that recording, including the margin. It does not
sort by date and it does not look for change points.
