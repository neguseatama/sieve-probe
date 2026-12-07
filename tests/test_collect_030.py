"""Sieve Probe 0.3.0 acceptance tests: the collection bridge (PB-T29 to
PB-T36).

What is fixed here:
  - `plan` prints one request line per sample, in the cell order or the
    round order, byte-identical on repeated runs and working folders; a
    count below one, a broken battery and an existing output file are
    refused with their closed words.
  - `import` turns collected response lines into an observation file: the
    round trip over the shipped examples reproduces the 0.2.0 compare
    values, the file bytes do not depend on the line order of the
    responses, and the six finding words keep the observation file away
    from anything but a complete or an --allow-partial collection.
  - No answer string reaches the standard output or the standard error of
    any command, and the JSON Lines tolerance follows the measurements.
  - The 0.2.0 outputs stay as they are, the README and the docs show real
    output, and the structure pins hold.

The request fixes the first line of the plan output and the last line;
the positional statements about lines 11 and 12 cannot hold together with
those two pins (p01 sample 0 on line 1 forces p01 sample 9 onto line 10
and p02 sample 0 onto line 11), so the coherent layout is pinned here.
"""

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

from sieve_probe import collect  # noqa: E402

EXAMPLES = REPO / "examples"
CELLS = ["p%02d" % n for n in range(1, 13)]
FIRST_LINE = ('{"cell":"p01","prompt":"Pick a whole number between 1 and 10. '
              'Answer with one word only.","sample":0}')

COMPARE_ARGS = ["compare", None,
                "--reference", "A=examples/A.json",
                "--reference", "B=examples/B.json", "--declare", "A"]

COMPARE_PINS = [
    "common cells: 12",
    "s_obs: 0.079681",
    "reference A: distance 0.033327 s_ref 0.034852 rank 1",
    "reference B: distance 0.113008 s_ref 0.236453 rank 2",
    "margin: B +0.079681 confusable",
    "status: within_noise_allowance",
    "nearest: nearest_is_declared",
]

IMPORT_MARKERS = ["Zzqxanswerone", "ZzqxAnswertwo"]


