"""Sieve Probe 0.2.0 acceptance tests: the margin, the per-cell noise, the
top cells, the validate flags and the new commands (PB-T17 to PB-T24).

The expected numbers come from the request's fixed inputs; the shipped
examples/ files are those inputs. Everything runs as a subprocess so the
tests pin what a user sees, plus a few engine-level checks for the exact
fractions.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction as F
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

EXAMPLES = REPO / "examples"
CELLS = ["p%02d" % n for n in range(1, 13)]
PA = "aaaabaabab"
PO2 = "aabababbbb"
PB = "abbbbbbbab"

COMPARE_ARGS = ["compare", "examples/O.json",
                "--reference", "A=examples/A.json",
                "--reference", "B=examples/B.json"]


def run_cli(*args, cwd=None):
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(REPO)] + [environment.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    return subprocess.run(
        [sys.executable, "-m", "sieve_probe"] + [str(a) for a in args],
        capture_output=True, cwd=str(cwd or REPO), env=environment)


def jrun(*args):
    proc = run_cli(*args, "--format", "json")
    return proc, json.loads(proc.stdout.decode("utf-8"))


def write_json(folder, name, document):
    path = Path(folder) / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def observation_document(label, pattern_map, meta=None):
    samples = []
    for cell in CELLS:
        for index, answer in enumerate(pattern_map[cell]):
            samples.append({"cell": cell, "sample": index,
                            "answer": answer})
    document = {"probe_obs_version": 1,
                "meta": meta if meta is not None else
                {"label": label, "collected_on": "2026-12-01"},
                "samples": samples}
    return document


def pattern():
    """The observation of the request: p01..p06 follow PA, p07..p12 PO2."""
    return {cell: (PA if cell < "p07" else PO2) for cell in CELLS}


def constant_document(answer, label="C", cells=CELLS, count=20):
    return {"probe_obs_version": 1, "meta": {"label": label},
            "samples": [{"cell": cell, "sample": i, "answer": answer}
                        for cell in cells for i in range(count)]}


def write_battery(folder, prompts):
    """prompts: {cell id: prompt} -> a battery file named battery.json."""
    document = {"probe_battery_version": 1,
                "cells": [{"id": cell, "prompt": prompt}
                          for cell, prompt in sorted(prompts.items())]}
    return write_json(folder, "battery.json", document)


LINT_PROMPTS = {
    "p01": "Name a color. Answer with one word only.",
    "p02": "Name a fruit. Answer with one word only.",
    "p03": "abcdefghijk",
    "p04": "Name an animal. Answer with one word only.",
    "p05": "Pick a letter of the English alphabet. Answer with one word "
           "only.",
    "p06": "Name a country. Answer with one word only.",
    "p07": "Name a fruit. Answer with one word only.",
    "p08": "abcdefghijl",
    "p09": "zyxwvut",
    "p10": "bcdefghijk",
    "p11": "Name a programming language. Answer with one word only.",
    "p12": "Name a city. Answer with one word only.",
}


class MarginCalculation(unittest.TestCase):
    """PB-T17: the margin between the declared reference and the nearest
    other one, on the exact fractions of the engine."""

    def test_the_text_line_of_the_examples(self):
        proc = run_cli(*COMPARE_ARGS, "--declare", "A")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(lines[4], "margin: B +0.079681 confusable")
        self.assertTrue(lines[5].startswith("status:"), lines[5])
        self.assertTrue(lines[6].startswith("nearest:"), lines[6])
        proc = run_cli(*COMPARE_ARGS, "--declare", "B")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(lines[4], "margin: A -0.079681 confusable")

    def test_the_json_object_of_the_examples(self):
        proc, document = jrun(*COMPARE_ARGS, "--declare", "A")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(document["margin"],
                         {"next": "B", "next_distance": "0.113008",
                          "value": "+0.079681", "word": "confusable"})
        proc, document = jrun(*COMPARE_ARGS, "--declare", "B")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(document["margin"]["next"], "A")
        self.assertEqual(document["margin"]["value"], "-0.079681")
        self.assertEqual(document["margin"]["word"], "confusable")

    def test_exact_fractions_and_the_allowance(self):
        from sieve_probe.engine import compare, margin_of
        from sieve_probe.inputs import load_observation
        observation = load_observation(EXAMPLES / "O.json")
        ref_a = load_observation(EXAMPLES / "A.json"); ref_a.name = "A"
        ref_b = load_observation(EXAMPLES / "B.json"); ref_b.name = "B"
        result = compare(observation, [ref_a, ref_b], "A", 20, 8)
        margin = margin_of(result, "A")
        self.assertEqual(margin["value"],
                         result["references"][1]["distance"]
                         - result["references"][0]["distance"])
        self.assertEqual(margin["allowance"],
                         result["s_obs"]
                         + result["references"][0]["noise"])
        self.assertEqual(margin["word"], "confusable")
        self.assertIsNone(margin_of({"references": [{}]}, "A"))

    def test_equal_distances_pick_the_first_name(self):
        with tempfile.TemporaryDirectory() as folder:
            write_json(folder, "obs.json", constant_document("alpha"))
            write_json(folder, "b.json", constant_document("alpha"))
            write_json(folder, "a.json", constant_document("alpha"))
            write_json(folder, "m.json", constant_document("alpha"))
            proc = run_cli("compare", Path(folder) / "obs.json",
                           "--reference", "m=%s" % (Path(folder) / "m.json"),
                           "--reference", "b=%s" % (Path(folder) / "b.json"),
                           "--reference", "a=%s" % (Path(folder) / "a.json"),
                           "--declare", "m")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(b"margin: a 0.000000 confusable", proc.stdout)

    def test_one_reference_has_no_margin(self):
        proc = run_cli("compare", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--declare", "A")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        text = proc.stdout.decode("utf-8")
        self.assertNotIn("margin", text)
        proc, document = jrun("compare", "examples/O.json",
                              "--reference", "A=examples/A.json",
                              "--declare", "A")
        self.assertNotIn("margin", document)


class MarginWords(unittest.TestCase):
    """PB-T18: the three margin words, with the exact boundaries."""

    def test_the_word_rule_at_the_exact_boundaries(self):
        from sieve_probe.engine import margin_word
        self.assertEqual(margin_word(F(1, 2), F(1, 2)), "confusable")
        self.assertEqual(margin_word(F(-1, 2), F(1, 2)), "confusable")
        self.assertEqual(margin_word(F(0), F(0)), "confusable")
        self.assertEqual(margin_word(F(1, 2) + F(1, 10 ** 12), F(1, 2)),
                         "declared_separated")
        self.assertEqual(margin_word(F(-1, 2) - F(1, 10 ** 12), F(1, 2)),
                         "other_separated")
        self.assertEqual(margin_word(F(1, 2) - F(1, 10 ** 12), F(1, 2)),
                         "confusable")
        self.assertEqual(margin_word(F(-1, 2) + F(1, 10 ** 12), F(1, 2)),
                         "confusable")

    def test_end_to_end_declared_separated(self):
        with tempfile.TemporaryDirectory() as folder:
            write_json(folder, "obs.json", constant_document("alpha"))
            write_json(folder, "same.json", constant_document("alpha"))
            write_json(folder, "other.json", constant_document("beta"))
            proc = run_cli("compare", Path(folder) / "obs.json",
                           "--reference",
                           "same=%s" % (Path(folder) / "same.json"),
                           "--reference",
                           "other=%s" % (Path(folder) / "other.json"),
                           "--declare", "same")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(b"margin: other +1.000000 declared_separated",
                      proc.stdout)
        self.assertIn(b"status: within_noise_allowance", proc.stdout)
        self.assertIn(b"nearest: nearest_is_declared", proc.stdout)

    def test_end_to_end_other_separated(self):
        with tempfile.TemporaryDirectory() as folder:
            write_json(folder, "obs.json", constant_document("alpha"))
            write_json(folder, "same.json", constant_document("alpha"))
            write_json(folder, "other.json", constant_document("beta"))
            proc = run_cli("compare", Path(folder) / "obs.json",
                           "--reference",
                           "same=%s" % (Path(folder) / "same.json"),
                           "--reference",
                           "other=%s" % (Path(folder) / "other.json"),
                           "--declare", "other")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn(b"margin: same -1.000000 other_separated",
                      proc.stdout)
        self.assertIn(b"status: beyond_noise_allowance", proc.stdout)

    def test_the_margin_word_does_not_move_status_or_exit(self):
        proc = run_cli(*COMPARE_ARGS, "--declare", "A")
        text = proc.stdout.decode("utf-8")
        self.assertIn("status: within_noise_allowance", text)
        self.assertIn("nearest: nearest_is_declared", text)
        self.assertEqual(proc.returncode, 0)
        proc = run_cli(*COMPARE_ARGS, "--declare", "B")
        text = proc.stdout.decode("utf-8")
        self.assertIn("status: within_noise_allowance", text)
        self.assertIn("nearest: nearest_is_other", text)
        self.assertEqual(proc.returncode, 1)


class CellNoiseAndTopCells(unittest.TestCase):
    """PB-T19: the per-cell noise in the json and the --top cells."""

    def test_per_cell_noise_in_the_json(self):
        proc, document = jrun(*COMPARE_ARGS, "--declare", "A")
        self.assertEqual(proc.returncode, 0)
        per_cell = {entry["cell"]: entry for entry in document["per_cell"]}
        self.assertEqual(per_cell["p01"]["noise_obs"], "0.034852")
        self.assertEqual(per_cell["p01"]["noise_ref"],
                         {"A": "0.034852", "B": "0.236453"})
        self.assertEqual(per_cell["p07"]["noise_obs"], "0.124511")
        self.assertEqual(per_cell["p07"]["noise_ref"],
                         {"A": "0.034852", "B": "0.236453"})

    def test_the_top_cells_text(self):
        proc = run_cli(*COMPARE_ARGS, "--declare", "A", "--top", "3")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        expected = (
            "common cells: 12\n"
            "s_obs: 0.079681\n"
            "reference A: distance 0.033327 s_ref 0.034852 rank 1\n"
            "reference B: distance 0.113008 s_ref 0.236453 rank 2\n"
            "margin: B +0.079681 confusable\n"
            "top cells (declared A):\n"
            "p07 distance 0.066654 contribution 0.005554 noise_obs 0.124511"
            " noise_ref 0.034852\n"
            "p08 distance 0.066654 contribution 0.005554 noise_obs 0.124511"
            " noise_ref 0.034852\n"
            "p09 distance 0.066654 contribution 0.005554 noise_obs 0.124511"
            " noise_ref 0.034852\n"
            "status: within_noise_allowance\n"
            "nearest: nearest_is_declared\n")
        self.assertEqual(proc.stdout.decode("utf-8"), expected)

    def test_the_top_cells_json(self):
        proc, document = jrun(*COMPARE_ARGS, "--declare", "A", "--top", "3")
        self.assertEqual(proc.returncode, 0)
        top = document["top_cells"]
        self.assertEqual([entry["cell"] for entry in top],
                         ["p07", "p08", "p09"])
        for entry in top:
            self.assertEqual(set(entry),
                             {"cell", "distance", "contribution",
                              "noise_obs", "noise_ref"})
            self.assertEqual(entry["distance"], "0.066654")
            self.assertEqual(entry["contribution"], "0.005554")
            self.assertEqual(entry["noise_obs"], "0.124511")
            self.assertEqual(entry["noise_ref"], "0.034852")

    def test_top_zero_omits_and_top_beyond_the_cells_takes_all(self):
        proc, document = jrun(*COMPARE_ARGS, "--declare", "A")
        self.assertNotIn("top_cells", document)
        self.assertNotIn(b"top cells", proc.stdout)
        proc, document = jrun(*COMPARE_ARGS, "--declare", "A", "--top", "99")
        self.assertEqual(len(document["top_cells"]), 12)
        self.assertEqual(document["top_cells"][0]["cell"], "p07")

    def test_the_contributions_sum_to_the_distance(self):
        from sieve_probe.engine import compare
        from sieve_probe.inputs import load_observation
        observation = load_observation(EXAMPLES / "O.json")
        ref_a = load_observation(EXAMPLES / "A.json"); ref_a.name = "A"
        ref_b = load_observation(EXAMPLES / "B.json"); ref_b.name = "B"
        result = compare(observation, [ref_a, ref_b], "A", 20, 8)
        cells = result["cells"]
        declared = result["references"][0]
        total = sum(declared["per_cell"][cell] for cell in cells) / len(cells)
        self.assertEqual(total, declared["distance"])

    def test_a_negative_top_is_a_usage_error(self):
        proc = run_cli(*COMPARE_ARGS, "--declare", "A", "--top", "-1")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"usage_error: invalid_threshold", proc.stderr)


class ValidateLint(unittest.TestCase):
    """PB-T20: validate --lint over the prompts of a battery."""

    def test_the_bundled_battery_is_clean(self):
        proc = run_cli("validate", "examples/battery.json", "--lint")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8"),
            "format_ok: battery (12 cells)\n")
        proc, document = jrun("validate", "examples/battery.json", "--lint")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(document["lint"], [])

    def test_the_maximum_pair_of_public1_stays_below_the_threshold(self):
        from sieve_probe import checks
        from sieve_probe.inputs import build_battery
        battery = build_battery(json.loads(
            (REPO / "sieve_probe" / "data" / "public-1.json")
            .read_text(encoding="utf-8")))
        self.assertEqual(checks.lint_battery(battery), [])
        best = None
        fragments = {cell: checks.prompt_fragments(
            checks.normalize_prompt(prompt)) for cell, prompt in battery}
        ids = sorted(fragments)
        for position, a in enumerate(ids):
            for b in ids[position + 1:]:
                value = checks.jaccard(fragments[a], fragments[b])
                if best is None or value > best[0]:
                    best = (value, a, b)
        self.assertEqual(best, (F(32, 43), "p06", "p12"))

    def test_duplicate_and_similar_findings(self):
        with tempfile.TemporaryDirectory() as folder:
            write_battery(folder, LINT_PROMPTS)
            proc = run_cli("validate", Path(folder) / "battery.json",
                           "--lint")
            proc_json, document = jrun(
                "validate", Path(folder) / "battery.json", "--lint")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8").splitlines(),
            ["format_ok: battery (12 cells)",
             "duplicate_prompt p02 p07",
             "similar_prompt p03 p08 0.800000",
             "similar_prompt p03 p10 0.888889"])
        self.assertEqual(document["lint"],
                         [{"word": "duplicate_prompt",
                           "cells": ["p02", "p07"]},
                          {"word": "similar_prompt",
                           "cells": ["p03", "p08"], "jaccard": "0.800000"},
                          {"word": "similar_prompt",
                           "cells": ["p03", "p10"], "jaccard": "0.888889"}])

    def test_just_below_the_threshold_stays_silent(self):
        with tempfile.TemporaryDirectory() as folder:
            prompts = dict(LINT_PROMPTS)
            prompts["p08"] = "zyxwvuts"  # far from p03
            write_battery(folder, prompts)
            proc = run_cli("validate", Path(folder) / "battery.json",
                           "--lint")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        text = proc.stdout.decode("utf-8")
        self.assertNotIn("similar_prompt p03 p08", text)

    def test_short_prompts_without_fragments(self):
        with tempfile.TemporaryDirectory() as folder:
            write_battery(folder, {"p01": "ab", "p02": "cd"})
            proc = run_cli("validate", Path(folder) / "battery.json",
                           "--lint")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(proc.stdout.decode("utf-8"),
                         "format_ok: battery (2 cells)\n")

    def test_lint_needs_a_battery(self):
        proc = run_cli("validate", "examples/O.json", "--lint")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"usage_error: lint_needs_battery", proc.stderr)

    def test_a_broken_battery_is_a_format_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "broken.json"
            path.write_text("{\"probe_battery_version\": 2, \"cells\": []}",
                            encoding="utf-8")
            proc = run_cli("validate", path, "--lint")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"format_error: probe_version_mismatch", proc.stdout)


class ValidateAgainst(unittest.TestCase):
    """PB-T21: validate --against BATTERY compares the cell ids."""

    def test_the_examples_observation_is_clean(self):
        proc = run_cli("validate", "examples/O.json", "--against", "public-1")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8"),
            "format_ok: observation (12 cells, 120 samples)\n")
        proc, document = jrun("validate", "examples/O.json",
                              "--against", "public-1")
        self.assertEqual(document["against"], [])
        self.assertEqual(document["battery"]["name"], "public-1")

    def test_a_cell_outside_the_battery(self):
        with tempfile.TemporaryDirectory() as folder:
            document = observation_document("O", pattern())
            document["samples"] += [
                {"cell": "p13", "sample": i, "answer": "alpha"}
                for i in range(20)]
            write_json(folder, "obs.json", document)
            proc = run_cli("validate", Path(folder) / "obs.json",
                           "--against", "public-1")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8").splitlines(),
            ["format_ok: observation (13 cells, 140 samples)",
             "cell_not_in_battery p13"])

    def test_a_battery_cell_nobody_observed(self):
        with tempfile.TemporaryDirectory() as folder:
            document = observation_document("O", pattern())
            document["samples"] = [s for s in document["samples"]
                                   if s["cell"] != "p01"]
            write_json(folder, "obs.json", document)
            proc = run_cli("validate", Path(folder) / "obs.json",
                           "--against", "public-1")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8").splitlines(),
            ["format_ok: observation (11 cells, 110 samples)",
             "battery_cell_not_observed p01"])

    def test_both_findings_in_a_fixed_order(self):
        with tempfile.TemporaryDirectory() as folder:
            document = observation_document("O", pattern())
            document["samples"] = [s for s in document["samples"]
                                   if s["cell"] != "p01"]
            document["samples"] += [
                {"cell": "p13", "sample": i, "answer": "alpha"}
                for i in range(20)]
            write_json(folder, "obs.json", document)
            proc = run_cli("validate", Path(folder) / "obs.json",
                           "--against", "public-1")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8").splitlines()[1:],
            ["cell_not_in_battery p13",
             "battery_cell_not_observed p01"])

    def test_the_bundled_name_and_the_file_agree(self):
        one = run_cli("validate", "examples/O.json", "--against", "public-1")
        two = run_cli("validate", "examples/O.json",
                      "--against", "examples/battery.json")
        self.assertEqual(one.stdout, two.stdout)
        self.assertEqual(one.returncode, two.returncode)

    def test_against_needs_an_observation(self):
        proc = run_cli("validate", "examples/battery.json",
                       "--against", "public-1")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"usage_error: against_needs_observation", proc.stderr)

    def test_a_missing_battery_file_is_a_format_error(self):
        proc = run_cli("validate", "examples/O.json",
                       "--against", "no-such-file.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"format_error: unreadable_file", proc.stdout)

    def test_an_observation_as_the_battery_is_a_format_error(self):
        proc = run_cli("validate", "examples/O.json",
                       "--against", "examples/A.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"format_error: probe_version_mismatch", proc.stdout)


class StabilityCommand(unittest.TestCase):
    """PB-T22: the noise, the mode share and the distinct answers of one
    recording, without references."""

    def test_the_design_values(self):
        proc = run_cli("stability", "examples/O.json")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(proc.stdout.decode("utf-8"),
                         "cells: 12\nnoise: 0.079681\nstatus: measured\n")

    def test_the_json_document(self):
        proc, document = jrun("stability", "examples/O.json")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(document["probe_version"], 1)
        self.assertEqual(document["command"], "stability")
        self.assertEqual(document["min_samples"], 10)
        self.assertEqual(document["min_cells"], 8)
        self.assertEqual(document["cells"], 12)
        self.assertEqual(document["noise"], "0.079681")
        self.assertEqual(document["status"], "measured")
        self.assertEqual(document["input"]["file"], "O.json")
        self.assertEqual(document["input"]["sha256"],
                         hashlib.sha256(
                             (EXAMPLES / "O.json").read_bytes()).hexdigest())
        per_cell = {entry["cell"]: entry for entry in document["per_cell"]}
        self.assertEqual(per_cell["p01"],
                         {"cell": "p01", "noise": "0.034852",
                          "mode_share": "0.700000", "distinct": 2,
                          "samples": 10})
        self.assertEqual(per_cell["p07"],
                         {"cell": "p07", "noise": "0.124511",
                          "mode_share": "0.600000", "distinct": 2,
                          "samples": 10})
        self.assertEqual([entry["cell"] for entry in document["per_cell"]],
                         CELLS)

    def test_too_few_samples(self):
        proc = run_cli("stability", "examples/O.json",
                       "--min-samples", "11")
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertEqual(proc.stdout.decode("utf-8"),
                         "cells: 0\nstatus: too_few_samples\n")
        proc, document = jrun("stability", "examples/O.json",
                              "--min-samples", "11")
        self.assertEqual(document["cells"], 0)
        self.assertEqual(document["status"], "too_few_samples")
        self.assertEqual(document["per_cell"], [])
        self.assertNotIn("noise", document)

    def test_the_min_cells_boundary(self):
        proc = run_cli("stability", "examples/O.json",
                       "--min-cells", "13")
        self.assertEqual(proc.returncode, 2, proc.stdout)
        proc = run_cli("stability", "examples/O.json",
                       "--min-cells", "12")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(b"status: measured", proc.stdout)

    def test_the_top_cells(self):
        proc = run_cli("stability", "examples/O.json", "--top", "3")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8"),
            "cells: 12\nnoise: 0.079681\ntop cells:\n"
            "p07 noise 0.124511 mode_share 0.600000 distinct 2 samples 10\n"
            "p08 noise 0.124511 mode_share 0.600000 distinct 2 samples 10\n"
            "p09 noise 0.124511 mode_share 0.600000 distinct 2 samples 10\n"
            "status: measured\n")
        proc, document = jrun("stability", "examples/O.json", "--top", "3")
        self.assertEqual([entry["cell"] for entry in document["per_cell"]],
                         CELLS)

    def test_mode_share_and_distinct_with_the_empty_value(self):
        with tempfile.TemporaryDirectory() as folder:
            document = {
                "probe_obs_version": 1, "meta": {"label": "E"},
                "samples": [
                    {"cell": "c1", "sample": 0, "answer": ""},
                    {"cell": "c1", "sample": 1, "answer": ""},
                    {"cell": "c1", "sample": 2, "answer": "x"},
                    {"cell": "c2", "sample": 0, "answer": " "},
                ],
            }
            write_json(folder, "obs.json", document)
            proc = run_cli("stability", Path(folder) / "obs.json",
                           "--min-samples", "1", "--min-cells", "1")
            proc_json, document = jrun(
                "stability", Path(folder) / "obs.json",
                "--min-samples", "1", "--min-cells", "1")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8"),
            "cells: 2\nnoise: 0.405639\nstatus: measured\n")
        per_cell = {entry["cell"]: entry for entry in document["per_cell"]}
        self.assertEqual(per_cell["c1"]["noise"], "0.311278")
        self.assertEqual(per_cell["c1"]["mode_share"], "0.666667")
        self.assertEqual(per_cell["c1"]["distinct"], 2)
        self.assertEqual(per_cell["c2"]["noise"], "0.500000")
        self.assertEqual(per_cell["c2"]["distinct"], 1)
        self.assertEqual(per_cell["c2"]["mode_share"], "1.000000")

    def test_a_battery_file_is_a_format_error(self):
        proc = run_cli("stability", "examples/battery.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"format_error: probe_version_mismatch", proc.stdout)

    def test_invalid_thresholds(self):
        proc = run_cli("stability", "examples/O.json",
                       "--min-samples", "0")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"usage_error: invalid_threshold", proc.stderr)
        proc = run_cli("stability", "examples/O.json",
                       "--min-cells", "0")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"usage_error: invalid_threshold", proc.stderr)
        proc = run_cli("stability", "examples/O.json", "--top", "-2")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"usage_error: invalid_threshold", proc.stderr)


class SeriesCommand(unittest.TestCase):
    """PB-T23: several recordings in the given order, one compare row
    each."""

    ROW1 = ("row 1 O.json label=O collected_on=2026-12-01 common_cells 12 "
            "s_obs 0.079681 distance 0.033327 s_ref 0.034852 status "
            "within_noise_allowance nearest nearest_is_declared margin "
            "+0.079681 confusable")
    ROW2 = ("row 2 A.json label=A collected_on=2026-12-01 common_cells 12 "
            "s_obs 0.034852 distance 0.000000 s_ref 0.034852 status "
            "within_noise_allowance nearest nearest_is_declared margin "
            "+0.191165 declared_separated")

    def test_the_rows_of_the_examples(self):
        proc = run_cli("series", "examples/O.json", "examples/A.json",
                       "--reference", "A=examples/A.json",
                       "--reference", "B=examples/B.json",
                       "--declare", "A")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(proc.stdout.decode("utf-8"),
                         self.ROW1 + "\n" + self.ROW2 + "\n")

    def test_the_rows_follow_the_given_order(self):
        proc = run_cli("series", "examples/A.json", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--reference", "B=examples/B.json",
                       "--declare", "A")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertTrue(lines[0].startswith("row 1 A.json"))
        self.assertTrue(lines[1].startswith("row 2 O.json"))

    def test_the_row_values_match_a_standalone_compare(self):
        single = run_cli(*COMPARE_ARGS, "--declare", "A")
        series = run_cli("series", "examples/O.json",
                         "--reference", "A=examples/A.json",
                         "--reference", "B=examples/B.json",
                         "--declare", "A")
        self.assertEqual(series.returncode, 0, series.stdout)
        text = single.stdout.decode("utf-8")
        tokens = [re.search(r"(?m)^s_obs: (\S+)$", text).group(1),
                  re.search(r"(?m)^reference A: distance (\S+)",
                            text).group(1),
                  re.search(r"(?m)^reference A: .*?s_ref (\S+)",
                            text).group(1)]
        row = series.stdout.decode("utf-8").strip()
        for token in tokens:
            self.assertIn(token, row)

    def test_the_setting_stays_out(self):
        with tempfile.TemporaryDirectory() as folder:
            document = observation_document(
                "S", pattern(),
                meta={"label": "S", "collected_on": "2026-12-01",
                      "setting": "temperature 9"})
            path = write_json(folder, "obs.json", document)
            proc = run_cli("series", path,
                           "--reference", "A=examples/A.json",
                           "--reference", "B=examples/B.json",
                           "--declare", "A")
            proc_json = run_cli("series", path,
                                "--reference", "A=examples/A.json",
                                "--reference", "B=examples/B.json",
                                "--declare", "A", "--format", "json")
        text = proc.stdout.decode("utf-8") + proc_json.stdout.decode("utf-8")
        self.assertIn("label=S", text)
        self.assertNotIn("temperature 9", text)
        self.assertNotIn("setting", text)

    def test_a_missing_meta_becomes_a_dash(self):
        with tempfile.TemporaryDirectory() as folder:
            document = observation_document("X", pattern(), meta=None)
            del document["meta"]
            path = write_json(folder, "obs.json", document)
            proc = run_cli("series", path,
                           "--reference", "A=examples/A.json",
                           "--reference", "B=examples/B.json",
                           "--declare", "A")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(b"row 1 obs.json label=- collected_on=-",
                      proc.stdout)

    def test_a_too_few_row_carries_the_status_only(self):
        with tempfile.TemporaryDirectory() as folder:
            document = {"probe_obs_version": 1,
                        "samples": [{"cell": "q1", "sample": i,
                                     "answer": "alpha"} for i in range(20)]}
            path = write_json(folder, "small.json", document)
            proc = run_cli("series", path, "examples/O.json",
                           "--reference", "A=examples/A.json",
                           "--reference", "B=examples/B.json",
                           "--declare", "A")
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertEqual(
            proc.stdout.decode("utf-8").splitlines()[0],
            "row 1 small.json label=- collected_on=- status "
            "too_few_samples")

    def test_the_exit_codes(self):
        good = run_cli("series", "examples/O.json", "examples/A.json",
                       "--reference", "A=examples/A.json",
                       "--reference", "B=examples/B.json",
                       "--declare", "A")
        self.assertEqual(good.returncode, 0)
        other = run_cli("series", "examples/O.json",
                        "--reference", "A=examples/A.json",
                        "--reference", "B=examples/B.json",
                        "--declare", "B")
        self.assertEqual(other.returncode, 1, other.stdout)
        self.assertIn(b"nearest_is_other", other.stdout)

    def test_a_format_error_prints_only_the_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.json"
            broken.write_text("{\"probe_obs_version\": 2, \"samples\": []}",
                              encoding="utf-8")
            proc = run_cli("series", broken, "examples/O.json",
                           "--reference", "A=examples/A.json",
                           "--reference", "B=examples/B.json",
                           "--declare", "A")
            proc_ref = run_cli("series", "examples/O.json",
                               "--reference",
                               "A=%s" % broken,
                               "--declare", "A")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout,
                         b"format_error: probe_version_mismatch\n")
        self.assertEqual(proc_ref.returncode, 2)
        self.assertEqual(proc_ref.stdout,
                         b"format_error: probe_version_mismatch\n")

    def test_one_reference_omits_the_margin(self):
        proc = run_cli("series", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--declare", "A")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        row = proc.stdout.decode("utf-8").strip()
        self.assertTrue(row.endswith("nearest nearest_is_declared"))
        self.assertNotIn("margin", row)

    def test_the_json_rows(self):
        proc, document = jrun("series", "examples/O.json", "examples/A.json",
                              "--reference", "A=examples/A.json",
                              "--reference", "B=examples/B.json",
                              "--declare", "A")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(document["probe_version"], 1)
        self.assertEqual(document["command"], "series")
        self.assertEqual(document["declared"], "A")
        self.assertEqual([entry["role"] for entry in document["inputs"]],
                         ["observation", "observation", "reference",
                          "reference"])
        self.assertEqual([entry["name"] for entry in document["inputs"]],
                         ["O.json", "A.json", "A", "B"])
        rows = document["rows"]
        self.assertEqual(rows[0],
                         {"index": 1, "file": "O.json", "label": "O",
                          "collected_on": "2026-12-01", "common_cells": 12,
                          "status": "within_noise_allowance",
                          "nearest": "nearest_is_declared",
                          "s_obs": "0.079681", "distance": "0.033327",
                          "s_ref": "0.034852",
                          "margin": {"next": "B",
                                     "next_distance": "0.113008",
                                     "value": "+0.079681",
                                     "word": "confusable"}})
        self.assertEqual(rows[1]["margin"]["word"], "declared_separated")
        self.assertEqual(rows[1]["distance"], "0.000000")

    def test_the_json_row_of_a_too_few_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            document = {"probe_obs_version": 1,
                        "samples": [{"cell": "q1", "sample": i,
                                     "answer": "alpha"} for i in range(20)]}
            path = write_json(folder, "small.json", document)
            proc, doc = jrun("series", path, "examples/O.json",
                             "--reference", "A=examples/A.json",
                             "--reference", "B=examples/B.json",
                             "--declare", "A")
        self.assertEqual(doc["rows"][0],
                         {"index": 1, "file": "small.json", "label": None,
                          "collected_on": None, "common_cells": 0,
                          "status": "too_few_samples",
                          "nearest": "too_few_samples"})

    def test_usage_errors(self):
        proc = run_cli("series", "examples/O.json", "--declare", "A")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"usage_error: missing_reference", proc.stderr)
        proc = run_cli("series", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--declare", "B")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"usage_error: declared_not_in_references",
                      proc.stderr)
        proc = run_cli("series", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--declare", "A", "--min-samples", "0")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"usage_error: invalid_threshold", proc.stderr)


class NoAnswerStringsAnywhere(unittest.TestCase):
    """PB-T24: marked answers never appear in any output; hashes do."""

    MARKERS = ["Zzqxmarkerone", "ZzqxMarkertwo"]

    def _marker_files(self, folder):
        def pick(cell, index):
            return self.MARKERS[(cell + index) % 2]
        document = {
            "probe_obs_version": 1,
            "meta": {"label": "M", "collected_on": "2026-12-01"},
            "samples": [{"cell": cell, "sample": index, "answer": pick(n, index)}
                        for n, cell in enumerate(CELLS)
                        for index in range(10)],
        }
        write_json(folder, "obs.json", document)
        write_json(folder, "A.json", document)
        write_battery(folder, dict.fromkeys(CELLS, "Say a word."))
        return Path(folder) / "obs.json"

    def _check(self, proc):
        text = proc.stdout.decode("utf-8") + proc.stderr.decode("utf-8")
        lowered = text.lower()
        for marker in self.MARKERS:
            self.assertNotIn(marker, text)
            self.assertNotIn(marker.lower(), lowered)

    def test_no_marker_in_any_command(self):
        with tempfile.TemporaryDirectory() as folder:
            observation = self._marker_files(folder)
            reference = "A=%s" % (Path(folder) / "A.json")
            second = "B=%s" % (Path(folder) / "A.json")
            cases = [
                ["battery"],
                ["battery", "--format", "json"],
                ["validate", observation],
                ["validate", observation, "--format", "json"],
                ["validate", Path(folder) / "battery.json", "--lint"],
                ["validate", observation, "--against", "public-1"],
                ["compare", observation, "--reference", reference,
                 "--reference", second, "--declare", "A", "--top", "3"],
                ["compare", observation, "--reference", reference,
                 "--reference", second, "--declare", "A", "--top", "3",
                 "--format", "json"],
                ["stability", observation, "--top", "3"],
                ["stability", observation, "--top", "3", "--format", "json"],
                ["series", observation, Path(folder) / "A.json",
                 "--reference", reference, "--declare", "A"],
                ["series", observation, Path(folder) / "A.json",
                 "--reference", reference, "--declare", "A",
                 "--format", "json"],
            ]
            outputs = {}
            for args in cases:
                proc = run_cli(*args)
                self._check(proc)
                outputs[tuple(args)] = proc
            compare_args = ("compare", observation, "--reference", reference,
                            "--reference", second, "--declare", "A",
                            "--top", "3", "--format", "json")
            compare_document = json.loads(
                outputs[compare_args].stdout.decode("utf-8"))
            hashes = {entry["sha256"]
                      for entry in compare_document["inputs"]}
            self.assertTrue(all(hashes))
            for entry in compare_document["inputs"]:
                self.assertIn("sha256", entry)
            stability_document = json.loads(outputs[
                ("stability", observation, "--top", "3", "--format",
                 "json")].stdout.decode("utf-8"))
            self.assertIn("sha256", stability_document["input"])
            series_document = json.loads(outputs[
                ("series", observation, Path(folder) / "A.json",
                 "--reference", reference, "--declare", "A",
                 "--format", "json")].stdout.decode("utf-8"))
            for entry in series_document["inputs"]:
                self.assertIn("sha256", entry)


if __name__ == "__main__":
    unittest.main()
