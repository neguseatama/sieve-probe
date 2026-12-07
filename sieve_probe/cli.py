"""The command line of sieve-probe: battery, validate, plan, import,
merge, compare, coverage, stability and series.

Exit codes: 0 = the observation sits within the allowance with the declared
reference nearest (compare and series: every row; import and merge: the
file was written; coverage: always, unless the input is wrong); 1 = any
other observation result, or an import or a merge whose findings deny the
writing; 2 = a usage error, a format error, or too few samples.
The output carries counts, distances, hashes and closed words only; no
answer string is ever printed. Everything is written as UTF-8 bytes, so
the output does not depend on the locale.
"""

import argparse
import hashlib
import json
import sys
from fractions import Fraction
from pathlib import Path

from . import __version__
from .checks import against_findings, lint_battery
from .collect import (ANSWER_MISSING, ANSWER_NOT_TEXT, BAD_LINE,
                      DUPLICATE_RESPONSE, EMPTY_ANSWER, ID_UNPARSABLE,
                      MISSING_RESPONSE, OVERLAPPING_SAMPLE, PROMPT_MISMATCH,
                      UNKNOWN_CELL, compile_id_template, extract_answer,
                      is_importable, missing_plan_lines, observation_document,
                      parse_path, parse_response, plan_lines,
                      render_id, split_json_lines, template_is_valid)
from .engine import (MEASURED, NEAREST_DECLARED, TOO_FEW, WITHIN, cell_noise,
                     compare, coverage, margin_of, parity_noise, room_of)
from .fixedmath import format6
from .inputs import (FormatError, build_battery, build_observation,
                     load_observation, load_observation_entries, parse_json,
                     read_bytes, validate_file)
from .publicdata import BATTERY_NAME, bundled_battery_bytes

MIN_SAMPLES = 20
MIN_CELLS = 8
STABILITY_MIN_SAMPLES = 10
STABILITY_MIN_CELLS = 8
OBSERVATION_NAME = "observation"

# the closed usage words
MISSING_REFERENCE = "missing_reference"
DUPLICATE_REFERENCE_NAME = "duplicate_reference_name"
INVALID_REFERENCE_SPEC = "invalid_reference_spec"
DECLARED_NOT_IN_REFERENCES = "declared_not_in_references"
INVALID_THRESHOLD = "invalid_threshold"
LINT_NEEDS_BATTERY = "lint_needs_battery"
AGAINST_NEEDS_OBSERVATION = "against_needs_observation"
OUTPUT_EXISTS = "output_exists"
SAMPLE_OUT_OF_RANGE = "sample_out_of_range"
BAD_TEMPLATE = "bad_template"
BAD_PATH = "bad_path"
ID_TEMPLATE_REQUIRED = "id_template_required"
ID_FIELD_REQUIRED = "id_field_required"


class UsageError(Exception):
    """A usage problem, carrying exactly one closed usage word."""

    def __init__(self, word):
        super().__init__(word)
        self.word = word


def emit(text):
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.flush()


def command_battery(format_name):
    raw = bundled_battery_bytes()
    if format_name == "json":
        emit(raw.decode("utf-8"))
        return 0
    battery = build_battery(json.loads(raw.decode("utf-8")))
    lines = ["battery %s" % BATTERY_NAME]
    for cell_id, prompt in battery:
        lines.append("%s %s" % (cell_id, prompt))
    emit("\n".join(lines) + "\n")
    return 0


def file_sha(path):
    """The base file name and the sha256 of one input file."""
    data = Path(path).read_bytes()
    return {"file": Path(path).name,
            "sha256": hashlib.sha256(data).hexdigest()}


def input_entry(path, name, role):
    return dict(file_sha(path), role=role, name=name)


def parse_references(specs):
    """NAME=FILE pairs, in order, with the closed usage words."""
    names = []
    paths = {}
    for spec in specs:
        name, separator, value = spec.partition("=")
        if not separator or not name or not value:
            raise UsageError(INVALID_REFERENCE_SPEC)
        if name in names:
            raise UsageError(DUPLICATE_REFERENCE_NAME)
        names.append(name)
        paths[name] = value
    if not names:
        raise UsageError(MISSING_REFERENCE)
    return names, paths


def format_signed(value):
    """Six decimals with an explicit sign for every nonzero value."""
    if value > 0:
        return "+" + format6(value)
    if value < 0:
        return "-" + format6(-value)
    return format6(value)


def is_collected_on(text):
    """True when the text is a real calendar date, written YYYY-MM-DD
    with ASCII digits."""
    if (len(text) != 10 or text[4] != "-" or text[7] != "-"
            or not text[:4].isdigit() or not text[5:7].isdigit()
            or not text[8:].isdigit()):
        return False
    if any(character not in "0123456789"
           for character in text[:4] + text[5:7] + text[8:]):
        return False
    year, month, day = int(text[:4]), int(text[5:7]), int(text[8:])
    if not 1 <= month <= 12:
        return False
    lengths = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    limit = lengths[month - 1]
    if month == 2 and year % 4 == 0 and (year % 100 != 0 or year % 400 == 0):
        limit = 29
    return 1 <= day <= limit


