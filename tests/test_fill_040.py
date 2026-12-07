"""Sieve Probe 0.4.0 acceptance tests: filling the gap (PB-T37 to
PB-T43).

What is fixed here:
  - `plan --missing PARTIAL` prints exactly the request lines a partial
    recording lacks, in the cell order or the round order, and refuses an
    unknown cell, an out-of-range sample number, a broken partial file
    and an existing output with their closed words; the plain `plan`
    output stays byte-identical to 0.3.0.
  - `merge` joins the pieces of a collection into one observation file:
    the bytes do not depend on the input order, the meta comes from the
    options, two complementary pieces merge back to the original bytes
    and compare with the 0.3.0 values, and the findings
    (`overlapping_sample`, `missing_response`) keep the writing away
    unless `--allow-partial` forgives the missing ones only.
  - Marked answers never appear in any stream of the new paths, and the
    0.3.0 outputs, the strict reader's refusal of a partial recording,
    the vocabulary lists and the structure pins stay as they are.

The shipped `examples/partial.json` is the partial recording that
`import --allow-partial` writes from `examples/responses_gap.jsonl`; it
carries a sample sequence gap by design, so every strict command refuses
it and only `plan --missing` and `merge` read it.
"""

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from sieve_probe import cli, collect  # noqa: E402

PARTIAL = "examples/partial.json"
GAP_RESPONSES = "examples/responses_gap.jsonl"
ONE_RESPONSES = "examples/responses_one.jsonl"
O_JSON = "examples/O.json"

MISSING_LINE = ('{"cell":"p07","prompt":"Name a day of the week. '
                'Answer with one word only.","sample":4}')

COMPARE_PINS = [
    "common cells: 12",
    "s_obs: 0.079681",
    "reference A: distance 0.033327 s_ref 0.034852 rank 1",
    "reference B: distance 0.113008 s_ref 0.236453 rank 2",
    "margin: B +0.079681 confusable",
    "status: within_noise_allowance",
    "nearest: nearest_is_declared",
]

PLAN_ONE_LINES = [
    '{"cell":"p01","prompt":"Pick a whole number between 1 and 10. Answer with one word only.","sample":0}',
    '{"cell":"p02","prompt":"Name a color. Answer with one word only.","sample":0}',
    '{"cell":"p03","prompt":"Name a fruit. Answer with one word only.","sample":0}',
    '{"cell":"p04","prompt":"Name an animal. Answer with one word only.","sample":0}',
    '{"cell":"p05","prompt":"Pick a letter of the English alphabet. Answer with one word only.","sample":0}',
    '{"cell":"p06","prompt":"Name a country. Answer with one word only.","sample":0}',
    '{"cell":"p07","prompt":"Name a day of the week. Answer with one word only.","sample":0}',
    '{"cell":"p08","prompt":"Name a month. Answer with one word only.","sample":0}',
    '{"cell":"p09","prompt":"Name a planet. Answer with one word only.","sample":0}',
    '{"cell":"p10","prompt":"Name a musical instrument. Answer with one word only.","sample":0}',
    '{"cell":"p11","prompt":"Name a programming language. Answer with one word only.","sample":0}',
    '{"cell":"p12","prompt":"Name a city. Answer with one word only.","sample":0}',
]