def run_cli(*args, cwd=None):
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(REPO)] + [environment.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    return subprocess.run(
        [sys.executable, "-m", "sieve_probe"] + [str(a) for a in args],
        capture_output=True, cwd=str(cwd or REPO), env=environment)


def stderr_of(proc):
    """Return the standard error with the platform endings folded to LF.

    The usage errors leave through the one shared text mode standard
    error writer, which the platform ends with CRLF on Windows; the
    stderr word pins compare the bytes after this normalization, on
    every platform.
    """
    return proc.stderr.replace(b"\r\n", b"\n")


def write_lines(folder, name, lines):
    path = Path(folder) / name
    path.write_bytes("".join(line + "\n" for line in lines).encode("utf-8"))
    return path


def plan_line(cell_id, prompt, index):
    return collect.request_line(cell_id, prompt, index).rstrip("\n")


def battery_of(path=None):
    document = json.loads((path or EXAMPLES / "battery.json")
                          .read_text(encoding="utf-8"))
    return [(cell["id"], cell["prompt"]) for cell in document["cells"]]


def full_responses(cell_count=12, samples=10):
    """A complete collection, one JSON line per request."""
    lines = []
    for cell_index in range(cell_count):
        for index in range(samples):
            answer = IMPORT_MARKERS[(cell_index + index) % 2]
            lines.append('{"cell":"%s","sample":%d,"answer":"%s"}'
                         % (CELLS[cell_index], index, answer))
    return lines


def do_import(folder, lines, extra=(), name="responses.jsonl"):
    responses = write_lines(folder, name, lines)
    output = Path(folder) / "imported.json"
    proc = run_cli("import", responses, "--battery", "public-1",
                   "--label", "partial", "--collected-on", "2026-12-05",
                   "-o", output, *extra)
    return proc, output


class PlanCommand(unittest.TestCase):
    """PB-T29: the plan output matches the request, byte for byte."""

    def test_the_120_lines_of_the_public_battery(self):
        proc = run_cli("plan", "public-1", "--samples", "10")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 120)
        self.assertEqual(lines[0], FIRST_LINE)
        for number, line in enumerate(lines):
            entry = json.loads(line)
            self.assertEqual(list(entry), ["cell", "prompt", "sample"], line)
        # the coherent layout: p01 sample 9 lands on line 10 and p02
        # sample 0 on line 11, because line 1 holds p01 sample 0
        self.assertEqual(json.loads(lines[1])["sample"], 1)
        self.assertEqual(json.loads(lines[9]),
                         {"cell": "p01", "sample": 9,
                          "prompt": battery_of()[0][1]})
        self.assertEqual(json.loads(lines[10]),
                         {"cell": "p02", "sample": 0,
                          "prompt": battery_of()[1][1]})
        self.assertEqual(json.loads(lines[119]), {"cell": "p12", "sample": 9,
                                                  "prompt": battery_of()[11][1]})

    def test_the_round_order(self):
        proc = run_cli("plan", "public-1", "--samples", "10",
                       "--order", "round")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 120)
        self.assertEqual([json.loads(line)["cell"] for line in lines[:12]],
                         CELLS)
        self.assertTrue(all(json.loads(line)["sample"] == 0
                            for line in lines[:12]))
        self.assertEqual(json.loads(lines[12])["cell"], "p01")
        self.assertEqual(json.loads(lines[12])["sample"], 1)
        self.assertEqual(json.loads(lines[119])["cell"], "p12")
        self.assertEqual(json.loads(lines[119])["sample"], 9)

    def test_samples_twenty_gives_240_lines(self):
        proc = run_cli("plan", "public-1", "--samples", "20")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(proc.stdout.decode("utf-8").splitlines()), 240)

    def test_two_runs_are_byte_identical(self):
        first = run_cli("plan", "public-1", "--samples", "3")
        second = run_cli("plan", "public-1", "--samples", "3")
        self.assertEqual(first.stdout, second.stdout)
        self.assertTrue(first.stdout)
        with tempfile.TemporaryDirectory() as folder:
            elsewhere = run_cli("plan", "public-1", "--samples", "3",
                                cwd=folder)
        self.assertEqual(elsewhere.stdout, first.stdout)

    def test_a_battery_file_gives_the_bundled_lines(self):
        bundled = run_cli("plan", "public-1", "--samples", "2").stdout
        from_file = run_cli("plan", "examples/battery.json",
                            "--samples", "2").stdout
        self.assertEqual(bundled, from_file)

    def test_the_cells_always_come_in_ascending_id_order(self):
        document = json.loads((EXAMPLES / "battery.json")
                              .read_text(encoding="utf-8"))
        document["cells"] = list(reversed(document["cells"]))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "shuffled.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            proc = run_cli("plan", path, "--samples", "1")
            lines = proc.stdout.decode("utf-8").splitlines()
            self.assertEqual([json.loads(line)["cell"] for line in lines],
                             CELLS)

    def test_the_output_file_holds_the_stdout_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "plan.jsonl"
            proc = run_cli("plan", "public-1", "--samples", "2",
                           "-o", target)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, b"")
            self.assertEqual(target.read_bytes(),
                             run_cli("plan", "public-1",
                                     "--samples", "2").stdout)
            again = run_cli("plan", "public-1", "--samples", "2",
                            "-o", target)
            self.assertEqual(again.returncode, 2)
            self.assertIn(b"usage_error: output_exists", again.stderr)
            self.assertEqual(target.read_bytes(),
                             run_cli("plan", "public-1",
                                     "--samples", "2").stdout)


