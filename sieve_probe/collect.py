"""The collection bridge: the plan requests, the response import and the
merge of the pieces.

`plan` turns a battery into one request line per sample (JSON Lines);
`import` turns the collected responses back into an observation file;
`plan --missing` prints the requests a partial recording lacks and
`merge` joins the pieces into one file. The line formats are the whole
contract: a request carries `cell`, `prompt` and `sample` (and an
optional `id` derived from `--id-template`); a response carries `cell`,
`sample` and `answer`, plus the optional `prompt` echo that lets the
import detect a collection that used another battery — or, with
`--id-field` and `--answer-path`, the cell and the sample come from an
id field and the answer from a dotted path into the JSON object. No
collection happens here: the answers arrive through the user's own
means, and no command ever prints one.
"""

import json
import re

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
ID_UNPARSABLE = "id_unparsable"
ANSWER_MISSING = "answer_missing"
ANSWER_NOT_TEXT = "answer_not_text"

IMPORT_FINDING_WORDS = (BAD_LINE, ID_UNPARSABLE, ANSWER_MISSING,
                        ANSWER_NOT_TEXT, UNKNOWN_CELL, DUPLICATE_RESPONSE,
                        PROMPT_MISMATCH, EMPTY_ANSWER, MISSING_RESPONSE)

# the closed merge finding words, in the fixed output order: the slots
# that two inputs share come first, and the holes of the merged
# sequences come last
OVERLAPPING_SAMPLE = "overlapping_sample"

MERGE_FINDING_WORDS = (OVERLAPPING_SAMPLE, MISSING_RESPONSE)

RESPONSE_REQUIRED_KEYS = frozenset(["cell", "sample", "answer"])
RESPONSE_ALLOWED_KEYS = frozenset(["cell", "sample", "answer", "prompt"])

PLACEHOLDER_CELL = "{cell}"
PLACEHOLDER_SAMPLE = "{sample}"


def request_line(cell_id, prompt, index, id_value=None):
    """One request line: the keys in ascending order, compact separators,
    a UTF-8 line break at the end. When `id_value` is given, the line
    carries an `id` column between `cell` and `prompt`."""
    document = {"cell": cell_id, "prompt": prompt, "sample": index}
    if id_value is not None:
        document["id"] = id_value
    line = json.dumps(document, ensure_ascii=False, separators=(",", ":"),
                      sort_keys=True)
    return line + "\n"


def render_id(template, cell_id, index):
    """The id string of one (cell, sample) pair from the template."""
    return template.replace(PLACEHOLDER_CELL, cell_id).replace(
        PLACEHOLDER_SAMPLE, str(index))


def template_is_valid(template):
    """True when the template carries {cell} and {sample} once each,
    separated by at least one character, and no other placeholders."""
    if (template.count(PLACEHOLDER_CELL) != 1
            or template.count(PLACEHOLDER_SAMPLE) != 1):
        return False
    cpos = template.index(PLACEHOLDER_CELL)
    spos = template.index(PLACEHOLDER_SAMPLE)
    if cpos < spos:
        gap = template[cpos + len(PLACEHOLDER_CELL):spos]
    else:
        gap = template[spos + len(PLACEHOLDER_SAMPLE):cpos]
    if not gap:
        return False
    # no other {…} placeholders
    stripped = template.replace(PLACEHOLDER_CELL, "").replace(
        PLACEHOLDER_SAMPLE, "")
    return "{" not in stripped and "}" not in stripped


def compile_id_template(template):
    """A compiled matcher: (id_string) -> (cell, sample) or None.

    The cell captures everything up to the separator, the sample captures
    one or more digits with no leading zero and no sign.
    """
    cpos = template.index(PLACEHOLDER_CELL)
    spos = template.index(PLACEHOLDER_SAMPLE)
    if cpos < spos:
        pre = template[:cpos]
        gap = template[cpos + len(PLACEHOLDER_CELL):spos]
        post = template[spos + len(PLACEHOLDER_SAMPLE):]
        cell_group, sample_group = 1, 2
    else:
        pre = template[:spos]
        gap = template[spos + len(PLACEHOLDER_SAMPLE):cpos]
        post = template[cpos + len(PLACEHOLDER_CELL):]
        cell_group, sample_group = 2, 1
    pattern = (re.escape(pre) + "(.+)" + re.escape(gap) + "(0|[1-9][0-9]*)"
               + re.escape(post))
    regex = re.compile(pattern)

    def parse(id_string):
        match = regex.fullmatch(id_string)
        if match is None:
            return None
        cell = match.group(cell_group)
        sample_text = match.group(sample_group)
        return cell, int(sample_text)
    return parse


def parse_path(path):
    """A dotted path into a JSON value, as a list of keys (str) and
    indices (nonnegative int). Returns None when the path is malformed:
    an empty piece, a leading dot, a trailing dot, or a negative index."""
    if not path:
        return None
    parts = []
    for piece in path.split("."):
        if piece == "":
            return None
        if piece.isdigit():
            parts.append(int(piece))
        elif piece.startswith("-") and piece[1:].isdigit():
            return None
        else:
            parts.append(piece)
    return parts


def extract_answer(value, parts):
    """Walk `parts` into `value`. Returns (answer, None) on success,
    (None, 'missing') when a key or index is absent, and
    (None, 'not_text') when the leaf is not a string."""
    for piece in parts:
        if isinstance(value, list):
            if not isinstance(piece, int) or piece < 0 \
                    or piece >= len(value):
                return None, ANSWER_MISSING
            value = value[piece]
        elif isinstance(value, dict):
            if piece not in value:
                return None, ANSWER_MISSING
            value = value[piece]
        else:
            return None, ANSWER_MISSING
    if not isinstance(value, str):
        return None, ANSWER_NOT_TEXT
    return value, None


def plan_lines(cells, samples, order, id_template=None):
    """The request lines, cell by cell or round by round.

    The cell order asks every sample of one cell before the next cell; the
    round order asks sample `index` of every cell before sample
    `index + 1`, which spreads effects that grow with time evenly over the
    cells. Neither order uses a random source. When `id_template` is
    given, each line carries an `id` column derived from it.
    """
    if order == "round":
        for index in range(samples):
            for cell_id, prompt in cells:
                yield request_line(cell_id, prompt, index,
                                   render_id(id_template, cell_id, index)
                                   if id_template else None)
    else:
        for cell_id, prompt in cells:
            for index in range(samples):
                yield request_line(cell_id, prompt, index,
                                   render_id(id_template, cell_id, index)
                                   if id_template else None)


def missing_plan_lines(cells, samples, present, order, id_template=None):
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
                    yield request_line(cell_id, prompt, index,
                                       render_id(id_template, cell_id,
                                                 index)
                                       if id_template else None)
    else:
        for cell_id, prompt in cells:
            for index in range(samples):
                if (cell_id, index) not in present:
                    yield request_line(cell_id, prompt, index,
                                       render_id(id_template, cell_id,
                                                 index)
                                       if id_template else None)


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