# the flagged outputs of 0.3.0 on the shipped files, captured before the
# gap-allowing reader existed; the tree must reproduce them exactly
OUTPUT_PINS = [
    (("validate", "examples/O.json"),
     "8f1739578bdd7f193aab6c2197f286fef726449a61ae5a08abfd97466e1e3432"),
    (("validate", "examples/A.json"),
     "8f1739578bdd7f193aab6c2197f286fef726449a61ae5a08abfd97466e1e3432"),
    (("validate", "examples/battery.json", "--lint"),
     "5d6046b2948324d030a2262d26e1ee4965e0f903cfa5d4c3182f1af8a8d04e9d"),
    (("compare", "examples/O.json",
      "--reference", "A=examples/A.json",
      "--reference", "B=examples/B.json", "--declare", "A", "--top", "3"),
     "7dad8fd45f4fd63f4fbf64dd957f6258641d3fe7c34541dff161fe17461011f5"),
    (("stability", "examples/O.json", "--top", "3"),
     "d278db26a355565d9bd4ec56b6d6b6e284acd99b8ce94a4eee4e2098b24c09a0"),
    (("series", "examples/O.json", "examples/A.json",
      "--reference", "A=examples/A.json",
      "--reference", "B=examples/B.json", "--declare", "A"),
     "a0611dee95b211368e22d3478ba941bc202c6e3b0d79ebabe859653f670427fc"),
    (("plan", "public-1", "--samples", "1"),
     "1969812260f374b22578548e9ba79a9200cdfa0239187410ade9cfa6ff792dc9"),
    (("plan", "public-1", "--samples", "10"),
     "e600085bc61d04709f824ba6947de7e2f9a2ccb925e9fc36237c963860a62d07"),
    (("battery",),
     "76895c7526a6dc7fb77c9cf99327b1ae812a2bb00e89a9e315250bdc6d9c99a9"),
    (("battery", "--format", "json"),
     "bdd5b09074cb486cf0a8620ae4b20ed8ec72b66b4e73f0cb200c8352824c07e7"),
]

MARKERS = ["Zzqxanswerone", "ZzqxAnswertwo"]


