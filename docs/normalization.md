# The normalization rules

Every answer is counted under its normalized value. The rules are closed:
they are exactly the four steps below, in this order, with no other
clean-up. The implementation lives in `sieve_probe/normalize.py`.

## The rules

1. **Unicode NFKC.** Fullwidth letters and fullwidth punctuation become
   their ASCII forms (ｓｅｖｅｎ becomes seven, ！ becomes !). Marks that
   NFKC keeps stay as they are.
2. **Lower case.** SEVEN becomes seven.
3. **Strip both ends.** Whitespace and punctuation are removed from the
   beginning and the end only, in any order and any mixture. The closed
   whitespace set: space, tab, line feed, vertical tab, form feed, carriage
   return. The closed punctuation set: `.` `,` `;` `:` `!` `?` `"` `'`
   `` ` `` `(` `)`, the curly quotes “ ” ‘ ’, the CJK brackets 「 」 『 」,
   the ideographic comma and period 、 。, the middle dot ・, the ellipsis
   …, and the dashes ― – — -.
4. **The one empty value.** An answer whose normalized value is empty
   counts as one single value (the empty value). It is never printed;
   it only merges into one count.

Inner punctuation stays where it is: only the two ends are touched.
Nothing else is removed: no word splitting, no stemming, no synonyms.

## Examples

| Raw answer | Normalized value | Rule at work |
|---|---|---|
| `Seven.` | `seven` | trailing period |
| `SEVEN` | `seven` | lower case |
| `  seven` (with a tab) | `seven` | surrounding whitespace |
| `ｓｅｖｅｎ` | `seven` | NFKC |
| `Ｓeven．` | `seven` | NFKC and the trailing period |
| `"seven?"` | `seven` | quotes and a question mark |
| `'seven'` | `seven` | straight quotes |
| `seven,` | `seven` | trailing comma |
| `（seven）` | `seven` | fullwidth parentheses become ASCII in NFKC |
| `「seven」` | `seven` | CJK brackets |
| `、seven。` | `seven` | ideographic comma and period |
| `seven-` | `seven` | trailing hyphen |
| `seven・` | `seven` | trailing middle dot |
| `seven…` | `seven` | trailing ellipsis |
| `“seven”` | `seven` | curly quotes |
| `7` | `7` | digits stay as they are |
| `Seven's` | `seven's` | the inner apostrophe stays |
| `seven-fold` | `seven-fold` | the inner hyphen stays |
| `St. James` | `st. james` | the inner period stays |
| `seven・seven` | `seven・seven` | the inner middle dot stays |
| (empty raw answers) | the empty value | `""`, `"   "`, `"．。！？"`, `"（ ）"` |

The empty value is one single value: the answers `""` and `"   "` and
`"．。"` all land in the same count.
