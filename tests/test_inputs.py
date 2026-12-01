"""The closed reason words for observation and battery files.

Every format problem is reported as one closed word (the list is pinned in
the README and in docs/normalization.md). One test per word: the input is
built from a valid observation (or battery) and one aspect is broken.
"""

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from sieve_probe.inputs import (  # noqa: E402
    FormatError, build_battery, build_observation, validate_file)


def valid_observation():
    return {
        "probe_obs_version": 1,
        "meta": {"label": "example", "collected_on": "2026-11-29",
                 "setting": "temperature 1.0"},
        "samples": [
            {"cell": "p01", "sample": 0, "answer": "seven"},
            {"cell": "p01", "sample": 1, "answer": "Seven."},
            {"cell": "p02", "sample": 0, "answer": "blue"},
        ],
    }


def valid_battery():
    return {
        "probe_battery_version": 1,
        "cells": [
            {"id": "p01", "prompt": "Name a color. Answer with one word only."},
            {"id": "p02", "prompt": "Name a fruit. Answer with one word only."},
        ],
    }


class ObservationWords(unittest.TestCase):
    def _broken(self, mutate):
        document = valid_observation()
        mutate(document)
        return build_observation(document)

    def _raises(self, mutate, word):
        with self.assertRaises(FormatError) as caught:
            self._broken(mutate)
        self.assertEqual(caught.exception.word, word)

    def test_valid_observation_passes(self):
        record = build_observation(valid_observation())
        self.assertEqual(sorted(record.cells), ["p01", "p02"])

    def test_wrong_version(self):
        self._raises(lambda d: d.update(probe_obs_version=2),
                     "probe_version_mismatch")

    def test_missing_version(self):
        def mutate(document):
            del document["probe_obs_version"]
        self._raises(mutate, "probe_version_mismatch")

    def test_version_true_is_not_one(self):
        self._raises(lambda d: d.update(probe_obs_version=True),
                     "probe_version_mismatch")

    def test_unknown_top_key(self):
        self._raises(lambda d: d.update(extra=1), "unknown_top_key")

    def test_missing_samples(self):
        def mutate(document):
            del document["samples"]
        self._raises(mutate, "missing_top_key")

    def test_meta_not_object(self):
        self._raises(lambda d: d.update(meta=3), "meta_not_object")

    def test_unknown_meta_key(self):
        self._raises(lambda d: d["meta"].update(foo="x"), "unknown_meta_key")

    def test_meta_value_not_string(self):
        self._raises(lambda d: d["meta"].update(label=3),
                     "meta_value_not_string")

    def test_meta_may_be_omitted(self):
        def mutate(document):
            del document["meta"]
        record = self._broken(mutate)
        self.assertEqual(sorted(record.cells), ["p01", "p02"])

    def test_samples_not_list(self):
        self._raises(lambda d: d.update(samples={}), "samples_not_list")

    def test_sample_entry_not_object(self):
        self._raises(lambda d: d.update(samples=[1]),
                     "sample_entry_not_object")

    def test_unknown_sample_key(self):
        def mutate(document):
            document["samples"][0]["extra"] = 1
        self._raises(mutate, "unknown_sample_key")

    def test_cell_not_string(self):
        def mutate(document):
            document["samples"][0]["cell"] = 3
        self._raises(mutate, "cell_not_string")

    def test_answer_not_string(self):
        def mutate(document):
            document["samples"][0]["answer"] = 3
        self._raises(mutate, "answer_not_string")

    def test_sample_not_integer(self):
        def mutate(document):
            document["samples"][0]["sample"] = "0"
        self._raises(mutate, "sample_not_integer")

    def test_sample_gap(self):
        def mutate(document):
            # p01 then holds the indices 2 and 1: no zero, no duplicate
            document["samples"][0]["sample"] = 2
        self._raises(mutate, "sample_sequence_gap")

    def test_sample_duplicate(self):
        def mutate(document):
            document["samples"][1]["sample"] = 0
        self._raises(mutate, "sample_sequence_duplicate")

    def test_sequences_are_per_cell(self):
        # the same index numbers in two different cells are fine
        document = valid_observation()
        document["samples"].append(
            {"cell": "p02", "sample": 1, "answer": "red"})
        record = build_observation(document)
        self.assertEqual(record.cells["p02"].total, 2)

    def test_empty_answers_collapse_into_one_value(self):
        document = valid_observation()
        document["samples"] = [
            {"cell": "p01", "sample": 0, "answer": ""},
            {"cell": "p01", "sample": 1, "answer": "   "},
        ]
        record = build_observation(document)
        self.assertEqual(record.cells["p01"].counts, {None: 2})