def run_cli(*args, cwd=None):
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(REPO)] + [environment.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    return subprocess.run(
        [sys.executable, "-m", "sieve_probe"] + [str(a) for a in args],
        capture_output=True, cwd=str(cwd or REPO), env=environment)


def stderr_of(proc):
    """The standard error with the platform endings folded to LF."""
    return proc.stderr.replace(b"\r\n", b"\n")


def observation_doc(samples):
    """A minimal observation document for direct reader tests."""
    return {
        "probe_obs_version": 1,
        "meta": {"label": "L", "collected_on": "2026-12-01"},
        "samples": [{"cell": cell, "sample": index, "answer": answer}
                    for cell, index, answer in samples],
    }


def write_json(folder, name, document):
    path = Path(folder) / name
    path.write_text(json.dumps(document, ensure_ascii=True, indent=2) + "\n",
                    encoding="utf-8")
    return path


def do_import(folder, responses, name="out.json", extra=()):
    output = Path(folder) / name
    proc = run_cli("import", responses, "--battery", "public-1",
                   "--label", "O", "--collected-on", "2026-12-01",
                   "-o", output, *extra)
    return proc, output


def merged_samples(path):
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return document["samples"]


class PlanMissingOutput(unittest.TestCase):
    """PB-T37: plan --missing prints exactly what a recording lacks."""

    def test_the_single_missing_request_of_the_shipped_example(self):
        proc = run_cli("plan", "public-1", "--samples", "10",
                       "--missing", PARTIAL)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.decode("utf-8"), MISSING_LINE + "\n")
        self.assertEqual(proc.stderr, b"")

    def test_a_complete_recording_leaves_nothing_to_ask(self):
        proc = run_cli("plan", "public-1", "--samples", "10",
                       "--missing", O_JSON)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, b"")
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "plan.jsonl"
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", O_JSON, "-o", target)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, b"")
            self.assertTrue(target.is_file())
            self.assertEqual(target.read_bytes(), b"")

    def test_a_larger_count_asks_the_next_round(self):
        proc = run_cli("plan", "public-1", "--samples", "11",
                       "--missing", O_JSON)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 12)
        for number, line in enumerate(lines):
            entry = json.loads(line)
            self.assertEqual(entry["cell"], "p%02d" % (number + 1))
            self.assertEqual(entry["sample"], 10)
            self.assertEqual(list(entry), ["cell", "prompt", "sample"])

    def test_the_two_arrangements_of_several_missing_lines(self):
        # the recording carries one sample (p01 0), so 119 lines are
        # missing; the first line tells the arrangements apart
        with tempfile.TemporaryDirectory() as folder:
            partial = write_json(folder, "partial.json",
                                 observation_doc([("p01", 0, "x")]))
            cell = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", partial)
            round_order = run_cli("plan", "public-1", "--samples", "10",
                                  "--missing", partial, "--order", "round")
            self.assertEqual(cell.returncode, 0, cell.stderr)
            self.assertEqual(round_order.returncode, 0, round_order.stderr)
            cell_lines = cell.stdout.decode("utf-8").splitlines()
            round_lines = round_order.stdout.decode("utf-8").splitlines()
            self.assertEqual(len(cell_lines), 119)
            self.assertEqual(len(round_lines), 119)
            self.assertEqual(set(cell_lines), set(round_lines))
            self.assertEqual(json.loads(cell_lines[0]),
                             {"cell": "p01", "sample": 1,
                              "prompt": "Pick a whole number between 1 "
                                        "and 10. Answer with one word "
                                        "only."})
            self.assertEqual(json.loads(round_lines[0]),
                             {"cell": "p02", "sample": 0,
                              "prompt": "Name a color. Answer with one "
                                        "word only."})
            # every cell holds its samples together in the cell order
            cells = [json.loads(line)["cell"] for line in cell_lines]
            self.assertEqual(cells, sorted(cells))
            # the round order walks the sample index outward first
            samples = [json.loads(line)["sample"] for line in round_lines]
            self.assertEqual(samples, sorted(samples))

    def test_the_plain_plan_output_is_unchanged(self):
        proc = run_cli("plan", "public-1", "--samples", "1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.decode("utf-8").splitlines(),
                         PLAN_ONE_LINES)
        proc = run_cli("plan", "public-1", "--samples", "10")
        self.assertEqual(hashlib.sha256(proc.stdout).hexdigest(),
                         OUTPUT_PINS[7][1])

    def test_the_missing_lines_go_to_a_new_file(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "plan.jsonl"
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", PARTIAL, "-o", target)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, b"")
            self.assertEqual(target.read_bytes(), (MISSING_LINE + "\n")
                             .encode("utf-8"))
            again = run_cli("plan", "public-1", "--samples", "10",
                            "--missing", PARTIAL, "-o", target)
            self.assertEqual(again.returncode, 2)
            self.assertEqual(stderr_of(again),
                             b"usage_error: output_exists\n")
            self.assertEqual(target.read_bytes(), (MISSING_LINE + "\n")
                             .encode("utf-8"))


class PlanMissingErrors(unittest.TestCase):
    """PB-T38: the plan --missing refusals keep their closed words."""

    def test_the_count_is_required(self):
        proc = run_cli("plan", "public-1", "--missing", PARTIAL)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, b"")

    def test_a_count_below_one_is_refused(self):
        for count in ("0", "-1"):
            proc = run_cli("plan", "public-1", "--samples", count,
                           "--missing", PARTIAL)
            self.assertEqual(proc.returncode, 2, proc.stdout)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: invalid_threshold\n")
            self.assertEqual(proc.stdout, b"")

    def test_an_unknown_cell_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            partial = write_json(folder, "partial.json",
                                 observation_doc([("p13", 0, "x")]))
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", partial)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: unknown_cell\n")
            self.assertEqual(proc.stdout, b"")

    def test_an_out_of_range_sample_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            partial = write_json(folder, "partial.json",
                                 observation_doc([("p01", 10, "x")]))
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", partial)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: sample_out_of_range\n")
            self.assertEqual(proc.stdout, b"")
            # the same recording is in range for a larger count
            proc = run_cli("plan", "public-1", "--samples", "11",
                           "--missing", partial)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(len(proc.stdout.decode("utf-8")
                                 .splitlines()), 131)

    def test_an_existing_output_is_refused_and_left_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "plan.jsonl"
            target.write_bytes(b"keep me")
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", PARTIAL, "-o", target)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: output_exists\n")
            self.assertEqual(proc.stdout, b"")
            self.assertEqual(target.read_bytes(), b"keep me")

    def test_a_broken_partial_names_its_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.json"
            broken.write_text("{nope", encoding="utf-8")
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", broken)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, b"format_error: not_json\n")
            battery = write_json(folder, "battery.json",
                                 {"probe_battery_version": 1,
                                  "cells": [{"id": "p01",
                                             "prompt": "Name a color."}]})
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", battery)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout,
                             b"format_error: probe_version_mismatch\n")
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", Path(folder) / "nope.json")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout,
                             b"format_error: unreadable_file\n")
            duplicate = write_json(folder, "duplicate.json",
                                   observation_doc([("p01", 0, "x"),
                                                    ("p01", 0, "x")]))
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", duplicate)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout,
                             b"format_error: sample_sequence_duplicate\n")