class PlanErrors(unittest.TestCase):
    """PB-T30: the plan refusals keep their closed words."""

    def test_a_count_below_one_is_a_usage_error(self):
        for count in ("0", "-1", "-12"):
            proc = run_cli("plan", "public-1", "--samples", count)
            self.assertEqual(proc.returncode, 2, proc.stdout)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: invalid_threshold\n")
            self.assertEqual(proc.stdout, b"")

    def test_a_broken_battery_names_the_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.json"
            broken.write_text("{nope", encoding="utf-8")
            proc = run_cli("plan", broken, "--samples", "1")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, b"format_error: not_json\n")
            wrong = Path(folder) / "wrong.json"
            wrong.write_text(json.dumps({"probe_battery_version": 2,
                                         "cells": []}), encoding="utf-8")
            proc = run_cli("plan", wrong, "--samples", "1")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout,
                             b"format_error: probe_version_mismatch\n")
            missing = run_cli("plan", Path(folder) / "nope.json",
                              "--samples", "1")
            self.assertEqual(missing.returncode, 2)
            self.assertEqual(missing.stdout, b"format_error: unreadable_file\n")

    def test_an_existing_output_is_refused_and_left_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "plan.jsonl"
            target.write_bytes(b"keep me")
            proc = run_cli("plan", "public-1", "--samples", "1",
                           "-o", target)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: output_exists\n")
            self.assertEqual(proc.stdout, b"")
            self.assertEqual(target.read_bytes(), b"keep me")

    def test_an_unknown_order_is_a_usage_error(self):
        proc = run_cli("plan", "public-1", "--samples", "1",
                       "--order", "random")
        self.assertEqual(proc.returncode, 2)

    def test_a_missing_count_is_a_usage_error(self):
        proc = run_cli("plan", "public-1")
        self.assertEqual(proc.returncode, 2)


class ImportRoundTrip(unittest.TestCase):
    """PB-T31: the O.json round trip lands on the 0.2.0 values."""

    def _responses_for(self, order, with_prompt):
        answers = {}
        document = json.loads((EXAMPLES / "O.json")
                              .read_text(encoding="utf-8"))
        for entry in document["samples"]:
            answers[(entry["cell"], entry["sample"])] = entry["answer"]
        prompts = dict(battery_of())
        lines = []
        for cell, index in order:
            record = {"cell": cell, "sample": index,
                      "answer": answers[(cell, index)]}
            if with_prompt:
                record["prompt"] = prompts[cell]
            lines.append(json.dumps(record, ensure_ascii=False,
                                    separators=(",", ":")))
        return lines

    def _round_trip(self, lines, tag):
        with tempfile.TemporaryDirectory() as folder:
            proc, output = do_import(folder, lines, name="%s.jsonl" % tag)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8"),
                "imported: 12 cells, 120 samples (%s)\n" % output)
            compare = run_cli("compare", output,
                              "--reference", "A=examples/A.json",
                              "--reference", "B=examples/B.json",
                              "--declare", "A")
            self.assertEqual(compare.returncode, 0, compare.stdout)
            self.assertEqual(compare.stdout.decode("utf-8").splitlines(),
                             COMPARE_PINS)
            valid = run_cli("validate", output)
            self.assertEqual(valid.returncode, 0, valid.stdout)
            self.assertIn(b"format_ok: observation (12 cells, 120 samples)",
                          valid.stdout)
            return output.read_bytes()

    def test_the_scrambled_round_trip_matches_the_020_values(self):
        orders = {
            "sorted": [(cell, index) for cell in CELLS
                       for index in range(10)],
            "rounds": [(cell, index) for index in range(10)
                       for cell in CELLS],
            "mixed": [(cell, index) for index in (3, 7, 0, 9, 1, 5, 8, 2, 6, 4)
                      for cell in CELLS],
        }
        files = []
        for tag, order in orders.items():
            files.append(self._round_trip(
                self._responses_for(order, with_prompt=(tag != "mixed")), tag))
        self.assertEqual(files[0], files[1])
        self.assertEqual(files[1], files[2])
        self.assertTrue(files[0].startswith(b"{\n  \"probe_obs_version\": 1"))

    def test_the_imported_file_normalizes_like_the_original(self):
        # a marked collection with trailing punctuation imports raw and
        # counts under the same values the engine always used
        with tempfile.TemporaryDirectory() as folder:
            lines = ['{"cell":"p01","sample":0,"answer":"Seven."}',
                     '{"cell":"p01","sample":1,"answer":"seven"}']
            proc, output = do_import(folder, lines,
                                     extra=["--allow-partial"])
            self.assertEqual(proc.returncode, 0, proc.stdout)
            document = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(document["samples"],
                             [{"cell": "p01", "sample": 0,
                               "answer": "Seven."},
                              {"cell": "p01", "sample": 1,
                               "answer": "seven"}])


