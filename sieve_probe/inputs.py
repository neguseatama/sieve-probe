"""Loading and validation of observation and battery files.

Every format problem is reported as exactly one closed reason word; the
words are constants here so that the tests, the docs and the command line
pin the same list.
"""

import json
from pathlib import Path

from .normalize import normalize_answer

OBSERVATION_VERSION_KEY = "probe_obs_version"
BATTERY_VERSION_KEY = "probe_battery_version"
VERSION = 1

# the closed reason words
UNREADABLE_FILE = "unreadable_file"
NOT_JSON = "not_json"
NOT_OBJECT = "not_object"
PROBE_VERSION_MISMATCH = "probe_version_mismatch"
UNKNOWN_TOP_KEY = "unknown_top_key"
MISSING_TOP_KEY = "missing_top_key"
META_NOT_OBJECT = "meta_not_object"
UNKNOWN_META_KEY = "unknown_meta_key"
META_VALUE_NOT_STRING = "meta_value_not_string"
SAMPLES_NOT_LIST = "samples_not_list"
SAMPLE_ENTRY_NOT_OBJECT = "sample_entry_not_object"
UNKNOWN_SAMPLE_KEY = "unknown_sample_key"
CELL_NOT_STRING = "cell_not_string"
ANSWER_NOT_STRING = "answer_not_string"
SAMPLE_NOT_INTEGER = "sample_not_integer"
SAMPLE_SEQUENCE_GAP = "sample_sequence_gap"
SAMPLE_SEQUENCE_DUPLICATE = "sample_sequence_duplicate"
CELLS_NOT_LIST = "cells_not_list"
CELL_ENTRY_NOT_OBJECT = "cell_entry_not_object"
UNKNOWN_CELL_KEY = "unknown_cell_key"
CELL_ID_NOT_STRING = "cell_id_not_string"
PROMPT_NOT_STRING = "prompt_not_string"
DUPLICATE_CELL_ID = "duplicate_cell_id"

OBSERVATION_TOP_KEYS = frozenset(
    [OBSERVATION_VERSION_KEY, "meta", "samples"])
META_KEYS = frozenset(["label", "collected_on", "setting"])
SAMPLE_KEYS = frozenset(["cell", "sample", "answer"])
BATTERY_TOP_KEYS = frozenset([BATTERY_VERSION_KEY, "cells"])
BATTERY_CELL_KEYS = frozenset(["id", "prompt"])


class FormatError(Exception):
    """A format problem, carrying exactly one closed reason word."""

    def __init__(self, word):
        super().__init__(word)
        self.word = word


class CellData(object):
    """The samples of one cell: total counts and the parity split."""

    __slots__ = ("counts", "total", "even_counts", "even_total",
                 "odd_counts", "odd_total")

    def __init__(self):
        self.counts = {}
        self.total = 0
        self.even_counts = {}
        self.even_total = 0
        self.odd_counts = {}
        self.odd_total = 0

    def add(self, index, answer):
        self.counts[answer] = self.counts.get(answer, 0) + 1
        self.total += 1
        if index % 2 == 0:
            self.even_counts[answer] = self.even_counts.get(answer, 0) + 1
            self.even_total += 1
        else:
            self.odd_counts[answer] = self.odd_counts.get(answer, 0) + 1
            self.odd_total += 1


class Observation(object):
    """One recording: cells and their samples (answers are normalized)."""

    def __init__(self):
        self.cells = {}
        self.name = ""

    def add_sample(self, cell, index, answer):
        data = self.cells.setdefault(cell, CellData())
        data.add(index, answer)


def read_bytes(path):
    try:
        return Path(path).read_bytes()
    except OSError:
        raise FormatError(UNREADABLE_FILE)


def parse_json(raw):
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise FormatError(NOT_JSON)


def _version_is_one(document, key):
    value = document.get(key)
    return (isinstance(value, int) and not isinstance(value, bool)
            and value == VERSION)