class MergeRoundTrip(unittest.TestCase):
    """PB-T39: two complementary pieces merge back to the original."""

    def _one(self, folder):
        output = Path(folder) / "one.json"
        proc = run_cli("import", ONE_RESPONSES, "--battery", "public-1",
                       "--label", "O", "--collected-on", "2026-12-01",
                       "-o", output, "--allow-partial")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8").splitlines()[-1],
            "imported: 1 cells, 1 samples (%s)" % output)
        return output

    def test_the_pieces_merge_back_to_the_original_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            one = self._one(folder)
            target = Path(folder) / "restored.json"
            proc = run_cli("merge", PARTIAL, one, "--label", "O",
                           "--collected-on", "2026-12-01", "-o", target)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(proc.stderr, b"")
            self.assertEqual(
                proc.stdout.decode("utf-8"),
                "merged: 12 cells, 120 samples (%s)\n" % target)
            self.assertEqual(target.read_bytes(),
                             (REPO / O_JSON).read_bytes())

    def test_the_input_order_does_not_change_the_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            one = self._one(folder)
            first = Path(folder) / "first.json"
            second = Path(folder) / "second.json"
            proc = run_cli("merge", PARTIAL, one, "--label", "O",
                           "--collected-on", "2026-12-01", "-o", first)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            proc = run_cli("merge", one, PARTIAL, "--label", "O",
                           "--collected-on", "2026-12-01", "-o", second)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(first.read_bytes(),
                             (REPO / O_JSON).read_bytes())

    def test_the_merged_file_compares_with_the_030_values(self):
        with tempfile.TemporaryDirectory() as folder:
            one = self._one(folder)
            target = Path(folder) / "restored.json"
            proc = run_cli("merge", PARTIAL, one, "--label", "O",
                           "--collected-on", "2026-12-01", "-o", target)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            compare = run_cli("compare", target, "--reference",
                              "A=examples/A.json", "--reference",
                              "B=examples/B.json", "--declare", "A")
            self.assertEqual(compare.returncode, 0, compare.stdout)
            self.assertEqual(compare.stdout.decode("utf-8").splitlines(),
                             COMPARE_PINS)
            valid = run_cli("validate", target)
            self.assertEqual(valid.returncode, 0, valid.stdout)
            self.assertIn(b"format_ok: observation (12 cells, 120 samples)",
                          valid.stdout)

    def test_the_meta_comes_from_the_options(self):
        with tempfile.TemporaryDirectory() as folder:
            one = self._one(folder)
            target = Path(folder) / "restored.json"
            proc = run_cli("merge", PARTIAL, one, "--label", "next-run",
                           "--collected-on", "2026-11-30", "-o", target)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            document = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(document["meta"],
                             {"label": "next-run",
                              "collected_on": "2026-11-30"})
            original = json.loads((REPO / O_JSON).read_text("utf-8"))
            self.assertEqual(document["samples"], original["samples"])

    def test_the_answers_stay_exactly_as_the_inputs_carry_them(self):
        with tempfile.TemporaryDirectory() as folder:
            left = write_json(folder, "left.json",
                              observation_doc([("p01", 0, "  Seven.  ")]))
            right = write_json(folder, "right.json",
                               observation_doc([("p01", 1, "seven")]))
            target = Path(folder) / "merged.json"
            proc = run_cli("merge", left, right, "--label", "L",
                           "--collected-on", "2026-12-01", "-o", target)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            document = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(document["samples"],
                             [{"cell": "p01", "sample": 0,
                               "answer": "  Seven.  "},
                              {"cell": "p01", "sample": 1,
                               "answer": "seven"}])

    def test_more_than_two_inputs_join_the_same_way(self):
        with tempfile.TemporaryDirectory() as folder:
            # the complete recording split into three gap-carrying files
            document = json.loads((REPO / O_JSON).read_text("utf-8"))
            samples = document["samples"]
            parts = []
            for number in range(3):
                part = [entry for entry in samples
                        if entry["sample"] % 3 == number]
                parts.append(write_json(folder, "part%d.json" % number,
                                        observation_doc(
                                            [(entry["cell"],
                                              entry["sample"],
                                              entry["answer"])
                                             for entry in part])))
            target = Path(folder) / "restored.json"
            proc = run_cli("merge", *parts, "--label", "O",
                           "--collected-on", "2026-12-01", "-o", target)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8"),
                "merged: 12 cells, 120 samples (%s)\n" % target)
            self.assertEqual(target.read_bytes(),
                             (REPO / O_JSON).read_bytes())