def open_new_output(path):
    """A new binary handle for the output file; an existing file is never
    overwritten."""
    try:
        return open(path, "xb")
    except FileExistsError:
        raise UsageError(OUTPUT_EXISTS)
    except OSError:
        raise FormatError(UNREADABLE_FILE)


def command_plan(args):
    # the usage checks come first: the count, the template, the output
    if args.samples < 1:
        raise UsageError(INVALID_THRESHOLD)
    id_template = args.id_template
    if id_template is not None and not template_is_valid(id_template):
        raise UsageError(BAD_TEMPLATE)
    if args.output is not None and Path(args.output).exists():
        raise UsageError(OUTPUT_EXISTS)
    cells, _entry = load_battery(args.battery)
    ordered = sorted(cells, key=lambda entry: entry[0])
    if args.missing is None:
        lines = plan_lines(ordered, args.samples, args.order, id_template)
    else:
        present = set()
        for cell, index, _answer in load_observation_entries(args.missing):
            present.add((cell, index))
        for cell in sorted(set(cell for cell, _index in present)):
            if cell not in set(cell_id for cell_id, _prompt in ordered):
                raise UsageError(UNKNOWN_CELL)
        if any(index >= args.samples for _cell, index in present):
            raise UsageError(SAMPLE_OUT_OF_RANGE)
        lines = missing_plan_lines(ordered, args.samples, present,
                                   args.order, id_template)
    if args.output is None:
        for line in lines:
            emit(line)
        return 0
    with open_new_output(args.output) as handle:
        for line in lines:
            handle.write(line.encode("utf-8"))
    return 0


