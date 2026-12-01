"""PB-T14: a large recording stays linear in the number of samples.

The check compares one run over a small recording with one run over a
recording of four times the samples and the same cells. The wall-clock
counter is used for the ratio only; no absolute time is asserted, so a slow
machine cannot fail the test, while a quadratic engine would blow past the
bound (four times the samples would take about sixteen times as long).
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

CELL_COUNT = 2500
SMALL_SAMPLES = 20
LARGE_SAMPLES = 80


def write_recording(folder, name, samples_per_cell):
    cells = ["c%04d" % number for number in range(CELL_COUNT)]
    samples = []
    for cell_index, cell in enumerate(cells):
        for index in range(samples_per_cell):
            value = (cell_index + index) % 3
            answer = ("aa", "bb", "cc")[value]
            samples.append({"cell": cell, "sample": index,
                            "answer": answer})
    document = {"probe_obs_version": 1, "meta": {"label": name},
                "samples": samples}
    path = Path(folder) / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def run_compare(folder, observed, reference):
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(REPO)] + [environment.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    return subprocess.run(
        [sys.executable, "-m", "sieve_probe", "compare", str(observed),
         "--reference", "other=%s" % reference, "--declare", "other"],
        capture_output=True, cwd=str(folder), env=environment)


class LargeInputStaysLinear(unittest.TestCase):
    def test_quadruple_samples_do_not_square_the_run(self):
        with tempfile.TemporaryDirectory() as folder:
            observed_small = write_recording(folder, "obs-small.json",
                                             SMALL_SAMPLES)
            reference_small = write_recording(folder, "ref-small.json",
                                              SMALL_SAMPLES)
            start = time.perf_counter()
            small = run_compare(folder, observed_small, reference_small)
            small_seconds = time.perf_counter() - start

            observed_large = write_recording(folder, "obs-large.json",
                                             LARGE_SAMPLES)
            reference_large = write_recording(folder, "ref-large.json",
                                              LARGE_SAMPLES)
            start = time.perf_counter()
            large = run_compare(folder, observed_large, reference_large)
            large_seconds = time.perf_counter() - start

        self.assertEqual(small.returncode, 0, small.stdout)
        self.assertEqual(large.returncode, 0, large.stdout)
        ratio = large_seconds / small_seconds if small_seconds else 0
        # four times the samples must not square the work; the bound sits
        # far above the linear expectation (about 4) and far below the
        # quadratic one (about 16)
        self.assertLess(ratio, 8.0,
                        "the run looks quadratic: ratio %.2f" % ratio)


if __name__ == "__main__":
    unittest.main()
