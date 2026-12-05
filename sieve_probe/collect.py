"""The collection bridge: the plan requests, the response import and the
merge of the pieces.

`plan` turns a battery into one request line per sample (JSON Lines);
`import` turns the collected responses back into an observation file;
`plan --missing` prints the requests a partial recording lacks and
`merge` joins the pieces into one file. The line formats are the whole
contract: a request carries `cell`, `prompt` and `sample`; a response
carries `cell`, `sample` and `answer`, plus the optional `prompt` echo
that lets the import detect a collection that used another battery. No
collection happens here: the answers arrive through the user's own
means, and no command ever prints one.
"""

import json

from .normalize import normalize_answer

# the closed import finding words, in the fixed output order: the lines
# that could not be read come first, then the responses that do not fit
# the battery, and the expected but absent ones come last
MISSING_RESPONSE = "missing_response"
DUPLICATE_RESPONSE = "duplicate_response"
UNKNOWN_CELL = "unknown_cell"
PROMPT_MISMATCH = "prompt_mismatch"
EMPTY_ANSWER = "empty_answer"
BAD_LINE = "bad_line"

IMPORT_FINDING_WORDS = (BAD_LINE, UNKNOWN_CELL, DUPLICATE_RESPONSE,
                        PROMPT_MISMATCH, EMPTY_ANSWER, MISSING_RESPONSE)

# the closed merge finding words, in the fixed output order: the slots
# that two inputs share come first, and the holes of the merged
# sequences come last
OVERLAPPING_SAMPLE = "overlapping_sample"

MERGE_FINDING_WORDS = (OVERLAPPING_SAMPLE, MISSING_RESPONSE)

RESPONSE_REQUIRED_KEYS = frozenset(["cell", "sample", "answer"])
RESPONSE_ALLOWED_KEYS = frozenset(["cell", "sample", "answer", "prompt"])


def request_line(cell_id, prompt, index):
    """One request line: the keys in ascending order, compact separators,
    a UTF-8 line break at the end."""
    line = json.dumps({"cell": cell_id, "prompt": prompt, "sample": index},
                      ensure_ascii=False, separators=(",", ":"),
                      sort_keys=True)
    return line + "\n"


def plan_lines(cells, samples, order):
    """The request lines, cell by cell or round by round.

    The cell order asks every sample of one cell before the next cell; the
    round order asks sample `index` of every cell before sample
    `index + 1`, which spreads effects that grow with time evenly over the
    cells. Neither order uses a random source.
    """
    if order == "round":
        for index in range(samples):
            for cell_id, prompt in cells:
                yield request_line(cell_id, prompt, index)
    else:
        for cell_id, prompt in cells:
            for index in range(samples):
                yield request_line(cell_id, prompt, index)


def missing_plan_lines(cells, samples, present, order):
    """The request lines of the samples a partial recording lacks.

    `cells` is the battery in ascending id order, `present` is the set
    of the (cell, sample) pairs the recording already carries, and the
    arrangement follows the same two orders as `plan_lines`: the cell
    order asks every missing sample of one cell before the next cell,
    the round order asks the missing sample `index` of every cell
    before the missing sample `index + 1`.
    """
    if order == "round":
        for index in range(samples):
            for cell_id, prompt in cells:
                if (cell_id, index) not in present:
                    yield request_line(cell_id, prompt, index)
    else:
        for cell_id, prompt in cells:
            for index in range(samples):
                if (cell_id, index) not in present:
                    yield request_line(cell_id, prompt, index)


def split_json_lines(raw):
    """The response lines with their original numbers.

    The bytes must be UTF-8; one leading byte-order mark is dropped;
    carriage returns act as line breaks; the final line break does not
    create an extra line; empty lines are skipped but keep their numbers.
    Bytes that are not UTF-8 come back as line 1 with no text, so the
    caller can report that first line.
    """
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return [(1, None)]
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [(number, line) for number, line in enumerate(lines, 1)
            if line.strip()]


def parse_response(line):
    """One response line as (cell, sample, answer, prompt) or None.

    A response line is a JSON object that carries `cell` and `answer` as
    strings, `sample` as a nonnegative integer (booleans are not integers
    here), and at most the optional string `prompt`. Anything else — a
    line that is not JSON, not an object, with unknown keys or wrong
    types — is not a response line.
    """
    try:
        value = json.loads(line)
    except ValueError:
        return None
    if not isinstance(value, dict):
        return None
    if not RESPONSE_REQUIRED_KEYS <= value.keys():
        return None
    if not value.keys() <= RESPONSE_ALLOWED_KEYS:
        return None
    cell = value["cell"]
    sample = value["sample"]
    answer = value["answer"]
    prompt = value.get("prompt")
    if not isinstance(cell, str) or not isinstance(answer, str):
        return None
    if not isinstance(sample, int) or isinstance(sample, bool) or sample < 0:
        return None
    if prompt is not None and not isinstance(prompt, str):
        return None
    return cell, sample, answer, prompt


def is_importable(answer):
    """False when the answer normalizes to the one empty value."""
    return normalize_answer(answer) is not None


def observation_document(present, label, collected_on):
    """The observation document for the imported answers.

    The samples are sorted by (cell, sample), the answers stay exactly as
    they were collected (the normalization happens when a recording is
    loaded, as before), and the meta carries the two values the user gave.
    """
    return {
        "probe_obs_version": 1,
        "meta": {"label": label, "collected_on": collected_on},
        "samples": [{"cell": cell, "sample": index, "answer": answer}
                    for (cell, index), answer in sorted(present.items())],
    }