def command_import(args):
    # the usage checks come first: the count, the date, the output target,
    # and the shape of the new options
    if args.samples is not None and args.samples < 1:
        raise UsageError(INVALID_THRESHOLD)
    if not is_collected_on(args.collected_on):
        raise UsageError(INVALID_THRESHOLD)
    if Path(args.output).exists():
        raise UsageError(OUTPUT_EXISTS)
    id_field = args.id_field
    id_template = args.id_template
    answer_path = args.answer_path
    if id_field is not None and id_template is None:
        raise UsageError(ID_TEMPLATE_REQUIRED)
    if id_template is not None and id_field is None:
        raise UsageError(ID_FIELD_REQUIRED)
    if id_template is not None and not template_is_valid(id_template):
        raise UsageError(BAD_TEMPLATE)
    path_parts = None
    if answer_path is not None:
        path_parts = parse_path(answer_path)
        if path_parts is None:
            raise UsageError(BAD_PATH)
    id_parser = compile_id_template(id_template) if id_template else None
    cells, _entry = load_battery(args.battery)
    battery_ids = set(cell_id for cell_id, _prompt in cells)
    prompts = dict(cells)
    raw = read_bytes(args.responses)
    entries = []
    bad = []
    id_unparsable = []
    answer_missing_lines = []
    answer_not_text_lines = []
    for number, line in split_json_lines(raw):
        if line is None:
            bad.append(number)
            continue
        try:
            value = json.loads(line)
        except ValueError:
            bad.append(number)
            continue
        if id_parser is not None:
            # the id field carries the cell and the sample
            if not isinstance(value, dict) or id_field not in value:
                id_unparsable.append(number)
                continue
            id_value = value[id_field]
            if not isinstance(id_value, str):
                id_unparsable.append(number)
                continue
            parsed = id_parser(id_value)
            if parsed is None:
                id_unparsable.append(number)
                continue
            cell, sample = parsed
            prompt = None
            if answer_path is not None:
                answer, status = extract_answer(value, path_parts)
                if status == ANSWER_MISSING:
                    answer_missing_lines.append(number)
                    continue
                if status == ANSWER_NOT_TEXT:
                    answer_not_text_lines.append(number)
                    continue
            else:
                if not isinstance(value, dict) or "answer" not in value:
                    bad.append(number)
                    continue
                answer = value["answer"]
                if not isinstance(answer, str):
                    bad.append(number)
                    continue
                prompt = value.get("prompt")
                if prompt is not None and not isinstance(prompt, str):
                    bad.append(number)
                    continue
            if args.samples is not None and sample >= args.samples:
                bad.append(number)
                continue
            record = (cell, sample, answer, prompt)
        else:
            record = parse_response(line)
            if record is None:
                bad.append(number)
                continue
            if args.samples is not None and record[1] >= args.samples:
                bad.append(number)
                continue
        entries.append((number, record))
    if args.samples is not None:
        expected = args.samples
    else:
        known = [record[1] for _number, record in entries
                 if record[0] in battery_ids]
        if not known:
            # the expected range cannot be derived from an empty set of
            # known responses; the count must be declared
            raise UsageError(INVALID_THRESHOLD)
        expected = max(known) + 1
    seen = set()
    present = {}
    unknown = set()
    duplicates = set()
    mismatched = set()
    empties = set()
    for _number, (cell, sample, answer, prompt) in entries:
        if cell not in battery_ids:
            unknown.add(cell)
        elif (cell, sample) in seen:
            duplicates.add((cell, sample))
        else:
            seen.add((cell, sample))
            if prompt is not None and prompt != prompts[cell]:
                mismatched.add((cell, sample))
            elif not is_importable(answer):
                empties.add((cell, sample))
            else:
                present[(cell, sample)] = answer

    def missing_lines():
        for cell_id in sorted(battery_ids):
            for index in range(expected):
                if (cell_id, index) not in seen:
                    yield "%s %s %d\n" % (MISSING_RESPONSE, cell_id, index)

    def finding_lines():
        for number in sorted(bad):
            yield "%s %d\n" % (BAD_LINE, number)
        for number in sorted(id_unparsable):
            yield "%s %d\n" % (ID_UNPARSABLE, number)
        for number in sorted(answer_missing_lines):
            yield "%s %d\n" % (ANSWER_MISSING, number)
        for number in sorted(answer_not_text_lines):
            yield "%s %d\n" % (ANSWER_NOT_TEXT, number)
        for cell in sorted(unknown):
            yield "%s %s\n" % (UNKNOWN_CELL, cell)
        for cell, sample in sorted(duplicates):
            yield "%s %s %d\n" % (DUPLICATE_RESPONSE, cell, sample)
        for cell, sample in sorted(mismatched):
            yield "%s %s %d\n" % (PROMPT_MISMATCH, cell, sample)
        for cell, sample in sorted(empties):
            yield "%s %s %d\n" % (EMPTY_ANSWER, cell, sample)

    blocking = bool(bad or id_unparsable or answer_missing_lines
                    or answer_not_text_lines or unknown or duplicates
                    or mismatched or empties)
    missing_found = any((cell, index) not in seen
                        for cell in battery_ids
                        for index in range(expected))
    if blocking or (missing_found and not args.allow_partial):
        for line in finding_lines():
            emit(line)
        for line in missing_lines():
            emit(line)
        return 1
    if args.allow_partial:
        for line in missing_lines():
            emit(line)
    document = observation_document(present, args.label, args.collected_on)
    text = json.dumps(document, ensure_ascii=True, indent=2) + "\n"
    with open_new_output(args.output) as handle:
        handle.write(text.encode("utf-8"))
    emit("imported: %d cells, %d samples (%s)\n"
         % (len(set(cell for cell, _sample in present)), len(present),
            args.output))
    return 0


def command_merge(args):
    # the usage checks come first: the count, the date, the output target
    if len(args.inputs) < 2:
        raise UsageError(INVALID_THRESHOLD)
    if not is_collected_on(args.collected_on):
        raise UsageError(INVALID_THRESHOLD)
    if Path(args.output).exists():
        raise UsageError(OUTPUT_EXISTS)
    present = {}
    shared = set()
    for path in args.inputs:
        for cell, index, answer in load_observation_entries(path):
            slot = (cell, index)
            if slot in present or slot in shared:
                shared.add(slot)
            else:
                present[slot] = answer
    overlapping = ["%s %s %d\n" % (OVERLAPPING_SAMPLE, cell, index)
                   for cell, index in sorted(shared)]
    holes = []
    by_cell = {}
    for cell, index in present:
        by_cell.setdefault(cell, []).append(index)
    for cell in sorted(by_cell):
        have = set(by_cell[cell])
        for index in range(max(have) + 1):
            if index not in have:
                holes.append((cell, index))
    missing = ["%s %s %d\n" % (MISSING_RESPONSE, cell, index)
               for cell, index in holes]
    blocked = bool(shared) or (bool(holes) and not args.allow_partial)
    if blocked or holes:
        emit("".join(overlapping + missing))
    if blocked:
        return 1
    document = observation_document(present, args.label, args.collected_on)
    text = json.dumps(document, ensure_ascii=True, indent=2) + "\n"
    with open_new_output(args.output) as handle:
        handle.write(text.encode("utf-8"))
    emit("merged: %d cells, %d samples (%s)\n"
         % (len(set(cell for cell, _sample in present)), len(present),
            args.output))
    return 0