class MergeFindings(unittest.TestCase):
    """PB-T40: the two merge findings, the exit codes and the partial
    range."""

    def _do_merge(self, folder, inputs, extra=(), name="out.json"):
        output = Path(folder) / name
        proc = run_cli("merge", *inputs, "--label", "O",
                       "--collected-on", "2026-12-01", "-o", output,
                       *extra)
        return proc, output

    def test_overlapping_samples_are_all_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            proc, output = self._do_merge(folder, [PARTIAL, PARTIAL])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertEqual(proc.stderr, b"")
            self.assertFalse(output.exists())
            lines = proc.stdout.decode("utf-8").splitlines()
            self.assertEqual(len(lines), 120)
            self.assertEqual(lines[0], "overlapping_sample p01 0")
            self.assertEqual(lines[-1], "missing_response p07 4")
            self.assertEqual(
                lines[:119],
                ["overlapping_sample p%02d %d" % (cell, index)
                 for cell in range(1, 13) for index in range(10)
                 if not (cell == 7 and index == 4)])
            self.assertTrue(all(line.startswith("overlapping_sample ")
                                for line in lines[:119]))

    def test_an_overlap_is_reported_even_when_the_answers_agree(self):
        with tempfile.TemporaryDirectory() as folder:
            for answers in (("x", "x"), ("x", "y")):
                left = write_json(folder, "left.json",
                                  observation_doc([("p01", 0,
                                                    answers[0])]))
                right = write_json(folder, "right.json",
                                   observation_doc([("p01", 0,
                                                     answers[1])]))
                proc, output = self._do_merge(folder, [left, right])
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertEqual(proc.stdout.decode("utf-8"),
                                 "overlapping_sample p01 0\n")
                self.assertFalse(output.exists())

    def test_a_hole_is_reported_when_another_sample_passes_it(self):
        with tempfile.TemporaryDirectory() as folder:
            stray = write_json(folder, "stray.json",
                               observation_doc([("p07", 10, "x")]))
            proc, output = self._do_merge(folder, [PARTIAL, stray])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertEqual(proc.stdout.decode("utf-8"),
                             "missing_response p07 4\n")
            self.assertFalse(output.exists())

    def test_allow_partial_writes_the_missing_ones_away(self):
        with tempfile.TemporaryDirectory() as folder:
            stray = write_json(folder, "stray.json",
                               observation_doc([("p07", 10, "x")]))
            proc, output = self._do_merge(folder, [PARTIAL, stray],
                                          extra=["--allow-partial"])
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8"),
                "missing_response p07 4\n"
                "merged: 12 cells, 120 samples (%s)\n" % output)
            samples = merged_samples(output)
            self.assertEqual(len(samples), 120)
            p07 = [entry["sample"] for entry in samples
                   if entry["cell"] == "p07"]
            self.assertEqual(p07, [0, 1, 2, 3, 5, 6, 7, 8, 9, 10])
            # the merged file still carries the hole, so the engine
            # refuses it
            valid = run_cli("validate", output)
            self.assertEqual(valid.returncode, 2)
            self.assertIn(b"format_error: sample_sequence_gap",
                          valid.stdout)

    def test_allow_partial_never_forgives_an_overlap(self):
        with tempfile.TemporaryDirectory() as folder:
            proc, output = self._do_merge(folder, [PARTIAL, PARTIAL],
                                          extra=["--allow-partial"])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertFalse(output.exists())
            self.assertIn("overlapping_sample p01 0",
                          proc.stdout.decode("utf-8"))

    def test_a_larger_hole_lists_every_missing_slot(self):
        with tempfile.TemporaryDirectory() as folder:
            left = write_json(folder, "left.json",
                              observation_doc([("p03", 5, "x")]))
            right = write_json(folder, "right.json",
                               observation_doc([("p03", 2, "y")]))
            proc, output = self._do_merge(folder, [left, right])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8").splitlines(),
                ["missing_response p03 %d" % index
                 for index in (0, 1, 3, 4)])

    def test_usage_errors_keep_their_words(self):
        with tempfile.TemporaryDirectory() as folder:
            one = write_json(folder, "one.json",
                             observation_doc([("p01", 0, "x")]))
            proc = run_cli("merge", one, "--label", "L",
                           "--collected-on", "2026-12-01",
                           "-o", Path(folder) / "out.json")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: invalid_threshold\n")
            self.assertEqual(proc.stdout, b"")
            proc = run_cli("merge", one, one, "--label", "L",
                           "--collected-on", "2026/12/01",
                           "-o", Path(folder) / "out.json")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: invalid_threshold\n")
            existing = Path(folder) / "existing.json"
            existing.write_bytes(b"keep")
            proc = run_cli("merge", PARTIAL, PARTIAL, "--label", "L",
                           "--collected-on", "2026-12-01",
                           "-o", existing)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: output_exists\n")
            self.assertEqual(existing.read_bytes(), b"keep")

    def test_format_errors_keep_their_words(self):
        with tempfile.TemporaryDirectory() as folder:
            left = write_json(folder, "left.json",
                              observation_doc([("p01", 0, "x")]))
            broken = Path(folder) / "broken.json"
            broken.write_text("{nope", encoding="utf-8")
            proc, output = self._do_merge(folder, [left, broken])
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, b"format_error: not_json\n")
            self.assertFalse(output.exists())
            proc, output = self._do_merge(
                folder, [left, Path(folder) / "nope.json"])
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout,
                             b"format_error: unreadable_file\n")
            proc, output = self._do_merge(
                folder, [left, "examples/battery.json"])
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout,
                             b"format_error: probe_version_mismatch\n")
            duplicate = write_json(folder, "duplicate.json",
                                   observation_doc([("p02", 3, "x"),
                                                    ("p02", 3, "x")]))
            proc, output = self._do_merge(folder, [left, duplicate])
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout,
                             b"format_error: sample_sequence_duplicate\n")
            self.assertFalse(output.exists())