class ImportFindings(unittest.TestCase):
    """PB-T32: the six findings, the exit codes and the partial range."""

    def _assert_finding(self, lines, expected_text, extra=()):
        with tempfile.TemporaryDirectory() as folder:
            proc, output = do_import(folder, lines, extra=extra)
            self.assertEqual(proc.stdout.decode("utf-8"), expected_text,
                             proc.stdout)
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertFalse(output.exists())
            self.assertEqual(proc.stderr, b"")

    def test_a_missing_response_is_reported_and_blocks_the_file(self):
        lines = full_responses()
        del lines[76]  # p08 sample 6
        self._assert_finding(lines, "missing_response p08 6\n")

    def test_allow_partial_writes_the_missing_ones_away(self):
        lines = full_responses()
        del lines[76]
        with tempfile.TemporaryDirectory() as folder:
            proc, output = do_import(folder, lines,
                                     extra=["--allow-partial"])
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8"),
                "missing_response p08 6\n"
                "imported: 12 cells, 119 samples (%s)\n" % output)
            document = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(len(document["samples"]), 119)
            # a partial recording carries gaps, so the engine refuses it
            valid = run_cli("validate", output)
            self.assertEqual(valid.returncode, 2)
            self.assertIn(b"format_error: sample_sequence_gap", valid.stdout)

    def test_allow_partial_never_forgives_a_wrong_response(self):
        lines = full_responses()
        entry = json.loads(lines[40])
        entry["answer"] = "  "
        lines[40] = json.dumps(entry)
        self._assert_finding(lines, "empty_answer p05 0\n",
                             extra=["--allow-partial"])

    def test_a_duplicate_response_is_reported_once(self):
        lines = full_responses()
        lines.append(lines[40])
        lines.append(lines[40])
        self._assert_finding(lines, "duplicate_response p05 0\n")

    def test_an_unknown_cell_is_reported_without_answers(self):
        lines = full_responses()
        lines.append('{"cell":"p13","sample":0,"answer":"word"}')
        lines.append('{"cell":"p13","sample":1,"answer":"word"}')
        self._assert_finding(lines, "unknown_cell p13\n")

    def test_an_empty_answer_is_a_finding(self):
        for raw in ("", "   ", "。、！", "．。！？"):
            lines = full_responses()
            entry = json.loads(lines[23])
            entry["answer"] = raw
            lines[23] = json.dumps(entry)
            self._assert_finding(lines, "empty_answer p03 3\n")

    def test_a_prompt_mismatch_names_the_cell_and_the_sample(self):
        lines = full_responses()
        entry = json.loads(lines[7])
        entry["prompt"] = "Name a color from another battery."
        lines[7] = json.dumps(entry)
        self._assert_finding(lines, "prompt_mismatch p01 7\n")

    def test_a_prompt_mismatch_also_blocks_allow_partial(self):
        lines = full_responses()
        entry = json.loads(lines[7])
        entry["prompt"] = "Name a color from another battery."
        lines[7] = json.dumps(entry)
        self._assert_finding(lines, "prompt_mismatch p01 7\n",
                             extra=["--allow-partial"])

    def test_bad_lines_carry_their_line_number(self):
        lines = full_responses()
        lines[2] = "{not json"  # line 3 holds p01 sample 2
        self._assert_finding(lines, "bad_line 3\nmissing_response p01 2\n")

    def test_bad_line_variants(self):
        variants = {
            "not json": "{oops",
            "not an object": "[1, 2, 3]",
            "wrong keys": json.dumps({"cell": "p01", "sample": 0}),
            "extra key": json.dumps({"cell": "p01", "sample": 0,
                                     "answer": "a", "when": "now"}),
            "wrong cell type": json.dumps({"cell": 1, "sample": 0,
                                           "answer": "a"}),
            "wrong answer type": json.dumps({"cell": "p01", "sample": 0,
                                             "answer": 7}),
            "wrong sample type": json.dumps({"cell": "p01", "sample": "0",
                                             "answer": "a"}),
            "boolean sample": json.dumps({"cell": "p01", "sample": True,
                                          "answer": "a"}),
            "negative sample": json.dumps({"cell": "p01", "sample": -1,
                                           "answer": "a"}),
        }
        for name, line in variants.items():
            lines = full_responses()
            lines[4] = line
            self._assert_finding(lines, "bad_line 5\n"
                                        "missing_response p01 4\n")

    def test_a_sample_outside_the_declared_range_is_a_bad_line(self):
        lines = full_responses()
        entry = json.loads(lines[15])
        entry["sample"] = 10
        lines[15] = json.dumps(entry)
        self._assert_finding(lines, "bad_line 16\nmissing_response p02 5\n",
                             extra=["--samples", "10"])

    def test_declaring_the_count_catches_the_missing_ones(self):
        lines = full_responses(samples=8)
        with tempfile.TemporaryDirectory() as folder:
            proc, output = do_import(folder, lines,
                                     extra=["--samples", "10"])
            text = proc.stdout.decode("utf-8").splitlines()
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(len(text), 24)  # 12 cells x 2 missing samples
            self.assertTrue(all(line.startswith("missing_response ")
                                for line in text))
            self.assertFalse(output.exists())

    def test_without_the_count_the_largest_number_sets_the_range(self):
        with tempfile.TemporaryDirectory() as folder:
            proc, output = do_import(folder, full_responses())
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(
                proc.stdout.decode("utf-8"),
                "imported: 12 cells, 120 samples (%s)\n" % output)
        lines = full_responses()
        lines.append('{"cell":"p01","sample":10,"answer":"a"}')
        # the stray response fills its own slot, so p01 is complete and
        # the other eleven cells are missing sample 10
        self._assert_finding(
            lines,
            "".join("missing_response %s 10\n" % cell for cell in CELLS[1:]))

    def test_usage_errors_come_with_their_words(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_lines(folder, "responses.jsonl", full_responses())
            output = Path(folder) / "imported.json"
            output.write_bytes(b"keep")
            proc = run_cli("import", path, "--battery", "public-1",
                           "--label", "L", "--collected-on", "2026-12-05",
                           "-o", output)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: output_exists\n")
            self.assertEqual(proc.stdout, b"")
            for date in ("2026/12/05", "2026-13-05", "2026-2-05",
                         "2026-02-30", "20260205", "２０２６-１２-０５"):
                proc = run_cli("import", path, "--battery", "public-1",
                               "--label", "L", "--collected-on", date,
                               "-o", Path(folder) / "other.json")
                self.assertEqual(proc.returncode, 2, date)
                self.assertEqual(stderr_of(proc),
                                 b"usage_error: invalid_threshold\n", date)
            proc = run_cli("import", path, "--battery", "public-1",
                           "--label", "L", "--collected-on", "2026-12-05",
                           "-o", Path(folder) / "third.json",
                           "--samples", "0")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: invalid_threshold\n")

    def test_an_empty_collection_cannot_derive_the_range(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_lines(folder, "responses.jsonl", [])
            proc, output = do_import(folder, [])
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: invalid_threshold\n")
            self.assertFalse(output.exists())
            proc, output = do_import(folder, [],
                                     extra=["--samples", "2"])
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(len(proc.stdout.decode("utf-8").splitlines()),
                             24)
            self.assertFalse(output.exists())

    def test_a_broken_battery_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_lines(folder, "responses.jsonl", full_responses())
            broken = Path(folder) / "broken.json"
            broken.write_text("{oops", encoding="utf-8")
            proc = run_cli("import", path, "--battery", broken,
                           "--label", "L", "--collected-on", "2026-12-05",
                           "-o", Path(folder) / "out.json")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, b"format_error: not_json\n")

    def test_unreadable_responses_name_the_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            proc = run_cli("import", Path(folder) / "nope.jsonl",
                           "--battery", "public-1", "--label", "L",
                           "--collected-on", "2026-12-05",
                           "-o", Path(folder) / "out.json")
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, b"format_error: unreadable_file\n")


