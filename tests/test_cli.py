"""The command line: exit codes, byte determinism, the closed output.

Every command runs as a subprocess (`python -m sieve_probe`) so the tests
pin what a user actually sees. The output of a run must be byte-identical
for identical inputs, whatever the working folder is, and no answer string
may appear in any output.
"""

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

from sieve_probe import __version__  # noqa: E402

CELLS = ["p%02d" % number for number in range(1, 13)]


def run_cli(*args, cwd=None):
    # the working folder may be a temporary directory, so the package root
    # is always put on PYTHONPATH explicitly
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(REPO)] + [environment.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    return subprocess.run(
        [sys.executable, "-m", "sieve_probe"] + [str(a) for a in args],
        capture_output=True, cwd=str(cwd or REPO), env=environment)


def write_observation(folder, name, cells, samples_per_cell, pick):
    """A valid observation file; pick(cell index, sample index) -> answer."""
    samples = []
    for cell_index, cell in enumerate(cells):
        for index in range(samples_per_cell):
            samples.append({"cell": cell, "sample": index,
                            "answer": pick(cell_index, index)})
    document = {"probe_obs_version": 1, "meta": {"label": name},
                "samples": samples}
    path = Path(folder) / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def all_of(word):
    return lambda cell_index, index: word


def alternating(cell_index, index):
    return "alpha" if (cell_index + index) % 2 == 0 else "beta"


def prepare(folder):
    """Three recordings: alpha everywhere, alpha everywhere, beta everywhere."""
    observed = write_observation(folder, "obs.json", CELLS, 20,
                                 all_of("alpha"))
    declared = write_observation(folder, "declared.json", CELLS, 20,
                                 all_of("alpha"))
    far = write_observation(folder, "far.json", CELLS, 20, all_of("beta"))
    return observed, declared, far


class Version(unittest.TestCase):
    def test_version_output(self):
        proc = run_cli("--version")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.decode("utf-8").strip(),
                         "sieve-probe %s" % __version__)

    def test_no_command_is_a_usage_error(self):
        self.assertEqual(run_cli().returncode, 2)

    def test_unknown_command_is_a_usage_error(self):
        self.assertEqual(run_cli("nonsense").returncode, 2)


class BatteryCommand(unittest.TestCase):
    """PB-T12: the printed battery is the bundled one, in order."""

    def test_text_output_lists_the_twelve_prompts_in_order(self):
        proc = run_cli("battery")
        self.assertEqual(proc.returncode, 0)
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(lines[0], "battery public-1")
        self.assertEqual(len(lines), 13)
        for number, line in enumerate(lines[1:], 1):
            self.assertTrue(line.startswith("p%02d " % number), line)
            self.assertTrue(line.endswith("Answer with one word only."),
                            line)

    def test_json_output_matches_the_bundled_file(self):
        from sieve_probe.publicdata import bundled_battery_bytes
        proc = run_cli("battery", "--format", "json")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, bundled_battery_bytes())

    def test_battery_output_is_byte_identical_across_folders(self):
        with tempfile.TemporaryDirectory() as first, \
                tempfile.TemporaryDirectory() as second:
            one = run_cli("battery", "--format", "json", cwd=first)
            two = run_cli("battery", "--format", "json", cwd=second)
        self.assertEqual(one.stdout, two.stdout)

    def test_unknown_format_is_a_usage_error(self):
        self.assertEqual(run_cli("battery", "--format", "xml").returncode, 2)