class BatteryWords(unittest.TestCase):
    def _broken(self, mutate):
        document = valid_battery()
        mutate(document)
        return build_battery(document)

    def _raises(self, mutate, word):
        with self.assertRaises(FormatError) as caught:
            self._broken(mutate)
        self.assertEqual(caught.exception.word, word)

    def test_valid_battery_passes(self):
        battery = build_battery(valid_battery())
        self.assertEqual([cell_id for cell_id, _ in battery], ["p01", "p02"])

    def test_wrong_version(self):
        self._raises(lambda d: d.update(probe_battery_version=2),
                     "probe_version_mismatch")

    def test_unknown_top_key(self):
        self._raises(lambda d: d.update(extra=1), "unknown_top_key")

    def test_missing_cells(self):
        def mutate(document):
            del document["cells"]
        self._raises(mutate, "missing_top_key")

    def test_cells_not_list(self):
        self._raises(lambda d: d.update(cells={}), "cells_not_list")

    def test_cell_entry_not_object(self):
        self._raises(lambda d: d.update(cells=[1]),
                     "cell_entry_not_object")

    def test_unknown_cell_key(self):
        def mutate(document):
            document["cells"][0]["extra"] = 1
        self._raises(mutate, "unknown_cell_key")

    def test_cell_id_not_string(self):
        def mutate(document):
            document["cells"][0]["id"] = 3
        self._raises(mutate, "cell_id_not_string")

    def test_prompt_not_string(self):
        def mutate(document):
            document["cells"][0]["prompt"] = None
        self._raises(mutate, "prompt_not_string")

    def test_duplicate_cell_id(self):
        def mutate(document):
            document["cells"][1]["id"] = "p01"
        self._raises(mutate, "duplicate_cell_id")


class StructureWords(unittest.TestCase):
    def test_not_json(self):
        from sieve_probe.inputs import parse_json
        with self.assertRaises(FormatError) as caught:
            parse_json(b"{nope")
        self.assertEqual(caught.exception.word, "not_json")

    def test_not_object(self):
        from sieve_probe.inputs import validate_document
        with self.assertRaises(FormatError) as caught:
            validate_document([1, 2])
        self.assertEqual(caught.exception.word, "not_object")

    def test_neither_version_key_is_a_mismatch(self):
        from sieve_probe.inputs import validate_document
        with self.assertRaises(FormatError) as caught:
            validate_document({"something": 1})
        self.assertEqual(caught.exception.word, "probe_version_mismatch")

    def test_both_version_keys_is_a_mismatch(self):
        from sieve_probe.inputs import validate_document
        document = valid_observation()
        document.update(probe_battery_version=1)
        with self.assertRaises(FormatError) as caught:
            validate_document(document)
        self.assertEqual(caught.exception.word, "probe_version_mismatch")


class FileLevel(unittest.TestCase):
    def test_validate_file_observation(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "obs.json"
            path.write_text(json.dumps(valid_observation()), encoding="utf-8")
            kind, cells, samples = validate_file(path)
            self.assertEqual(kind, "observation")
            self.assertEqual((cells, samples), (2, 3))

    def test_validate_file_battery(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "battery.json"
            path.write_text(json.dumps(valid_battery()), encoding="utf-8")
            kind, cells, _ = validate_file(path)
            self.assertEqual(kind, "battery")
            self.assertEqual(cells, 2)


if __name__ == "__main__":
    unittest.main()