class MarkedAnswersStayOutOfTheStreams(unittest.TestCase):
    """PB-T41: marked answers never reach the standard streams."""

    def test_plan_missing_prints_prompts_but_no_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            partial = write_json(folder, "partial.json",
                                 observation_doc([("p07", 4,
                                                   MARKERS[0]),
                                                  ("p07", 5,
                                                   MARKERS[1])]))
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", partial)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            streams = proc.stdout + proc.stderr
            for marker in MARKERS:
                self.assertNotIn(marker.encode(), streams)
                self.assertNotIn(marker.lower().encode(), streams)
            self.assertIn(b"Name a day of the week", proc.stdout)

    def test_merge_streams_carry_no_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            left = write_json(folder, "left.json",
                              observation_doc([("p01", 0, MARKERS[0])]))
            right = write_json(folder, "right.json",
                               observation_doc([("p01", 0, MARKERS[1])]))
            proc, output = self._merge(folder, [left, right])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            streams = proc.stdout + proc.stderr
            for marker in MARKERS:
                self.assertNotIn(marker.encode(), streams)
                self.assertNotIn(marker.lower().encode(), streams)
            self.assertFalse(output.exists())
            # a written merged file keeps the answers in the file alone
            third = write_json(folder, "third.json",
                               observation_doc([("p07", 4, MARKERS[1])]))
            proc, output = self._merge(
                folder, [left, third], extra=["--allow-partial"])
            self.assertEqual(proc.returncode, 0, proc.stdout)
            streams = proc.stdout + proc.stderr
            for marker in MARKERS:
                self.assertNotIn(marker.encode(), streams)
                self.assertNotIn(marker.lower().encode(), streams)
            self.assertTrue(output.exists())
            for marker in MARKERS:
                self.assertIn(marker.encode(), output.read_bytes())

    def _merge(self, folder, inputs, extra=()):
        output = Path(folder) / "merged.json"
        proc = run_cli("merge", *inputs, "--label", "L",
                       "--collected-on", "2026-12-01", "-o", output,
                       *extra)
        return proc, output