class ValidateCommand(unittest.TestCase):
    def _write(self, folder, name, document):
        path = Path(folder) / name
        path.write_text(json.dumps(document), encoding="utf-8")
        return path

    def test_a_valid_observation_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._write(folder, "obs.json", {
                "probe_obs_version": 1,
                "samples": [{"cell": "p01", "sample": 0, "answer": "seven"}],
            })
            proc = run_cli("validate", path)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(b"format_ok: observation", proc.stdout)

    def test_a_broken_observation_names_the_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self._write(folder, "obs.json", {
                "probe_obs_version": 1,
                "meta": {"nope": "x"},
                "samples": [],
            })
            proc = run_cli("validate", path)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"format_error: unknown_meta_key", proc.stdout)

    def test_a_missing_file_names_the_reason(self):
        proc = run_cli("validate", "no-such-file.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"format_error: unreadable_file", proc.stdout)


class CompareCommand(unittest.TestCase):
    """Exit codes and the closed status words on the shared cells."""

    def test_within_allowance_and_declared_nearest_exits_zero(self):
        with tempfile.TemporaryDirectory() as folder:
            observed, declared, _ = prepare(folder)
            proc = run_cli("compare", observed,
                           "--reference", "only=%s" % declared,
                           "--declare", "only")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn(b"status: within_noise_allowance", proc.stdout)
        self.assertIn(b"nearest: nearest_is_declared", proc.stdout)

    def test_beyond_allowance_exits_one(self):
        with tempfile.TemporaryDirectory() as folder:
            observed, _, far = prepare(folder)
            proc = run_cli("compare", observed,
                           "--reference", "far=%s" % far,
                           "--declare", "far")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn(b"status: beyond_noise_allowance", proc.stdout)
        self.assertIn(b"nearest: nearest_is_declared", proc.stdout)

    def test_an_undeclared_nearest_exits_one(self):
        with tempfile.TemporaryDirectory() as folder:
            observed, declared, far = prepare(folder)
            proc = run_cli(
                "compare", observed,
                "--reference", "close=%s" % declared,
                "--reference", "far=%s" % far,
                "--declare", "far")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn(b"status: beyond_noise_allowance", proc.stdout)
        self.assertIn(b"nearest: nearest_is_other", proc.stdout)

    def test_too_few_cells_exits_two(self):
        with tempfile.TemporaryDirectory() as folder:
            observed = write_observation(folder, "obs.json", CELLS[:2], 20,
                                         all_of("alpha"))
            declared = write_observation(folder, "declared.json", CELLS[:2],
                                         20, all_of("alpha"))
            proc = run_cli("compare", observed,
                           "--reference", "only=%s" % declared,
                           "--declare", "only")
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn(b"status: too_few_samples", proc.stdout)
        self.assertIn(b"nearest: too_few_samples", proc.stdout)

    def test_too_few_samples_exits_two(self):
        with tempfile.TemporaryDirectory() as folder:
            observed = write_observation(folder, "obs.json", CELLS, 5,
                                         all_of("alpha"))
            declared = write_observation(folder, "declared.json", CELLS, 5,
                                         all_of("alpha"))
            proc = run_cli("compare", observed,
                           "--reference", "only=%s" % declared,
                           "--declare", "only")
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn(b"status: too_few_samples", proc.stdout)

    def test_a_low_total_cell_is_excluded_from_the_json(self):
        with tempfile.TemporaryDirectory() as folder:
            observed = write_observation(folder, "obs.json", CELLS, 20,
                                         all_of("alpha"))
            # the last cell holds 9 samples in the observation and 10 in the
            # reference, so its total stays below 20 and it drops
            sparse = json.loads(observed.read_text(encoding="utf-8"))
            sparse["samples"] = [s for s in sparse["samples"]
                                 if s["cell"] != CELLS[-1]]
            sparse["samples"] += [{"cell": CELLS[-1], "sample": i,
                                   "answer": "alpha"} for i in range(9)]
            observed.write_text(json.dumps(sparse), encoding="utf-8")
            declared = write_observation(folder, "declared.json", CELLS, 20,
                                         all_of("alpha"))
            sparse = json.loads(declared.read_text(encoding="utf-8"))
            sparse["samples"] = [s for s in sparse["samples"]
                                 if s["cell"] != CELLS[-1]]
            sparse["samples"] += [{"cell": CELLS[-1], "sample": i,
                                   "answer": "alpha"} for i in range(10)]
            declared.write_text(json.dumps(sparse), encoding="utf-8")
            proc = run_cli("compare", observed,
                           "--reference", "only=%s" % declared,
                           "--declare", "only", "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        document = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(document["common_cells"], 11)
        dropped = "p%02d" % len(CELLS)
        self.assertNotIn(dropped, [entry["cell"]
                                   for entry in document["per_cell"]])

    def test_usage_errors_exit_two_with_closed_words(self):
        with tempfile.TemporaryDirectory() as folder:
            observed, declared, far = prepare(folder)
            missing = run_cli("compare", observed, "--declare", "only")
            self.assertEqual(missing.returncode, 2)
            self.assertIn(b"usage_error: missing_reference", missing.stderr)
            undeclared = run_cli(
                "compare", observed, "--reference", "only=%s" % declared,
                "--declare", "other")
            self.assertEqual(undeclared.returncode, 2)
            self.assertIn(b"usage_error: declared_not_in_references",
                          undeclared.stderr)
            duplicated = run_cli(
                "compare", observed, "--reference", "only=%s" % declared,
                "--reference", "only=%s" % far, "--declare", "only")
            self.assertEqual(duplicated.returncode, 2)
            self.assertIn(b"usage_error: duplicate_reference_name",
                          duplicated.stderr)
            malformed = run_cli(
                "compare", observed, "--reference", "only" + str(declared),
                "--declare", "only")
            self.assertEqual(malformed.returncode, 2)
            self.assertIn(b"usage_error: invalid_reference_spec",
                          malformed.stderr)
            threshold = run_cli(
                "compare", observed, "--reference", "only=%s" % declared,
                "--declare", "only", "--min-samples", "0")
            self.assertEqual(threshold.returncode, 2)
            self.assertIn(b"usage_error: invalid_threshold", threshold.stderr)

    def test_a_format_error_exits_two_with_the_reason(self):
        with tempfile.TemporaryDirectory() as folder:
            observed = write_observation(folder, "obs.json", CELLS, 20,
                                         all_of("alpha"))
            broken = Path(folder) / "broken.json"
            broken.write_text("{\"probe_obs_version\": 2, \"samples\": []}",
                              encoding="utf-8")
            proc = run_cli("compare", observed,
                           "--reference", "only=%s" % broken,
                           "--declare", "only")
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"format_error: probe_version_mismatch", proc.stdout)


class Determinism(unittest.TestCase):
    """PB-T10: identical inputs give byte-identical outputs."""

    def test_compare_output_is_byte_identical_across_folders(self):
        outputs = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as folder:
                observed, declared, far = prepare(folder)
                proc = run_cli(
                    "compare", observed,
                    "--reference", "far=%s" % far,
                    "--reference", "close=%s" % declared,
                    "--declare", "far", "--format", "json", cwd=folder)
                self.assertEqual(proc.returncode, 1, proc.stdout)
                outputs.append(proc.stdout)
        self.assertEqual(outputs[0], outputs[1])
        self.assertTrue(outputs[0])

    def test_json_output_is_stable_two_times_in_a_row(self):
        with tempfile.TemporaryDirectory() as folder:
            observed, declared, _ = prepare(folder)
            first = run_cli("compare", observed,
                            "--reference", "only=%s" % declared,
                            "--declare", "only", "--format", "json")
            second = run_cli("compare", observed,
                             "--reference", "only=%s" % declared,
                             "--declare", "only", "--format", "json")
        self.assertEqual(first.stdout, second.stdout)


class JsonOutput(unittest.TestCase):
    """PB-T11: hashes go in, answer strings stay out."""

    MARKERS = ["Zzqxmarkerone", "ZzqxMarkerTwo"]

    def _prepare_with_markers(self, folder):
        observed = write_observation(
            folder, "obs.json", CELLS, 20,
            lambda cell_index, index: self.MARKERS[index % 2])
        declared = write_observation(
            folder, "declared.json", CELLS, 20,
            lambda cell_index, index: self.MARKERS[(index + 1) % 2])
        return observed, declared

    def test_answers_stay_out_and_hashes_go_in(self):
        with tempfile.TemporaryDirectory() as folder:
            observed, declared = self._prepare_with_markers(folder)
            hashes = {
                "observed": hashlib.sha256(observed.read_bytes()).hexdigest(),
                "declared": hashlib.sha256(declared.read_bytes()).hexdigest(),
            }
            proc = run_cli("compare", observed,
                           "--reference", "only=%s" % declared,
                           "--declare", "only", "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        text = proc.stdout.decode("utf-8")
        for marker in self.MARKERS:
            self.assertNotIn(marker, text)
            self.assertNotIn(marker.lower(), text)
        document = json.loads(text)
        inputs = {entry["name"]: entry for entry in document["inputs"]}
        self.assertEqual(set(inputs), {"observation", "only"})
        self.assertEqual(inputs["observation"]["file"], "obs.json")
        self.assertEqual(inputs["only"]["file"], "declared.json")
        self.assertEqual(inputs["observation"]["sha256"],
                         hashes["observed"])
        self.assertEqual(inputs["only"]["sha256"], hashes["declared"])
        # the closed words and the numbers are there
        self.assertEqual(document["probe_version"], 1)
        self.assertEqual(document["status"], "within_noise_allowance")
        self.assertRegex(document["s_obs"], r"^\d+\.\d{6}$")
        self.assertEqual(document["references"][0]["rank"], 1)
        self.assertEqual(len(document["per_cell"]), 12)
        for entry in document["per_cell"]:
            self.assertRegex(entry["distances"]["only"], r"^\d+\.\d{6}$")

    def test_the_text_output_carries_no_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            observed, declared = self._prepare_with_markers(folder)
            proc = run_cli("compare", observed,
                           "--reference", "only=%s" % declared,
                           "--declare", "only")
        text = proc.stdout.decode("utf-8")
        for marker in self.MARKERS:
            self.assertNotIn(marker, text)
            self.assertNotIn(marker.lower(), text)


if __name__ == "__main__":
    unittest.main()