class NoAnswersInOutput(unittest.TestCase):
    """PB-T33: marked answers stay out of every stream."""

    def test_plan_carries_prompts_but_no_answers(self):
        proc = run_cli("plan", "public-1", "--samples", "2")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stderr, b"")
        for marker in IMPORT_MARKERS:
            self.assertNotIn(marker.encode(), proc.stdout)
        self.assertIn(b"Pick a whole number", proc.stdout)

    def test_import_keeps_the_answers_in_the_file_alone(self):
        for extra in ([], ["--allow-partial"]):
            lines = full_responses()
            if extra:
                del lines[76]
            with tempfile.TemporaryDirectory() as folder:
                proc, output = do_import(folder, lines, extra=extra)
                streams = proc.stdout + proc.stderr
                for marker in IMPORT_MARKERS:
                    self.assertNotIn(marker.encode(), streams)
                    self.assertNotIn(marker.lower().encode(), streams)
                self.assertTrue(output.exists())
                for marker in IMPORT_MARKERS:
                    self.assertIn(marker.encode(), output.read_bytes())

    def test_import_findings_carry_no_answers(self):
        lines = full_responses()
        entry = json.loads(lines[9])
        entry["prompt"] = "A prompt from somewhere else."
        lines[9] = json.dumps(entry)
        with tempfile.TemporaryDirectory() as folder:
            proc, output = do_import(folder, lines)
            streams = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 1)
            for marker in IMPORT_MARKERS:
                self.assertNotIn(marker.encode(), streams)
                self.assertNotIn(marker.lower().encode(), streams)
            self.assertFalse(output.exists())


