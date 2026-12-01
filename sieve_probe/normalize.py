"""The closed normalization rules for one-word answers.

The rules, in order: Unicode NFKC, lower case, then strip the closed sets
of whitespace and punctuation at both ends only. An answer that normalizes
to nothing counts as the one empty value, represented here as None; it is
never printed. Inner punctuation stays where it is. The rules and the
examples are documented in docs/normalization.md.
"""

import unicodedata

WHITESPACE = " \t\n\r\v\f"
# After NFKC the fullwidth forms of . , ; : ! ? " ( ) are already ASCII, so
# the closed set below carries the ASCII forms plus the marks NFKC keeps.
PUNCTUATION = (
    ".,;:!?\"'`()"
    "“”‘’"
    "「」『』、。"
    "・…"
    "―–—-"
)
STRIP_CHARS = WHITESPACE + PUNCTUATION


def normalize_answer(text):
    """The normalized value of one answer, or None when nothing is left."""
    if not isinstance(text, str):
        raise TypeError("an answer must be a string")
    value = unicodedata.normalize("NFKC", text).lower()
    value = value.strip(STRIP_CHARS)
    return value or None