class TheExistingBehaviorIsUnchanged(unittest.TestCase):
    """PB-T42: the 0.3.0 outputs, the strict reader and the docs stay
    as they are."""

    def test_the_030_outputs_stay_byte_identical(self):
        for args, sha in OUTPUT_PINS:
            with self.subTest(command=args[0], file=args[1] if len(args) > 1
                              else ""):
                proc = run_cli(*args)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                self.assertEqual(proc.stderr, b"")
                self.assertEqual(hashlib.sha256(proc.stdout).hexdigest(),
                                 sha)

    def test_the_strict_commands_still_refuse_a_partial_recording(self):
        for args in (("validate", PARTIAL),
                     ("compare", PARTIAL, "--reference",
                      "A=examples/A.json", "--declare", "A"),
                     ("stability", PARTIAL),
                     ("series", PARTIAL, "--reference",
                      "A=examples/A.json", "--declare", "A")):
            with self.subTest(command=args[0]):
                proc = run_cli(*args)
                self.assertEqual(proc.returncode, 2, proc.stdout)
                self.assertEqual(proc.stdout,
                                 b"format_error: "
                                 b"sample_sequence_gap\n")

    def test_the_010_baseline_file_is_still_pinned(self):
        pin = json.loads((REPO / "tests" / "outputs_010.json")
                         .read_text(encoding="utf-8"))
        self.assertTrue(pin)

    def test_the_collecting_docs_examples_still_run(self):
        marker = re.compile(
            r"<!-- probe-example: (.+?) -->\n+```(?:text|json)\n(.*?)\n```",
            re.S)
        checked = 0
        for name in ("docs/collecting.md", "docs/collecting.ja.md"):
            text = (REPO / name).read_text(encoding="utf-8")
            for command, expected in marker.findall(text):
                proc = subprocess.run(
                    [sys.executable, "-m", "sieve_probe"]
                    + command.split(),
                    capture_output=True, cwd=str(REPO))
                self.assertIn(proc.returncode, (0, 1),
                              "%s: %s\n%s" % (name, command, proc.stderr))
                self.assertEqual(proc.stdout.decode("utf-8"),
                                 expected + "\n", "%s: %s" % (name,
                                                              command))
                checked += 1
        self.assertGreaterEqual(checked, 4)

    def test_the_full_flow_of_the_collecting_docs_is_real(self):
        with tempfile.TemporaryDirectory() as folder:
            partial = Path(folder) / "partial.json"
            proc, _output = do_import(
                folder, GAP_RESPONSES, name="partial.json",
                extra=["--allow-partial"])
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8"),
                "missing_response p07 4\n"
                "imported: 12 cells, 119 samples (%s)\n" % partial)
            self.assertEqual(partial.read_bytes(),
                             (REPO / PARTIAL).read_bytes())
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", partial)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.decode("utf-8"),
                             MISSING_LINE + "\n")
            one = Path(folder) / "one.json"
            proc, _output = do_import(
                folder, ONE_RESPONSES, name="one.json",
                extra=["--allow-partial"])
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8").splitlines()[-1],
                "imported: 1 cells, 1 samples (%s)" % one)
            restored = Path(folder) / "restored.json"
            proc = run_cli("merge", partial, one, "--label", "O",
                           "--collected-on", "2026-12-01", "-o", restored)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8"),
                "merged: 12 cells, 120 samples (%s)\n" % restored)
            self.assertEqual(restored.read_bytes(),
                             (REPO / O_JSON).read_bytes())
            compare = run_cli("compare", restored, "--reference",
                              "A=examples/A.json", "--reference",
                              "B=examples/B.json", "--declare", "A")
            self.assertEqual(compare.returncode, 0, compare.stdout)
            self.assertEqual(compare.stdout.decode("utf-8").splitlines(),
                             COMPARE_PINS)

    def test_the_import_example_of_the_readme_is_real(self):
        proc = run_cli("import", "examples/responses.jsonl",
                       "--battery", "public-1", "--label", "O",
                       "--collected-on", "2026-12-01", "-o", "imported.json")
        try:
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8"),
                "imported: 12 cells, 36 samples (imported.json)\n")
            self.assertEqual(
                run_cli("validate", "imported.json").returncode, 0)
        finally:
            (REPO / "imported.json").unlink(missing_ok=True)

    def test_the_collecting_docs_vocabulary_matches_the_implementation(self):
        words = set(collect.IMPORT_FINDING_WORDS) | set(
            collect.MERGE_FINDING_WORDS)
        for name in ("docs/collecting.md", "docs/collecting.ja.md"):
            text = (REPO / name).read_text(encoding="utf-8")
            found = set(re.findall(
                r"`(bad_line|id_unparsable|answer_missing|"
                r"answer_not_text|missing_response|duplicate_response|"
                r"unknown_cell|prompt_mismatch|empty_answer|"
                r"overlapping_sample)`", text))
            self.assertEqual(found, words, name)
            self.assertIn("`%s`" % cli.SAMPLE_OUT_OF_RANGE, text, name)