def load_battery(spec):
    """A battery from the bundled name or from a file: (cells, entry)."""
    if spec == BATTERY_NAME:
        raw = bundled_battery_bytes()
        return build_battery(json.loads(raw.decode("utf-8"))), {
            "name": BATTERY_NAME,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
    raw = read_bytes(spec)
    return build_battery(parse_json(raw)), {
        "name": Path(spec).name,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def top_cell_entries(result, observation, declared_record, declared_name,
                     count):
    """The cells with the largest distance to the declared reference.

    The order is the distance, descending, with equal distances in
    ascending cell id order; the noise_ref value is the cell noise of the
    declared reference.
    """
    declared = next(entry for entry in result["references"]
                    if entry["name"] == declared_name)
    cells = result["cells"]
    ordered = sorted(
        cells, key=lambda cell: (-declared["per_cell"][cell], cell))
    total = len(cells)
    return [{"cell": cell,
             "distance": declared["per_cell"][cell],
             "contribution": declared["per_cell"][cell] / total,
             "noise_obs": cell_noise(observation.cells, cell),
             "noise_ref": cell_noise(declared_record.cells, cell)}
            for cell in ordered[:count]]


def compare_text(result, margin=None, top=None, declared_name=None):
    lines = ["common cells: %d" % len(result["cells"])]
    if result["status"] == TOO_FEW:
        lines.append("status: %s" % TOO_FEW)
        lines.append("nearest: %s" % TOO_FEW)
        return "\n".join(lines) + "\n"
    lines.append("s_obs: %s" % format6(result["s_obs"]))
    for entry in result["references"]:
        lines.append("reference %s: distance %s s_ref %s rank %d"
                     % (entry["name"], format6(entry["distance"]),
                        format6(entry["noise"]), entry["rank"]))
    if margin:
        lines.append("margin: %s %s %s"
                     % (margin["next"], format_signed(margin["value"]),
                        margin["word"]))
    if top:
        lines.append("top cells (declared %s):" % declared_name)
        for entry in top:
            lines.append(
                "%s distance %s contribution %s noise_obs %s noise_ref %s"
                % (entry["cell"], format6(entry["distance"]),
                   format6(entry["contribution"]),
                   format6(entry["noise_obs"]),
                   format6(entry["noise_ref"])))
    lines.append("status: %s" % result["status"])
    lines.append("nearest: %s" % result["nearest"])
    return "\n".join(lines) + "\n"


def compare_json(result, inputs, margin=None, top=None, noise_obs=None,
                 noise_ref=None):
    document = {
        "probe_version": 1,
        "inputs": inputs,
        "min_samples": result["min_samples"],
        "min_cells": result["min_cells"],
        "common_cells": len(result["cells"]),
        "status": result["status"],
        "nearest": result["nearest"],
    }
    if result["status"] != TOO_FEW:
        document["s_obs"] = format6(result["s_obs"])
        document["references"] = [
            {"name": entry["name"],
             "distance": format6(entry["distance"]),
             "s_ref": format6(entry["noise"]),
             "rank": entry["rank"]}
            for entry in result["references"]
        ]
        document["per_cell"] = [
            {"cell": cell,
             "noise_obs": format6(noise_obs[cell]),
             "noise_ref": {name: format6(noise_ref[name][cell])
                           for name in noise_ref},
             "distances": {entry["name"]: format6(entry["per_cell"][cell])
                           for entry in result["references"]}}
            for cell in result["cells"]
        ]
        if margin:
            document["margin"] = {
                "next": margin["next"],
                "next_distance": format6(margin["next_distance"]),
                "value": format_signed(margin["value"]),
                "word": margin["word"],
            }
        if top:
            document["top_cells"] = [
                {"cell": entry["cell"],
                 "distance": format6(entry["distance"]),
                 "contribution": format6(entry["contribution"]),
                 "noise_obs": format6(entry["noise_obs"]),
                 "noise_ref": format6(entry["noise_ref"])}
                for entry in top
            ]
    return json.dumps(document, ensure_ascii=True, indent=2,
                      sort_keys=True) + "\n"


def command_compare(args):
    names, paths = parse_references(args.reference)
    if args.declare not in names:
        raise UsageError(DECLARED_NOT_IN_REFERENCES)
    if args.min_samples < 1 or args.min_cells < 1 or args.top < 0:
        raise UsageError(INVALID_THRESHOLD)
    observation = load_observation(args.observation)
    references = []
    for name in names:
        reference = load_observation(paths[name])
        reference.name = name
        references.append(reference)
    result = compare(observation, references, args.declare,
                     args.min_samples, args.min_cells)
    inputs = [input_entry(args.observation, OBSERVATION_NAME, "observation")]
    for name in names:
        inputs.append(input_entry(paths[name], name, "reference"))
    margin = None
    top = []
    noise_obs = {}
    noise_ref = {}
    if result["status"] != TOO_FEW:
        margin = margin_of(result, args.declare)
        noise_obs = {cell: cell_noise(observation.cells, cell)
                     for cell in result["cells"]}
        records = {reference.name: reference for reference in references}
        noise_ref = {name: {cell: cell_noise(records[name].cells, cell)
                            for cell in result["cells"]}
                     for name in names}
        if args.top > 0:
            top = top_cell_entries(result, observation,
                                   records[args.declare], args.declare,
                                   args.top)
    if args.format == "json":
        emit(compare_json(result, inputs, margin, top, noise_obs, noise_ref))
    else:
        emit(compare_text(result, margin, top, args.declare))
    if result["status"] == TOO_FEW:
        return 2
    if (result["status"] == WITHIN
            and result["nearest"] == NEAREST_DECLARED):
        return 0
    return 1


def command_validate(args):
    kind, cells, samples = validate_file(args.file)
    lint = []
    against = []
    battery_cells = None
    battery_entry = None
    if args.against is not None:
        if kind != "observation":
            raise UsageError(AGAINST_NEEDS_OBSERVATION)
        battery_cells, battery_entry = load_battery(args.against)
        observation = load_observation(args.file)
        against = against_findings(observation.cells,
                                   [cell for cell, _ in battery_cells])
    if args.lint:
        if args.against is None:
            if kind != "battery":
                raise UsageError(LINT_NEEDS_BATTERY)
            battery_cells, battery_entry = load_battery(args.file)
        lint = lint_battery(battery_cells)
    lines = []
    if kind == "observation":
        lines.append("format_ok: observation (%d cells, %d samples)"
                     % (cells, samples))
    else:
        lines.append("format_ok: battery (%d cells)" % cells)
    for first, second, word, value in lint:
        if value is None:
            lines.append("%s %s %s" % (word, first, second))
        else:
            lines.append("%s %s %s %s"
                         % (word, first, second, format6(value)))
    for cell_id, word in against:
        lines.append("%s %s" % (word, cell_id))
    if args.format == "json":
        document = {
            "probe_version": 1,
            "command": "validate",
            "input": file_sha(args.file),
            "kind": kind,
            "cells": cells,
            "samples": samples,
        }
        if battery_entry is not None:
            document["battery"] = battery_entry
        if args.lint:
            document["lint"] = [
                {"word": word, "cells": [first, second]}
                if value is None else
                {"word": word, "cells": [first, second],
                 "jaccard": format6(value)}
                for first, second, word, value in lint]
        if args.against is not None:
            document["against"] = [{"word": word, "cell": cell}
                                   for cell, word in against]
        emit(json.dumps(document, ensure_ascii=True, indent=2,
                        sort_keys=True) + "\n")
    else:
        emit("\n".join(lines) + "\n")
    return 1 if (lint or against) else 0


def mode_share(data):
    """The share of the most frequent answer, as an exact fraction."""
    return Fraction(max(data.counts.values()), data.total)


def command_stability(args):
    if args.min_samples < 1 or args.min_cells < 1 or args.top < 0:
        raise UsageError(INVALID_THRESHOLD)
    observation = load_observation(args.file)
    targets = sorted(cell for cell, data in observation.cells.items()
                     if data.total >= args.min_samples)
    measured = len(targets) >= args.min_cells
    lines = ["cells: %d" % len(targets)]
    per_cell = []
    top = []
    noise = None
    if measured:
        noise = parity_noise(observation.cells, targets)
        lines.append("noise: %s" % format6(noise))
        per_cell = [{"cell": cell,
                     "noise": format6(cell_noise(observation.cells, cell)),
                     "mode_share": format6(mode_share(observation.cells[cell])),
                     "distinct": len(observation.cells[cell].counts),
                     "samples": observation.cells[cell].total}
                    for cell in targets]
        if args.top > 0:
            ordered = sorted(
                targets,
                key=lambda cell: (-cell_noise(observation.cells, cell),
                                  cell))
            top = ordered[:args.top]
            lines.append("top cells:")
            entries = {entry["cell"]: entry for entry in per_cell}
            for cell in top:
                entry = entries[cell]
                lines.append(
                    "%s noise %s mode_share %s distinct %d samples %d"
                    % (cell, entry["noise"], entry["mode_share"],
                       entry["distinct"], entry["samples"]))
        lines.append("status: %s" % MEASURED)
    else:
        lines.append("status: %s" % TOO_FEW)
    if args.format == "json":
        document = {
            "probe_version": 1,
            "command": "stability",
            "input": file_sha(args.file),
            "min_samples": args.min_samples,
            "min_cells": args.min_cells,
            "cells": len(targets),
            "status": MEASURED if measured else TOO_FEW,
            "per_cell": per_cell,
        }
        if measured:
            document["noise"] = format6(noise)
        emit(json.dumps(document, ensure_ascii=True, indent=2,
                        sort_keys=True) + "\n")
    else:
        emit("\n".join(lines) + "\n")
    return 0 if measured else 2


def coverage_text(results, names):
    lines = []
    for name, result in zip(names, results):
        if result["cells"] == 0:
            lines.append("reference %s: cells 0 samples none "
                         "unseen_samples none unseen_share none" % name)
        else:
            lines.append("reference %s: cells %d samples %d "
                         "unseen_samples %d unseen_share %s"
                         % (name, result["cells"], result["samples"],
                            result["unseen_samples"],
                            format6(result["unseen_share"])))
            for cell in result["per_cell"]:
                lines.append("cell %s reference %s unseen %d of %d "
                             "share %s"
                             % (cell["cell"], name, cell["unseen"],
                                cell["samples"], format6(cell["share"])))
    return "\n".join(lines) + "\n"


def coverage_json(results, names, inputs):
    references = []
    for name, result in zip(names, results):
        if result["cells"] == 0:
            references.append({
                "name": name, "cells": 0, "samples": None,
                "unseen_samples": None, "unseen_share": None,
                "per_cell": []})
        else:
            references.append({
                "name": name, "cells": result["cells"],
                "samples": result["samples"],
                "unseen_samples": result["unseen_samples"],
                "unseen_share": format6(result["unseen_share"]),
                "per_cell": [
                    {"cell": cell["cell"], "unseen": cell["unseen"],
                     "samples": cell["samples"],
                     "share": format6(cell["share"])}
                    for cell in result["per_cell"]]})
    document = {
        "probe_version": 1,
        "command": "coverage",
        "inputs": inputs,
        "references": references,
    }
    return json.dumps(document, ensure_ascii=False, indent=2,
                      sort_keys=True) + "\n"


def command_coverage(args):
    names, paths = parse_references(args.reference)
    observation = load_observation(args.observation)
    references = []
    for name in names:
        reference = load_observation(paths[name])
        reference.name = name
        references.append(reference)
    inputs = [input_entry(args.observation, OBSERVATION_NAME, "observation")]
    for name in names:
        inputs.append(input_entry(paths[name], name, "reference"))
    results = [coverage(observation, reference) for reference in references]
    if args.format == "json":
        emit(coverage_json(results, names, inputs))
    else:
        emit(coverage_text(results, names))
    return 0


def series_row_text(position, path, label, collected, result, margin,
                    declared_name, gaps=False, room=None, room_change=None):
    prefix = "row %d %s label=%s collected_on=%s" % (
        position, Path(path).name,
        label if label is not None else "-",
        collected if collected is not None else "-")
    if result["status"] == TOO_FEW:
        row = "%s status %s" % (prefix, TOO_FEW)
        if gaps:
            row += " room none room_change none"
        return row
    declared = next(entry for entry in result["references"]
                    if entry["name"] == declared_name)
    row = ("%s common_cells %d s_obs %s distance %s s_ref %s status %s "
           "nearest %s"
           % (prefix, len(result["cells"]), format6(result["s_obs"]),
              format6(declared["distance"]), format6(declared["noise"]),
              result["status"], result["nearest"]))
    if margin:
        row += " margin %s %s" % (format_signed(margin["value"]),
                                  margin["word"])
    if gaps:
        row += " room %s" % format_signed(room)
        if room_change is None:
            row += " room_change none"
        else:
            row += " room_change %s" % format_signed(room_change)
    return row


def series_row_json(position, path, label, collected, result, margin,
                    declared_name, gaps=False, room=None, room_change=None):
    row = {"index": position, "file": Path(path).name,
           "label": label, "collected_on": collected}
    if result["status"] == TOO_FEW:
        row["common_cells"] = len(result["cells"])
        row["status"] = TOO_FEW
        row["nearest"] = TOO_FEW
        if gaps:
            row["room"] = None
            row["room_change"] = None
        return row
    declared = next(entry for entry in result["references"]
                    if entry["name"] == declared_name)
    row["common_cells"] = len(result["cells"])
    row["status"] = result["status"]
    row["nearest"] = result["nearest"]
    row["s_obs"] = format6(result["s_obs"])
    row["distance"] = format6(declared["distance"])
    row["s_ref"] = format6(declared["noise"])
    if margin:
        row["margin"] = {
            "next": margin["next"],
            "next_distance": format6(margin["next_distance"]),
            "value": format_signed(margin["value"]),
            "word": margin["word"],
        }
    if gaps:
        row["room"] = format_signed(room)
        if room_change is None:
            row["room_change"] = None
        else:
            row["room_change"] = format_signed(room_change)
    return row


def command_series(args):
    names, paths = parse_references(args.reference)
    if args.declare not in names:
        raise UsageError(DECLARED_NOT_IN_REFERENCES)
    if args.min_samples < 1 or args.min_cells < 1:
        raise UsageError(INVALID_THRESHOLD)
    # everything is loaded before anything is printed: a format error
    # leaves the output empty
    observations = []
    labels = []
    for path in args.observation:
        raw = read_bytes(path)
        document = parse_json(raw)
        observations.append(build_observation(document))
        meta = document.get("meta") or {}
        labels.append((meta.get("label"), meta.get("collected_on")))
    references = []
    for name in names:
        reference = load_observation(paths[name])
        reference.name = name
        references.append(reference)
    inputs = []
    for path in args.observation:
        entry = file_sha(path)
        inputs.append({"role": "observation", "name": entry["file"],
                       "file": entry["file"], "sha256": entry["sha256"]})
    for name in names:
        inputs.append(input_entry(paths[name], name, "reference"))
    text_rows = []
    json_rows = []
    saw_too_few = False
    saw_other = False
    prev_room = None
    for position, path in enumerate(args.observation, 1):
        result = compare(observations[position - 1], references,
                         args.declare, args.min_samples, args.min_cells)
        margin = (margin_of(result, args.declare)
                  if result["status"] != TOO_FEW else None)
        room = None
        room_change = None
        if args.gaps:
            room = room_of(result, args.declare)
            if room is not None:
                if prev_room is not None:
                    room_change = room - prev_room
                prev_room = room
            else:
                prev_room = None
        label, collected = labels[position - 1]
        text_rows.append(series_row_text(position, path, label, collected,
                                         result, margin, args.declare,
                                         args.gaps, room, room_change))
        json_rows.append(series_row_json(position, path, label, collected,
                                         result, margin, args.declare,
                                         args.gaps, room, room_change))
        if result["status"] == TOO_FEW:
            saw_too_few = True
        elif (result["status"] != WITHIN
                or result["nearest"] != NEAREST_DECLARED):
            saw_other = True
    if args.format == "json":
        document = {
            "probe_version": 1,
            "command": "series",
            "declared": args.declare,
            "inputs": inputs,
            "rows": json_rows,
        }
        emit(json.dumps(document, ensure_ascii=True, indent=2,
                        sort_keys=True) + "\n")
    else:
        emit("\n".join(text_rows) + "\n")
    if saw_too_few:
        return 2
    return 1 if saw_other else 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="sieve-probe",
        description="Measure how close a distribution of one-word answers "
                    "stays to declared reference distributions. Collects "
                    "nothing: no network, no keys, no dependencies.")
    parser.add_argument("--version", action="version",
                        version="sieve-probe %s" % __version__)
    commands = parser.add_subparsers(dest="command", metavar="command",
                                     required=True)
    battery = commands.add_parser(
        "battery", help="print the bundled battery public-1")
    battery.add_argument("--format", choices=["text", "json"],
                         default="text")
    validate = commands.add_parser(
        "validate", help="check one observation or battery file")
    validate.add_argument("file")
    validate.add_argument("--lint", action="store_true",
                          help="compare the prompts of a battery")
    validate.add_argument("--against", metavar="BATTERY",
                          help="compare the cell ids of an observation with "
                               "a battery (public-1 or a battery file)")
    validate.add_argument("--format", choices=["text", "json"],
                          default="text")
    compare_parser = commands.add_parser(
        "compare",
        help="compare one recording with one or more references")
    compare_parser.add_argument("observation")
    compare_parser.add_argument("--reference", action="append", default=[],
                                metavar="NAME=FILE")
    compare_parser.add_argument("--declare", required=True, metavar="NAME")
    compare_parser.add_argument("--min-samples", type=int,
                                default=MIN_SAMPLES, metavar="N")
    compare_parser.add_argument("--min-cells", type=int, default=MIN_CELLS,
                                metavar="N")
    compare_parser.add_argument("--top", type=int, default=0, metavar="N",
                                help="list the N cells with the largest "
                                     "distance to the declared reference")
    compare_parser.add_argument("--format", choices=["text", "json"],
                                default="text")
    stability = commands.add_parser(
        "stability",
        help="measure the noise of one recording without references")
    stability.add_argument("file")
    stability.add_argument("--min-samples", type=int,
                           default=STABILITY_MIN_SAMPLES, metavar="N")
    stability.add_argument("--min-cells", type=int,
                           default=STABILITY_MIN_CELLS, metavar="N")
    stability.add_argument("--top", type=int, default=0, metavar="N")
    stability.add_argument("--format", choices=["text", "json"],
                          default="text")
    series = commands.add_parser(
        "series",
        help="arrange several recordings, in the given order, as compare "
             "rows against the same references")
    series.add_argument("observation", nargs="+", metavar="OBS")
    series.add_argument("--reference", action="append", default=[],
                        metavar="NAME=FILE")
    series.add_argument("--declare", required=True, metavar="NAME")
    series.add_argument("--min-samples", type=int, default=MIN_SAMPLES,
                        metavar="N")
    series.add_argument("--min-cells", type=int, default=MIN_CELLS,
                        metavar="N")
    series.add_argument("--format", choices=["text", "json"], default="text")
    series.add_argument("--gaps", action="store_true",
                        help="append the allowance slack (room) and its "
                             "row-to-row change to every row")
    coverage_parser = commands.add_parser(
        "coverage",
        help="count the observation samples whose answer never appears "
             "in each reference, on the shared cells")
    coverage_parser.add_argument("observation", metavar="OBS")
    coverage_parser.add_argument("--reference", action="append",
                                 default=[], metavar="NAME=FILE")
    coverage_parser.add_argument("--format", choices=["text", "json"],
                                 default="text")
    plan = commands.add_parser(
        "plan",
        help="print one request line per sample, from a battery")
    plan.add_argument("battery", metavar="BATTERY",
                      help="a battery file or the bundled public-1")
    plan.add_argument("--samples", type=int, required=True, metavar="N",
                      help="the number of samples per cell")
    plan.add_argument("--order", choices=["cell", "round"], default="cell",
                      help="cell: cell by cell (the default); round: "
                           "sample 0 of every cell first")
    plan.add_argument("--missing", default=None, metavar="PARTIAL",
                      help="print only the request lines a partial "
                           "recording lacks (an observation file that "
                           "may carry gaps)")
    plan.add_argument("--id-template", default=None, metavar="TEMPLATE",
                      help="add an id column to each request line, "
                           "derived from {cell} and {sample}")
    plan.add_argument("-o", "--output", default=None, metavar="FILE",
                      help="write the lines to a new file instead of the "
                           "standard output")
    import_parser = commands.add_parser(
        "import",
        help="turn collected response lines into an observation file")
    import_parser.add_argument("responses", metavar="RESPONSES",
                               help="the collected responses, one per line")
    import_parser.add_argument("--battery", required=True, metavar="BATTERY",
                               help="a battery file or the bundled public-1")
    import_parser.add_argument("--label", required=True, metavar="LABEL",
                               help="the label the observation file carries")
    import_parser.add_argument("--collected-on", required=True,
                               dest="collected_on", metavar="YYYY-MM-DD",
                               help="the collection date, as YYYY-MM-DD")
    import_parser.add_argument("-o", "--output", required=True,
                               metavar="FILE",
                               help="the observation file to write (a new "
                                    "file; nothing is overwritten)")
    import_parser.add_argument("--samples", type=int, default=None,
                               metavar="N",
                               help="the expected samples per cell (the "
                                    "default: one more than the largest "
                                    "sample number in the responses)")
    import_parser.add_argument("--allow-partial", action="store_true",
                               dest="allow_partial",
                               help="write the file when responses are only "
                                    "missing, never when any is wrong")
    import_parser.add_argument("--id-field", default=None, metavar="NAME",
                               help="read the cell and the sample from "
                                    "this field, via --id-template")
    import_parser.add_argument("--id-template", default=None,
                               metavar="TEMPLATE",
                               help="the template that turns the id field "
                                    "back into {cell} and {sample}")
    import_parser.add_argument("--answer-path", default=None,
                               metavar="PATH",
                               help="a dotted path to the answer string "
                                    "inside each response line")
    merge_parser = commands.add_parser(
        "merge",
        help="join the pieces of a collection into one observation file")
    merge_parser.add_argument("inputs", nargs="+", metavar="INPUT",
                              help="the observation files to join, two or "
                                   "more (each may carry gaps)")
    merge_parser.add_argument("--label", required=True, metavar="LABEL",
                              help="the label the merged file carries")
    merge_parser.add_argument("--collected-on", required=True,
                              dest="collected_on", metavar="YYYY-MM-DD",
                              help="the collection date, as YYYY-MM-DD")
    merge_parser.add_argument("-o", "--output", required=True,
                              metavar="FILE",
                              help="the observation file to write (a new "
                                   "file; nothing is overwritten)")
    merge_parser.add_argument("--allow-partial", action="store_true",
                              dest="allow_partial",
                              help="write the file when samples are only "
                                   "missing, never when two inputs share one")
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    try:
        if args.command == "battery":
            return command_battery(args.format)
        if args.command == "validate":
            return command_validate(args)
        if args.command == "plan":
            return command_plan(args)
        if args.command == "import":
            return command_import(args)
        if args.command == "merge":
            return command_merge(args)
        if args.command == "stability":
            return command_stability(args)
        if args.command == "coverage":
            return command_coverage(args)
        if args.command == "series":
            return command_series(args)
        return command_compare(args)
    except FormatError as error:
        emit("format_error: %s\n" % error.word)
        return 2
    except UsageError as error:
        sys.stderr.write("usage_error: %s\n" % error.word)
        return 2


if __name__ == "__main__":
    sys.exit(main())