def _observation_entries(document, allow_gaps):
    """Validate one observation document and return its raw samples in
    the order the file carries them.

    The gap check is the only one that can be skipped: a duplicate
    sample stays a format error for both readers, so the strict reader
    and the gap-allowing one accept exactly the same files except for
    the sequence gaps.
    """
    if not isinstance(document, dict):
        raise FormatError(NOT_OBJECT)
    if not _version_is_one(document, OBSERVATION_VERSION_KEY):
        raise FormatError(PROBE_VERSION_MISMATCH)
    for key in document:
        if key not in OBSERVATION_TOP_KEYS:
            raise FormatError(UNKNOWN_TOP_KEY)
    if "samples" not in document:
        raise FormatError(MISSING_TOP_KEY)
    meta = document.get("meta")
    if meta is not None:
        if not isinstance(meta, dict):
            raise FormatError(META_NOT_OBJECT)
        for key, value in meta.items():
            if key not in META_KEYS:
                raise FormatError(UNKNOWN_META_KEY)
            if not isinstance(value, str):
                raise FormatError(META_VALUE_NOT_STRING)
    samples = document["samples"]
    if not isinstance(samples, list):
        raise FormatError(SAMPLES_NOT_LIST)
    entries = []
    for entry in samples:
        if not isinstance(entry, dict):
            raise FormatError(SAMPLE_ENTRY_NOT_OBJECT)
        for key in entry:
            if key not in SAMPLE_KEYS:
                raise FormatError(UNKNOWN_SAMPLE_KEY)
        cell = entry.get("cell")
        if not isinstance(cell, str):
            raise FormatError(CELL_NOT_STRING)
        index = entry.get("sample")
        if not isinstance(index, int) or isinstance(index, bool):
            raise FormatError(SAMPLE_NOT_INTEGER)
        answer = entry.get("answer")
        if not isinstance(answer, str):
            raise FormatError(ANSWER_NOT_STRING)
        entries.append((cell, index, answer))
    indices = {}
    for cell, index, _answer in entries:
        indices.setdefault(cell, []).append(index)
    for cell, seen in indices.items():
        if len(set(seen)) != len(seen):
            raise FormatError(SAMPLE_SEQUENCE_DUPLICATE)
        if not allow_gaps and sorted(seen) != list(range(len(seen))):
            raise FormatError(SAMPLE_SEQUENCE_GAP)
    return entries


def build_observation(document):
    """Validate one observation document and return an Observation."""
    record = Observation()
    for cell, index, answer in _observation_entries(document, False):
        record.add_sample(cell, index, normalize_answer(answer))
    return record


def observation_entries(document):
    """Validate one observation document and return its raw samples.

    The answers come back exactly as the file carries them, and the
    sample sequences may carry gaps: this is the reader of the commands
    that continue a partial recording (`plan --missing` and `merge`).
    """
    return _observation_entries(document, True)


def build_battery(document):
    """Validate one battery document and return its list of cells."""
    if not isinstance(document, dict):
        raise FormatError(NOT_OBJECT)
    if not _version_is_one(document, BATTERY_VERSION_KEY):
        raise FormatError(PROBE_VERSION_MISMATCH)
    for key in document:
        if key not in BATTERY_TOP_KEYS:
            raise FormatError(UNKNOWN_TOP_KEY)
    if "cells" not in document:
        raise FormatError(MISSING_TOP_KEY)
    cells = document["cells"]
    if not isinstance(cells, list):
        raise FormatError(CELLS_NOT_LIST)
    battery = []
    seen = set()
    for entry in cells:
        if not isinstance(entry, dict):
            raise FormatError(CELL_ENTRY_NOT_OBJECT)
        for key in entry:
            if key not in BATTERY_CELL_KEYS:
                raise FormatError(UNKNOWN_CELL_KEY)
        cell_id = entry.get("id")
        if not isinstance(cell_id, str):
            raise FormatError(CELL_ID_NOT_STRING)
        prompt = entry.get("prompt")
        if not isinstance(prompt, str):
            raise FormatError(PROMPT_NOT_STRING)
        if cell_id in seen:
            raise FormatError(DUPLICATE_CELL_ID)
        seen.add(cell_id)
        battery.append((cell_id, prompt))
    return battery


def validate_document(document):
    """Classify a document (observation or battery), validate it and return
    (kind, cells, samples)."""
    if not isinstance(document, dict):
        raise FormatError(NOT_OBJECT)
    has_observation = OBSERVATION_VERSION_KEY in document
    has_battery = BATTERY_VERSION_KEY in document
    if has_observation == has_battery:
        raise FormatError(PROBE_VERSION_MISMATCH)
    if has_observation:
        record = build_observation(document)
        samples = sum(data.total for data in record.cells.values())
        return "observation", len(record.cells), samples
    battery = build_battery(document)
    return "battery", len(battery), None


def load_observation(path):
    """Read, parse and validate an observation or reference file."""
    return build_observation(parse_json(read_bytes(path)))


def load_observation_entries(path):
    """The raw samples of an observation file, gaps allowed.

    A separate entry from `load_observation`, whose behavior is
    unchanged: the strict commands keep refusing a partial recording,
    and this reader only feeds `plan --missing` and `merge`.
    """
    return observation_entries(parse_json(read_bytes(path)))


def validate_file(path):
    """Validate the file at `path`; returns (kind, cells, samples)."""
    return validate_document(parse_json(read_bytes(path)))
