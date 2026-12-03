"""Sieve Probe 0.2.0 acceptance tests: determinism of the new outputs and
the unchanged flagless outputs of 0.1.0 (PB-T25 and PB-T26).

The 0.1.0 baseline lives in tests/outputs_010.json; it was captured from
the unmodified 0.1.0 tree on the shipped examples. The json pins compare
the existing keys: the keys that the request adds are stripped before the
comparison.
"""

import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

BASELINE = json.loads(
    (REPO / "tests" / "outputs_010.json").read_text(encoding="utf-8"))
CELLS = ["p%02d" % n for n in range(1, 13)]
PA = "aaaabaabab"
PO2 = "aabababbbb"
PB = "abbbbbbbab"


def run_cli(*args, cwd=None):
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(REPO)] + [environment.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    return subprocess.run(
        [sys.executable, "-m", "sieve_probe"] + [str(a) for a in args],
        capture_output=True, cwd=str(cwd or REPO), env=environment)


def observation_bytes(label, second_half):
    samples = []
    for number, cell in enumerate(CELLS):
        pattern = PA if number < 6 else second_half
        for index, answer in enumerate(pattern):
            samples.append({"cell": cell, "sample": index,
                            "answer": answer})
    document = {"probe_obs_version": 1,
                "meta": {"label": label, "collected_on": "2026-12-01"},
                "samples": samples}
    return (json.dumps(document, indent=2) + "\n").encode("utf-8")


def write_example_copies(folder):
    """Byte-identical copies of the shipped examples, same base names."""
    for name in ("O.json", "A.json", "B.json", "battery.json"):
        (Path(folder) / name).write_bytes(
            (REPO / "examples" / name).read_bytes())


def strip_added_keys(document):
    """Remove the keys that section 2 of the request adds to compare."""
    stripped = copy.deepcopy(document)
    stripped.pop("margin", None)
    stripped.pop("top_cells", None)
    for entry in stripped.get("per_cell", []):
        entry.pop("noise_obs", None)
        entry.pop("noise_ref", None)
    return stripped


class Determinism(unittest.TestCase):
    """PB-T25: identical inputs give byte-identical outputs, whatever the
    folder and however often the command runs."""

    CASES = [
        ("compare text", ["compare", "obs.json",
                          "--reference", "A=A.json",
                          "--reference", "B=B.json",
                          "--declare", "A", "--top", "3"]),
        ("compare json", ["compare", "obs.json",
                          "--reference", "A=A.json",
                          "--reference", "B=B.json",
                          "--declare", "A", "--top", "3",
                          "--format", "json"]),
        ("stability text", ["stability", "obs.json", "--top", "3"]),
        ("stability json", ["stability", "obs.json", "--top", "3",
                            "--format", "json"]),
        ("series text", ["series", "obs.json", "second.json",
                         "--reference", "A=A.json",
                         "--reference", "B=B.json", "--declare", "A"]),
        ("series json", ["series", "obs.json", "second.json",
                         "--reference", "A=A.json",
                         "--reference", "B=B.json", "--declare", "A",
                         "--format", "json"]),
        ("lint text", ["validate", "battery.json", "--lint"]),
        ("lint json", ["validate", "battery.json", "--lint",
                       "--format", "json"]),
        ("against text", ["validate", "obs.json", "--against", "public-1"]),
        ("against json", ["validate", "obs.json", "--against", "public-1",
                          "--format", "json"]),
    ]

    def _run_in(self, folder, args, extra_files):
        for name, data in extra_files.items():
            (Path(folder) / name).write_bytes(data)
        return run_cli(*args, cwd=folder)

    def test_identical_inputs_give_identical_bytes(self):
        extra = {
            "obs.json": observation_bytes("O", PO2),
            "second.json": observation_bytes("W", PO2),
            "A.json": observation_bytes("A", PA),
            "B.json": observation_bytes("B", PB),
            "battery.json":
                (REPO / "sieve_probe" / "data" / "public-1.json").read_bytes(),
        }
        for name, args in self.CASES:
            with tempfile.TemporaryDirectory() as first, \
                    tempfile.TemporaryDirectory() as second:
                one = self._run_in(first, args, extra)
                two = self._run_in(second, args, extra)
            self.assertEqual(one.returncode, two.returncode, name)
            self.assertEqual(one.stdout, two.stdout, name)
            self.assertTrue(one.stdout, name)
        with tempfile.TemporaryDirectory() as folder:
            args = self.CASES[0][1]
            one = self._run_in(folder, args, extra)
            two = self._run_in(folder, args, extra)
        self.assertEqual(one.stdout, two.stdout)


class Unchanged010(unittest.TestCase):
    """PB-T26: the flagless outputs of 0.1.0 stay exactly as they were."""

    def test_battery_and_validate_outputs_keep_their_bytes(self):
        for name in ("battery_text", "battery_json", "validate_O",
                     "validate_battery"):
            if name == "battery_text":
                proc = run_cli("battery")
            elif name == "battery_json":
                proc = run_cli("battery", "--format", "json")
            elif name == "validate_O":
                proc = run_cli("validate", "examples/O.json")
            else:
                proc = run_cli("validate", "examples/battery.json")
            self.assertEqual(
                hashlib.sha256(proc.stdout).hexdigest(),
                BASELINE["hashes"][name], name)

    def test_compare_text_with_one_reference_keeps_its_bytes(self):
        proc = run_cli("compare", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--declare", "A")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(
            proc.stdout.decode("utf-8"),
            BASELINE["texts"]["compare_1ref_text"])

    def test_compare_text_with_two_references_gains_only_the_margin(self):
        proc = run_cli("compare", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--reference", "B=examples/B.json",
                       "--declare", "A")
        self.assertEqual(proc.returncode, 0)
        lines = proc.stdout.decode("utf-8").splitlines()
        old = BASELINE["texts"]["compare_2ref_text"].splitlines()
        position = old.index("status: within_noise_allowance")
        self.assertEqual(lines[:position], old[:position])
        self.assertEqual(lines[position], "margin: B +0.079681 confusable")
        self.assertEqual(lines[position + 1:], old[position:])
        proc = run_cli("compare", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--reference", "B=examples/B.json",
                       "--declare", "B")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("margin: A -0.079681 confusable",
                      proc.stdout.decode("utf-8").splitlines())

    def test_the_existing_json_keys_keep_their_values(self):
        for name, references in (("compare_1ref", False),
                                 ("compare_2ref", True)):
            args = ["compare", "examples/O.json",
                    "--reference", "A=examples/A.json"]
            if references:
                args += ["--reference", "B=examples/B.json"]
            args += ["--declare", "A", "--format", "json"]
            proc = run_cli(*args)
            document = json.loads(proc.stdout.decode("utf-8"))
            self.assertEqual(strip_added_keys(document),
                             BASELINE["json"][name], name)

    def test_the_flagless_exit_codes_are_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            write_example_copies(folder)
            good = run_cli("compare", Path(folder) / "O.json",
                           "--reference", "A=%s" % (Path(folder) / "A.json"),
                           "--declare", "A")
            self.assertEqual(good.returncode, 0)
        proc = run_cli("compare", "examples/O.json",
                       "--reference", "A=examples/A.json",
                       "--reference", "B=examples/B.json",
                       "--declare", "B")
        self.assertEqual(proc.returncode, 1)


class ShippedBytes(unittest.TestCase):
    """The shipped text files keep their LF bytes on every OS.

    The CLI reports the sha256 of every input file and re-emits the bundled
    battery, so the bytes of the examples and of `data/public-1.json` are
    part of the observations. A checkout that turned the files into CRLF
    would change those bytes and the pinned hashes with them;
    `.gitattributes` pins the checkout to LF, and this test fails on any CR
    byte that slips into a shipped text file.
    """

    SKIP_PARTS = {".git", "__pycache__", "sieve_probe.egg-info",
                  ".pytest_cache", "build", "dist", ".venv"}
    SKIP_SUFFIXES = {".pyc", ".pyo", ".png", ".jpg", ".whl", ".gz"}

    def test_shipped_text_files_have_lf_bytes(self):
        checked = 0
        for path in sorted(REPO.rglob("*")):
            if path.is_dir() or self.SKIP_PARTS & set(path.parts):
                continue
            if path.suffix in self.SKIP_SUFFIXES:
                continue
            self.assertNotIn(b"\r", path.read_bytes(),
                             "%s carries a CR byte" % path)
            checked += 1
        self.assertGreaterEqual(checked, 38)


if __name__ == "__main__":
    unittest.main()
