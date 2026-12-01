"""The command line of sieve-probe: battery, validate and compare.

Exit codes: 0 = the observation sits within the allowance with the declared
reference nearest; 1 = any other observation result; 2 = a usage error, a
format error, or too few samples. The output carries counts, distances,
hashes and closed words only; no answer string is ever printed. Everything
is written as UTF-8 bytes, so the output does not depend on the locale.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from . import __version__
from .engine import compare
from .fixedmath import format6
from .inputs import (FormatError, build_battery, load_observation,
                     validate_file)
from .publicdata import BATTERY_NAME, bundled_battery_bytes

MIN_SAMPLES = 20
MIN_CELLS = 8
OBSERVATION_NAME = "observation"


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


def command_validate(path):
    kind, cells, samples = validate_file(path)
    if kind == "observation":
        emit("format_ok: observation (%d cells, %d samples)\n"
             % (cells, samples))
    else:
        emit("format_ok: battery (%d cells)\n" % cells)
    return 0


def parse_references(specs):
    """NAME=FILE pairs, in order, with the closed usage words."""
    names = []
    paths = {}
    for spec in specs:
        name, separator, value = spec.partition("=")
        if not separator or not name or not value:
            raise UsageError("invalid_reference_spec")
        if name in names:
            raise UsageError("duplicate_reference_name")
        names.append(name)
        paths[name] = value
    if not names:
        raise UsageError("missing_reference")
    return names, paths


def input_entry(path, name, role):
    data = Path(path).read_bytes()
    return {"role": role, "name": name, "file": Path(path).name,
            "sha256": hashlib.sha256(data).hexdigest()}


def compare_text(result):
    lines = ["common cells: %d" % len(result["cells"])]
    if result["status"] == "too_few_samples":
        lines.append("status: too_few_samples")
        lines.append("nearest: too_few_samples")
        return "\n".join(lines) + "\n"
    lines.append("s_obs: %s" % format6(result["s_obs"]))
    for entry in result["references"]:
        lines.append("reference %s: distance %s s_ref %s rank %d"
                     % (entry["name"], format6(entry["distance"]),
                        format6(entry["noise"]), entry["rank"]))
    lines.append("status: %s" % result["status"])
    lines.append("nearest: %s" % result["nearest"])
    return "\n".join(lines) + "\n"


def compare_json(result, inputs):
    document = {
        "probe_version": 1,
        "inputs": inputs,
        "min_samples": result["min_samples"],
        "min_cells": result["min_cells"],
        "common_cells": len(result["cells"]),
        "status": result["status"],
        "nearest": result["nearest"],
    }
    if result["status"] != "too_few_samples":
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
             "distances": {entry["name"]: format6(entry["per_cell"][cell])
                           for entry in result["references"]}}
            for cell in result["cells"]
        ]
    return json.dumps(document, ensure_ascii=True, indent=2,
                      sort_keys=True) + "\n"


def command_compare(args):
    names, paths = parse_references(args.reference)
    if args.declare not in names:
        raise UsageError("declared_not_in_references")
    if args.min_samples < 1 or args.min_cells < 1:
        raise UsageError("invalid_threshold")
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
    if args.format == "json":
        emit(compare_json(result, inputs))
    else:
        emit(compare_text(result))
    if result["status"] == "too_few_samples":
        return 2
    if (result["status"] == "within_noise_allowance"
            and result["nearest"] == "nearest_is_declared"):
        return 0
    return 1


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
    compare_parser.add_argument("--format", choices=["text", "json"],
                                default="text")
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    try:
        if args.command == "battery":
            return command_battery(args.format)
        if args.command == "validate":
            return command_validate(args.file)
        return command_compare(args)
    except FormatError as error:
        emit("format_error: %s\n" % error.word)
        return 2
    except UsageError as error:
        sys.stderr.write("usage_error: %s\n" % error.word)
        return 2


if __name__ == "__main__":
    sys.exit(main())