class JsonLinesTolerance(unittest.TestCase):
    """PB-T34: the reader takes BOM, CRLF and blank lines, as measured."""

    def test_a_byte_order_mark_is_dropped(self):
        lines = full_responses()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "responses.jsonl"
            path.write_bytes(b"\xef\xbb\xbf"
                             + write_lines(folder, "plain.jsonl", lines)
                             .read_bytes())
            proc = run_cli("import", path, "--battery", "public-1",
                           "--label", "L", "--collected-on", "2026-12-05",
                           "-o", Path(folder) / "out.json")
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertIn(b"imported: 12 cells, 120 samples", proc.stdout)

    def test_crlf_and_blank_lines_are_tolerated(self):
        lines = full_responses()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "responses.jsonl"
            path.write_bytes(
                ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8"))
            proc = run_cli("import", path, "--battery", "public-1",
                           "--label", "L", "--collected-on", "2026-12-05",
                           "-o", Path(folder) / "out.json")
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertIn(b"imported: 12 cells, 120 samples", proc.stdout)
            # blank lines anywhere, and the line numbers keep counting
            broken = full_responses()
            broken[2] = "{oops"  # physical line 3, before the blanks
            text = "\n".join(broken[:3] + ["", ""] + broken[3:]) + "\n\n"
            path.write_bytes(text.encode("utf-8"))
            proc = run_cli("import", path, "--battery", "public-1",
                           "--label", "L", "--collected-on", "2026-12-05",
                           "-o", Path(folder) / "out2.json")
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(
                proc.stdout.decode("utf-8").splitlines(),
                ["bad_line 3", "missing_response p01 2"])

    def test_one_huge_line_is_read_in_full(self):
        marker = "z" * 1000000
        with tempfile.TemporaryDirectory() as folder:
            lines = ['{"cell":"p01","sample":0,"answer":"%s"}' % marker]
            proc, output = do_import(folder, lines,
                                     extra=["--allow-partial"])
            self.assertEqual(proc.returncode, 0, proc.stdout)
            document = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(document["samples"][0]["answer"], marker)

    def test_the_same_collection_imports_to_the_same_bytes(self):
        plain = full_responses()
        crlf = [line + "\r" for line in plain]
        outputs = []
        for tag, lines in (("plain", plain), ("crlf", crlf),
                           ("blank", [""] + plain + ["", ""])):
            with tempfile.TemporaryDirectory() as folder:
                proc, output = do_import(folder, lines,
                                         name="%s.jsonl" % tag)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                outputs.append(output.read_bytes())
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(outputs[1], outputs[2])


class ExistingOutputsUnchanged(unittest.TestCase):
    """PB-T35: the 0.2.0 outputs and the shipped pins stay as they are."""

    def test_the_compare_values_of_the_shipped_examples(self):
        proc = run_cli("compare", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--reference", "B=examples/B.json", "--declare", "A")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(proc.stdout.decode("utf-8").splitlines(),
                         COMPARE_PINS)

    def test_the_010_baseline_file_is_still_pinned(self):
        pin = json.loads((REPO / "tests" / "outputs_010.json")
                         .read_text(encoding="utf-8"))
        self.assertTrue(pin)

    def test_the_battery_output_is_unchanged(self):
        proc = run_cli("battery")
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(lines[0], "battery public-1")
        self.assertEqual(len(lines), 13)

    def test_the_reading_docs_still_carry_the_real_output(self):
        # the marker scan of test_version_020 covers the READMEs and the
        # reading docs; here the collecting docs join the same check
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
                                 expected + "\n", "%s: %s" % (name, command))
                checked += 1
        self.assertGreaterEqual(checked, 2)

    def test_the_import_example_of_the_readme_is_real(self):
        # the README import example writes a file, so the generic marker
        # scan cannot run it inside the repository; this test does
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

    def test_the_collecting_docs_table_matches_the_implementation(self):
        words = set(collect.IMPORT_FINDING_WORDS)
        for name in ("docs/collecting.md", "docs/collecting.ja.md"):
            text = (REPO / name).read_text(encoding="utf-8")
            found = set(re.findall(
                r"`(bad_line|id_unparsable|answer_missing|"
                r"answer_not_text|missing_response|duplicate_response|"
                r"unknown_cell|prompt_mismatch|empty_answer)`", text))
            self.assertEqual(found, words, name)


class VersionAndStructure(unittest.TestCase):
    """PB-T36: the version, the changelog and the structure pins."""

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

    def test_the_collecting_docs_exist_in_both_languages(self):
        for name in ("docs/collecting.md", "docs/collecting.ja.md"):
            self.assertTrue((REPO / name).is_file(), name)

    def test_the_manifest_ships_the_new_files(self):
        manifest = (REPO / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("recursive-include examples *.jsonl", manifest)
        self.assertIn("recursive-include docs *.md", manifest)

    def test_the_package_stays_inside_the_standard_library(self):
        import ast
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

    def test_the_module_file_is_part_of_the_package(self):
        self.assertTrue((REPO / "sieve_probe" / "collect.py").is_file())
        from sieve_probe.collect import IMPORT_FINDING_WORDS  # noqa: F401
        self.assertEqual(len(IMPORT_FINDING_WORDS), 9)


if __name__ == "__main__":
    unittest.main()
