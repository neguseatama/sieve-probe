"""The normalization table: one closed rule per row.

The rules are closed and documented in docs/normalization.md: Unicode NFKC,
lower case, then strip the closed sets of whitespace and punctuation at
both ends only. An answer that normalizes to nothing counts as the one
empty value (None here; it is never printed). Inner punctuation stays.
"""

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from sieve_probe.normalize import normalize_answer  # noqa: E402

TABLE = [
    # (raw answer, expected value)
    ("Seven.", "seven"),                    # trailing ASCII period
    ("SEVEN", "seven"),                     # upper case
    ("  seven\t", "seven"),                 # surrounding whitespace
    ("ｓｅｖｅｎ", "seven"),               # fullwidth letters (NFKC)
    ("Ｓeven．", "seven"),                  # fullwidth letter and period (NFKC)
    ("\"seven?\"", "seven"),                # quotes and a question mark
    ("'seven'", "seven"),                   # straight quotes
    ("seven,", "seven"),                    # trailing comma
    ("（seven）", "seven"),                 # fullwidth parentheses (NFKC)
    ("「seven」", "seven"),                 # CJK corner brackets
    ("、seven。", "seven"),                 # ideographic comma and period
    ("seven-", "seven"),                    # trailing hyphen
    ("seven・", "seven"),                   # trailing middle dot
    ("seven…", "seven"),                    # trailing ellipsis
    ("“seven”", "seven"),                   # curly quotes
    ("7", "7"),                             # digits stay as they are
    ("Seven's", "seven's"),                 # an inner apostrophe is kept
    ("seven-fold", "seven-fold"),           # an inner hyphen is kept
    ("St. James", "st. james"),             # an inner period is kept
    ("seven・seven", "seven・seven"),       # an inner middle dot is kept
    ("ＡＢＣ", "abc"),                      # fullwidth upper case (NFKC)
]

EMPTY_INPUTS = ["", "   ", "．。！？", "“”", "（ ）", "\t\n"]


class NormalizationTable(unittest.TestCase):
    def test_each_rule_row(self):
        for raw, expected in TABLE:
            self.assertEqual(normalize_answer(raw), expected, raw)

    def test_empty_results_collapse_to_one_value(self):
        for raw in EMPTY_INPUTS:
            self.assertIsNone(normalize_answer(raw), raw)

    def test_the_value_is_never_lost(self):
        # a non-empty result is always a string, never None
        for raw, expected in TABLE:
            value = normalize_answer(raw)
            self.assertIsInstance(value, str)
            self.assertTrue(value)

    def test_the_rule_is_idempotent_on_normalized_values(self):
        for raw, expected in TABLE:
            self.assertEqual(normalize_answer(expected), expected, raw)


if __name__ == "__main__":
    unittest.main()