class VersionAndStructure040(unittest.TestCase):
    """PB-T43: the version, the changelog and the structure pins."""

    def test_the_version_sources_agree_on_060(self):
        module = (REPO / "sieve_probe" / "__init__.py").read_text("utf-8")
        self.assertIn('__version__ = "0.6.0"', module)
        pyproject = (REPO / "pyproject.toml").read_text("utf-8")
        self.assertIn('version = "0.6.0"', pyproject)
        for name in ("README.md", "README.ja.md"):
            text = (REPO / name).read_text(encoding="utf-8")
            self.assertIn("# Sieve Probe v0.6.0", text, name)

    def test_the_changelog_carries_the_new_section(self):
        changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
        section = changelog.split("\n## [", 1)[0]
        self.assertTrue(section.startswith("## [0.6.0] - "), section[:40])
        for needle in ("`plan --id-template TEMPLATE`", "`import`",
                       "docs/collecting.md"):
            self.assertIn(needle, section, needle)

    def test_the_package_stays_inside_the_standard_library(self):
        allowed = {"argparse", "fractions", "hashlib", "importlib", "json",
                   "pathlib", "re", "sys", "unicodedata"}
        network = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib",
                   "telnetlib", "xmlrpc", "asyncio"}
        imported = set()
        root = REPO / "sieve_probe"
        for path in list(root.glob("*.py")) + list(root.glob("data/*")):
            if path.suffix != ".py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom):
                    if node.module and node.level == 0:
                        imported.add(node.module.split(".")[0])
        self.assertEqual(imported, allowed,
                         "the import set moved: %s" % sorted(imported))
        self.assertEqual(imported & network, set())

    def test_the_new_words_live_in_their_modules(self):
        self.assertEqual(collect.OVERLAPPING_SAMPLE, "overlapping_sample")
        self.assertEqual(collect.MERGE_FINDING_WORDS,
                         ("overlapping_sample", "missing_response"))
        self.assertEqual(cli.SAMPLE_OUT_OF_RANGE, "sample_out_of_range")

    def test_the_examples_ship_the_gap_files(self):
        for name in ("responses_gap.jsonl", "responses_one.jsonl",
                     "partial.json"):
            self.assertTrue((REPO / "examples" / name).is_file(), name)
        gap_lines = (REPO / GAP_RESPONSES).read_text(
            encoding="utf-8").splitlines()
        self.assertEqual(len(gap_lines), 119)
        entries = [json.loads(line) for line in gap_lines]
        self.assertNotIn(("p07", 4),
                         [(entry["cell"], entry["sample"])
                          for entry in entries])
        one_lines = (REPO / ONE_RESPONSES).read_text(
            encoding="utf-8").splitlines()
        self.assertEqual(len(one_lines), 1)
        entry = json.loads(one_lines[0])
        self.assertEqual(entry["cell"], "p07")
        self.assertEqual(entry["sample"], 4)
        partial = json.loads((REPO / PARTIAL).read_text("utf-8"))
        self.assertEqual(len(partial["samples"]), 119)
        valid = run_cli("validate", PARTIAL)
        self.assertEqual(valid.returncode, 2)
        self.assertIn(b"format_error: sample_sequence_gap", valid.stdout)


if __name__ == "__main__":
    unittest.main()
