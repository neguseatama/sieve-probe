"""The battery checks behind validate --lint and validate --against.

The lint compares the prompts of one battery: every prompt is normalized
(Unicode NFKC, casefold, whitespace runs to one space, both ends stripped)
and turned into the set of its length-3 fragments; two prompts are
duplicate_prompt when the normalized forms are equal, and similar_prompt
when they are not equal and their exact Jaccard coefficient reaches four
fifths. The recording check compares cell ids only. Both return closed
words and cell ids: no prompt text and no answer string ever leaves this
module.
"""

import unicodedata
from fractions import Fraction

DUPLICATE_PROMPT = "duplicate_prompt"
SIMILAR_PROMPT = "similar_prompt"
CELL_NOT_IN_BATTERY = "cell_not_in_battery"
BATTERY_CELL_NOT_OBSERVED = "battery_cell_not_observed"

SIMILAR_THRESHOLD = Fraction(4, 5)
FRAGMENT_LENGTH = 3


def normalize_prompt(text):
    """NFKC, casefold, whitespace runs to one space, ends stripped."""
    value = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(value.split())


def prompt_fragments(text):
    """The set of length-3 fragments of an already normalized prompt."""
    return {text[start:start + FRAGMENT_LENGTH]
            for start in range(len(text) - FRAGMENT_LENGTH + 1)}


def jaccard(left, right):
    """The exact Jaccard coefficient of two fragment sets (0 when both
    are empty)."""
    union = left | right
    if not union:
        return Fraction(0)
    return Fraction(len(left & right), len(union))


def lint_battery(cells):
    """The findings of one battery, sorted by the pair of cell ids.

    cells is a list of (id, prompt) pairs. Returns a list of
    (first_id, second_id, word, jaccard) tuples; the jaccard is None for
    duplicates and an exact fraction for similar prompts.
    """
    texts = {}
    for cell_id, prompt in cells:
        texts[cell_id] = normalize_prompt(prompt)
    fragments = {cell_id: prompt_fragments(text)
                 for cell_id, text in texts.items()}
    ids = sorted(texts)
    findings = []
    for position, first in enumerate(ids):
        for second in ids[position + 1:]:
            if texts[first] == texts[second]:
                findings.append((first, second, DUPLICATE_PROMPT, None))
                continue
            value = jaccard(fragments[first], fragments[second])
            if value >= SIMILAR_THRESHOLD:
                findings.append((first, second, SIMILAR_PROMPT, value))
    return findings


def against_findings(observed_cells, battery_ids):
    """The findings of one recording against one battery, cell ids only.

    Returns a list of (cell_id, word) tuples: the cells of the recording
    that the battery does not know first, then the battery cells that the
    recording never touched, each group in ascending cell id order.
    """
    observed = set(observed_cells)
    battery = set(battery_ids)
    return ([(cell_id, CELL_NOT_IN_BATTERY)
             for cell_id in sorted(observed - battery)]
            + [(cell_id, BATTERY_CELL_NOT_OBSERVED)
               for cell_id in sorted(battery - observed)])
