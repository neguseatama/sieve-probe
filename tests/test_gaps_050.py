"""Sieve Probe 0.5.0 acceptance tests: coverage and series --gaps
(PB-T44 to PB-T49).

What is fixed here:
  - `coverage` prints, per reference, how many observation samples carry
    an answer the reference never shows on the shared cells, without
    judgment words and without ever printing an answer string.
  - `series --gaps` appends `room` and `room_change` to each row, computed
    from exact fractions, and leaves the plain `series` output
    byte-identical to 0.4.0.
  - The 0.4.0 outputs, vocabulary, pins and structure stay as they are.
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

from sieve_probe import cli, engine  # noqa: E402

O_JSON = "examples/O.json"
A_JSON = "examples/A.json"
B_JSON = "examples/B.json"

COVERAGE_TWO_LINES = (
    "reference A: cells 12 samples 120 unseen_samples 0 "
    "unseen_share 0.000000\n"
    "reference B: cells 12 samples 120 unseen_samples 0 "
    "unseen_share 0.000000\n")

COVERAGE_ARTIFICIAL = (
    "reference A: cells 12 samples 120 unseen_samples 3 "
    "unseen_share 0.025000\n"
    "cell p01 reference A unseen 3 of 10 share 0.300000\n"
    "reference B: cells 12 samples 120 unseen_samples 3 "
    "unseen_share 0.025000\n"
    "cell p01 reference B unseen 3 of 10 share 0.300000\n")

SERIES_GAPS_TWO_ROWS = (
    "row 1 O.json label=O collected_on=2026-12-01 common_cells 12 "
    "s_obs 0.079681 distance 0.033327 s_ref 0.034852 "
    "status within_noise_allowance nearest nearest_is_declared "
    "margin +0.079681 confusable room +0.081206 room_change none\n"
    "row 2 A.json label=A collected_on=2026-12-01 common_cells 12 "
    "s_obs 0.034852 distance 0.000000 s_ref 0.034852 "
    "status within_noise_allowance nearest nearest_is_declared "
    "margin +0.191165 declared_separated room +0.069703 "
    "room_change -0.011503\n")

SERIES_GAPS_THREE_ROWS = (
    SERIES_GAPS_TWO_ROWS
    + "row 3 B.json label=B collected_on=2026-12-01 common_cells 12 "
      "s_obs 0.236453 distance 0.191165 s_ref 0.034852 "
      "status within_noise_allowance nearest nearest_is_other "
      "margin -0.191165 confusable room +0.080139 "
      "room_change +0.010436\n")

# the flagged outputs of 0.4.0 on the shipped files; the tree must
# reproduce them exactly (PB-T48)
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
    return proc.stderr.replace(b"\r\n", b"\n")


def observation_doc(samples):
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


def mutated_O(folder):
    """O.json with the first three 'b' answers of p01 turned into 'c'."""
    doc = json.loads((REPO / O_JSON).read_text(encoding="utf-8"))
    changed = 0
    for entry in doc["samples"]:
        if entry["cell"] == "p01" and entry["answer"] == "b" \
                and changed < 3:
            entry["answer"] = "c"
            changed += 1
    assert changed == 3
    path = Path(folder) / "O_mut.json"
    path.write_text(json.dumps(doc, ensure_ascii=True, indent=2) + "\n",
                    encoding="utf-8")
    return path


class CoverageOutput(unittest.TestCase):
    """PB-T44: coverage prints the unseen counts per reference."""

    def test_the_shipped_example_has_no_unseen_answers(self):
        proc = run_cli("coverage", O_JSON,
                       "--reference", "A=" + A_JSON,
                       "--reference", "B=" + B_JSON)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(proc.stdout.decode("utf-8"), COVERAGE_TWO_LINES)

    def test_the_artificial_input_reports_the_unseen_cell(self):
        with tempfile.TemporaryDirectory() as folder:
            mut = mutated_O(folder)
            proc = run_cli("coverage", str(mut),
                           "--reference", "A=" + A_JSON,
                           "--reference", "B=" + B_JSON)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, b"")
            self.assertEqual(proc.stdout.decode("utf-8"),
                             COVERAGE_ARTIFICIAL)

    def test_two_runs_are_byte_identical(self):
        with tempfile.TemporaryDirectory() as folder:
            mut = mutated_O(folder)
            first = run_cli("coverage", str(mut),
                            "--reference", "A=" + A_JSON,
                            "--reference", "B=" + B_JSON)
            second = run_cli("coverage", str(mut),
                             "--reference", "A=" + A_JSON,
                             "--reference", "B=" + B_JSON)
            self.assertEqual(first.stdout, second.stdout)
            self.assertEqual(first.returncode, second.returncode)

    def test_the_reference_order_follows_the_command_line(self):
        proc_ab = run_cli("coverage", O_JSON,
                          "--reference", "A=" + A_JSON,
                          "--reference", "B=" + B_JSON)
        proc_ba = run_cli("coverage", O_JSON,
                          "--reference", "B=" + B_JSON,
                          "--reference", "A=" + A_JSON)
        self.assertEqual(proc_ab.returncode, 0, proc_ab.stderr)
        self.assertEqual(proc_ba.returncode, 0, proc_ba.stderr)
        lines_ab = proc_ab.stdout.decode("utf-8").splitlines()
        lines_ba = proc_ba.stdout.decode("utf-8").splitlines()
        self.assertEqual(lines_ab[0], lines_ba[1])
        self.assertEqual(lines_ab[1], lines_ba[0])

    def test_the_json_format_sorts_keys_and_rounds_as_strings(self):
        proc = run_cli("coverage", O_JSON,
                       "--reference", "A=" + A_JSON,
                       "--reference", "B=" + B_JSON,
                       "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        document = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(document["command"], "coverage")
        self.assertEqual(document["probe_version"], 1)
        self.assertEqual(len(document["references"]), 2)
        for entry in document["references"]:
            self.assertEqual(entry["cells"], 12)
            self.assertEqual(entry["samples"], 120)
            self.assertEqual(entry["unseen_samples"], 0)
            self.assertEqual(entry["unseen_share"], "0.000000")
            self.assertEqual(entry["per_cell"], [])
        # the keys of the top document are in ascending order
        self.assertEqual(list(document),
                         ["command", "inputs", "probe_version",
                          "references"])
        # ensure_ascii is false: the bytes carry no \u escapes for ASCII
        self.assertNotIn(b"\\u", proc.stdout)

    def test_the_json_format_of_the_artificial_input(self):
        with tempfile.TemporaryDirectory() as folder:
            mut = mutated_O(folder)
            proc = run_cli("coverage", str(mut),
                           "--reference", "A=" + A_JSON,
                           "--format", "json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            document = json.loads(proc.stdout.decode("utf-8"))
            entry = document["references"][0]
            self.assertEqual(entry["name"], "A")
            self.assertEqual(entry["unseen_samples"], 3)
            self.assertEqual(entry["unseen_share"], "0.025000")
            self.assertEqual(len(entry["per_cell"]), 1)
            cell = entry["per_cell"][0]
            self.assertEqual(cell["cell"], "p01")
            self.assertEqual(cell["unseen"], 3)
            self.assertEqual(cell["samples"], 10)
            self.assertEqual(cell["share"], "0.300000")


class CoverageErrors(unittest.TestCase):
    """PB-T45: the coverage refusals and the none values."""

    def test_a_missing_reference_is_refused(self):
        proc = run_cli("coverage", O_JSON)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(stderr_of(proc),
                         b"usage_error: missing_reference\n")
        self.assertEqual(proc.stdout, b"")

    def test_a_format_error_names_its_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.json"
            broken.write_text("{nope", encoding="utf-8")
            proc = run_cli("coverage", str(broken),
                           "--reference", "A=" + A_JSON)
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout,
                             b"format_error: not_json\n")
            broken_ref = Path(folder) / "bad_ref.json"
            broken_ref.write_text("{nope", encoding="utf-8")
            proc = run_cli("coverage", O_JSON,
                           "--reference", "A=" + str(broken_ref))
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout,
                             b"format_error: not_json\n")

    def test_no_common_cells_prints_none(self):
        with tempfile.TemporaryDirectory() as folder:
            other = write_json(folder, "other.json",
                               observation_doc(
                                   [("q01", i, "x") for i in range(10)]))
            proc = run_cli("coverage", str(other),
                           "--reference", "A=" + A_JSON)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout.decode("utf-8"),
                             "reference A: cells 0 samples none "
                             "unseen_samples none unseen_share none\n")

    def test_no_common_cells_json_carries_null(self):
        with tempfile.TemporaryDirectory() as folder:
            other = write_json(folder, "other.json",
                               observation_doc(
                                   [("q01", i, "x") for i in range(10)]))
            proc = run_cli("coverage", str(other),
                           "--reference", "A=" + A_JSON,
                           "--format", "json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            document = json.loads(proc.stdout.decode("utf-8"))
            entry = document["references"][0]
            self.assertEqual(entry["cells"], 0)
            self.assertIsNone(entry["samples"])
            self.assertIsNone(entry["unseen_samples"])
            self.assertIsNone(entry["unseen_share"])
            self.assertEqual(entry["per_cell"], [])

    def test_marked_answers_never_reach_the_streams(self):
        with tempfile.TemporaryDirectory() as folder:
            obs = write_json(folder, "obs.json",
                             observation_doc([("p01", 0, MARKERS[0]),
                                              ("p01", 1, MARKERS[1])]))
            ref = write_json(folder, "ref.json",
                             observation_doc([("p01", 0, "a"),
                                              ("p01", 1, "b")]))
            proc = run_cli("coverage", str(obs),
                           "--reference", "A=" + str(ref))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            streams = proc.stdout + proc.stderr
            for marker in MARKERS:
                self.assertNotIn(marker.encode(), streams)
                self.assertNotIn(marker.lower().encode(), streams)


class SeriesGaps(unittest.TestCase):
    """PB-T46: series --gaps appends room and room_change."""

    def test_the_two_row_output_matches_the_expected_bytes(self):
        proc = run_cli("series", O_JSON, A_JSON,
                       "--reference", "A=" + A_JSON,
                       "--reference", "B=" + B_JSON,
                       "--declare", "A", "--gaps")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(proc.stdout.decode("utf-8"),
                         SERIES_GAPS_TWO_ROWS)

    def test_the_three_row_output_carries_the_exact_room_of_b(self):
        proc = run_cli("series", O_JSON, A_JSON, B_JSON,
                       "--reference", "A=" + A_JSON,
                       "--reference", "B=" + B_JSON,
                       "--declare", "A", "--gaps")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(proc.stdout.decode("utf-8"),
                         SERIES_GAPS_THREE_ROWS)

    def test_the_plain_series_output_is_unchanged(self):
        proc = run_cli("series", O_JSON, A_JSON,
                       "--reference", "A=" + A_JSON,
                       "--reference", "B=" + B_JSON,
                       "--declare", "A")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(hashlib.sha256(proc.stdout).hexdigest(),
                         OUTPUT_PINS[5][1])

    def test_the_gaps_flag_does_not_change_the_exit_code(self):
        without = run_cli("series", O_JSON, A_JSON, B_JSON,
                          "--reference", "A=" + A_JSON,
                          "--reference", "B=" + B_JSON,
                          "--declare", "A")
        with_gaps = run_cli("series", O_JSON, A_JSON, B_JSON,
                            "--reference", "A=" + A_JSON,
                            "--reference", "B=" + B_JSON,
                            "--declare", "A", "--gaps")
        self.assertEqual(without.returncode, with_gaps.returncode)

    def test_the_json_format_carries_room_and_room_change(self):
        proc = run_cli("series", O_JSON, A_JSON,
                       "--reference", "A=" + A_JSON,
                       "--reference", "B=" + B_JSON,
                       "--declare", "A", "--gaps", "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        document = json.loads(proc.stdout.decode("utf-8"))
        rows = document["rows"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["room"], "+0.081206")
        self.assertIsNone(rows[0]["room_change"])
        self.assertEqual(rows[1]["room"], "+0.069703")
        self.assertEqual(rows[1]["room_change"], "-0.011503")


class RoomFromExactFractions(unittest.TestCase):
    """PB-T47: room is computed from exact fractions, not rounded values."""

    def test_the_room_of_b_uses_the_exact_value(self):
        # The displayed values 0.236453 + 0.034852 - 0.191165 sum to
        # 0.080140 when subtracted after rounding, but the exact fraction
        # rounds to 0.080139. The output must carry the exact value.
        proc = run_cli("series", O_JSON, A_JSON, B_JSON,
                       "--reference", "A=" + A_JSON,
                       "--reference", "B=" + B_JSON,
                       "--declare", "A", "--gaps")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertIn("room +0.080139", lines[2])
        self.assertNotIn("room +0.080140", lines[2])

    def test_a_too_few_row_carries_none(self):
        with tempfile.TemporaryDirectory() as folder:
            tiny = write_json(folder, "tiny.json",
                              observation_doc(
                                  [("p01", i, "a") for i in range(20)]))
            proc = run_cli("series", str(tiny), A_JSON,
                           "--reference", "A=" + A_JSON,
                           "--reference", "B=" + B_JSON,
                           "--declare", "A", "--gaps")
            self.assertEqual(proc.returncode, 2, proc.stderr)
            lines = proc.stdout.decode("utf-8").splitlines()
            self.assertIn("room none room_change none", lines[0])
            # the second row is measured; its room_change is none because
            # the previous row was too_few_samples
            self.assertIn("room_change none", lines[1])

    def test_room_change_resets_to_none_after_a_too_few_row(self):
        with tempfile.TemporaryDirectory() as folder:
            tiny = write_json(folder, "tiny.json",
                              observation_doc(
                                  [("p01", i, "a") for i in range(20)]))
            proc = run_cli("series", str(tiny), A_JSON, B_JSON,
                           "--reference", "A=" + A_JSON,
                           "--reference", "B=" + B_JSON,
                           "--declare", "A", "--gaps", "--format", "json")
            self.assertEqual(proc.returncode, 2, proc.stderr)
            document = json.loads(proc.stdout.decode("utf-8"))
            rows = document["rows"]
            self.assertIsNone(rows[0]["room"])
            self.assertIsNone(rows[0]["room_change"])
            self.assertIsNotNone(rows[1]["room"])
            self.assertIsNone(rows[1]["room_change"])
            self.assertIsNotNone(rows[2]["room"])
            self.assertIsNotNone(rows[2]["room_change"])


class ExistingOutputsUnchanged(unittest.TestCase):
    """PB-T48: the 0.4.0 outputs, vocabulary and pins stay as they are."""

    def test_the_output_pins_hold(self):
        for args, sha in OUTPUT_PINS:
            with self.subTest(command=args[0]):
                proc = run_cli(*args)
                self.assertEqual(proc.returncode, 0, proc.stdout)
                self.assertEqual(proc.stderr, b"")
                self.assertEqual(hashlib.sha256(proc.stdout).hexdigest(),
                                 sha)

    def test_the_docs_examples_match_the_real_output(self):
        marker = re.compile(
            r"<!-- probe-example: (.+?) -->\n+```(?:text|json)\n(.*?)\n```",
            re.S)
        checked = 0
        for name in ("README.md", "README.ja.md", "docs/reading.md",
                     "docs/reading.ja.md", "docs/collecting.md",
                     "docs/collecting.ja.md"):
            path = REPO / name
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for command, expected in marker.findall(text):
                args = command.split()
                proc = subprocess.run(
                    [sys.executable, "-m", "sieve_probe"] + args,
                    capture_output=True, cwd=str(REPO))
                self.assertIn(proc.returncode, (0, 1),
                              "%s: %s\n%s" % (name, command, proc.stderr))
                self.assertEqual(
                    proc.stdout.decode("utf-8"), expected + "\n",
                    "%s: %s" % (name, command))
                checked += 1
        self.assertGreaterEqual(checked, 8)


class VersionAndStructure050(unittest.TestCase):
    """PB-T49: the version, the changelog and the structure pins."""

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

    def test_no_new_closed_words_were_added(self):
        # the vocabulary of 0.5.0 is the vocabulary of 0.4.0: the new
        # columns (room, room_change, unseen_samples, unseen_share,
        # samples) are numeric column names, not closed words
        status = {engine.WITHIN, engine.BEYOND, engine.NEAREST_DECLARED,
                  engine.NEAREST_OTHER, engine.TOO_FEW, engine.MEASURED,
                  engine.DECLARED_SEPARATED, engine.CONFUSABLE,
                  engine.OTHER_SEPARATED}
        for name in ("README.md", "README.ja.md"):
            text = (REPO / name).read_text(encoding="utf-8")
            for word in status:
                self.assertIn("`%s`" % word, text, "%s: %s" % (name, word))


if __name__ == "__main__":
    unittest.main()
