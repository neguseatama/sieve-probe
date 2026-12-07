"""Sieve Probe acceptance tests: the version, the workflows, the docs and
the README output examples (PB-T27 and PB-T28).

What is fixed here (the version pins move with the release; 0.3.0 at the
moment):
  - The version is the current one in the module, pyproject.toml, the
    CHANGELOG and both README titles; tests/test_structure.py reads it
    from pyproject.toml instead of repeating it.
  - test.yml reads the version from pyproject.toml; release.yml retries
    the draft-asset check up to six times, five seconds apart.
  - Every version statement in docs/ agrees with pyproject.toml.
  - The README and the docs show the commands and words, and every
    marked output example equals the real output of its command.
  - The closed-word lists in both READMEs match the implementation.
"""

import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import sieve_probe  # noqa: E402
from sieve_probe import checks, cli, collect, engine, inputs  # noqa: E402

WORKFLOWS = REPO / ".github" / "workflows"
NO_WORKFLOWS = "workflow files are not part of the sdist"
EXAMPLE_MARKER = re.compile(
    r"<!-- probe-example: (.+?) -->\n+```(?:text|json)\n(.*?)\n```", re.S)
VOCAB_SECTION = re.compile(
    r"(?ms)^## (?:Closed words|閉じた語)\n(.*?)(?=^## |\Z)")
VOCAB_WORD = re.compile(r"`([a-z]+(?:_[a-z]+)*)`")

STATUS_WORDS = {
    engine.WITHIN, engine.BEYOND, engine.NEAREST_DECLARED,
    engine.NEAREST_OTHER, engine.TOO_FEW, engine.MEASURED,
    engine.DECLARED_SEPARATED, engine.CONFUSABLE, engine.OTHER_SEPARATED,
}
REASON_WORDS = {
    inputs.UNREADABLE_FILE, inputs.NOT_JSON, inputs.NOT_OBJECT,
    inputs.PROBE_VERSION_MISMATCH, inputs.UNKNOWN_TOP_KEY,
    inputs.MISSING_TOP_KEY, inputs.META_NOT_OBJECT,
    inputs.UNKNOWN_META_KEY, inputs.META_VALUE_NOT_STRING,
    inputs.SAMPLES_NOT_LIST, inputs.SAMPLE_ENTRY_NOT_OBJECT,
    inputs.UNKNOWN_SAMPLE_KEY, inputs.CELL_NOT_STRING,
    inputs.ANSWER_NOT_STRING, inputs.SAMPLE_NOT_INTEGER,
    inputs.SAMPLE_SEQUENCE_GAP, inputs.SAMPLE_SEQUENCE_DUPLICATE,
    inputs.CELLS_NOT_LIST, inputs.CELL_ENTRY_NOT_OBJECT,
    inputs.UNKNOWN_CELL_KEY, inputs.CELL_ID_NOT_STRING,
    inputs.PROMPT_NOT_STRING, inputs.DUPLICATE_CELL_ID,
}
USAGE_WORDS = {
    cli.MISSING_REFERENCE, cli.DUPLICATE_REFERENCE_NAME,
    cli.INVALID_REFERENCE_SPEC, cli.DECLARED_NOT_IN_REFERENCES,
    cli.INVALID_THRESHOLD, cli.LINT_NEEDS_BATTERY,
    cli.AGAINST_NEEDS_OBSERVATION, cli.SAMPLE_OUT_OF_RANGE,
    cli.BAD_TEMPLATE, cli.BAD_PATH, cli.ID_TEMPLATE_REQUIRED,
    cli.ID_FIELD_REQUIRED, cli.OUTPUT_EXISTS,
}
FINDING_WORDS = {
    checks.DUPLICATE_PROMPT, checks.SIMILAR_PROMPT,
    checks.CELL_NOT_IN_BATTERY, checks.BATTERY_CELL_NOT_OBSERVED,
}
IMPORT_FINDING_WORDS = set(collect.IMPORT_FINDING_WORDS)
MERGE_FINDING_WORDS = set(collect.MERGE_FINDING_WORDS)


class Version020(unittest.TestCase):
    """PB-T27: the version pins across the module, the metadata, the
    CHANGELOG, the READMEs and the tests; they move with the release."""

    PYPROJECT = (REPO / "pyproject.toml").read_text(encoding="utf-8")

    def test_the_module_version(self):
        self.assertEqual(sieve_probe.__version__, "0.6.0")

    def test_pyproject_version(self):
        m = re.search(r'(?m)^version = "([^"]+)"', self.PYPROJECT)
        self.assertEqual(m.group(1), sieve_probe.__version__)

    def test_the_changelog_section(self):
        changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
        m = re.search(r"(?m)^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$",
                      changelog)
        self.assertEqual(m.groups(), ("0.6.0", "2026-12-07"))

    def test_the_readme_titles(self):
        for name in ("README.md", "README.ja.md"):
            text = (REPO / name).read_text(encoding="utf-8")
            title = "# Sieve Probe v0.6.0"
            self.assertIn(title, text, name)
            self.assertEqual(text.count(title), 1, name)

    def test_the_structure_test_reads_the_version_from_pyproject(self):
        source = (REPO / "tests" / "test_structure.py").read_text(
            encoding="utf-8")
        self.assertIn("pyproject.toml", source)
        self.assertNotIn('VERSION = "0.1.0"', source)
        self.assertNotIn('VERSION = "0.2.0"', source)
        self.assertNotIn('VERSION = "0.3.0"', source)

    def test_the_manifest_ships_the_examples(self):
        manifest = (REPO / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("recursive-include examples *.json *.md", manifest)


class Workflows020(unittest.TestCase):
    """PB-T27: the workflow pins (the retry, the version source)."""

    def setUp(self):
        if not WORKFLOWS.is_dir():
            self.skipTest(NO_WORKFLOWS)
        self.release = (WORKFLOWS / "release.yml").read_text("utf-8")
        self.test = (WORKFLOWS / "test.yml").read_text("utf-8")

    def test_the_draft_check_retries_six_times(self):
        step = re.split(r"^      - ", self.release, flags=re.M)
        bodies = [part for part in step
                  if "verify the draft Release" in part]
        self.assertEqual(len(bodies), 1)
        body = bodies[0]
        for needle in (
                "for i in 1 2 3 4 5 6; do",
                'gh api "repos/${GITHUB_REPOSITORY}/releases?per_page=100"'
                " > releases.json",
                "if python tools/check_release_assets.py --release-json "
                'releases.json --tag "$GITHUB_REF_NAME"; then exit 0; fi',
                "sleep 5",
                "exit 1"):
            self.assertIn(needle, body, needle)

    def test_the_action_versions_stay_pinned(self):
        for needle in ("uses: actions/checkout@v7",
                       "uses: actions/setup-python@v7",
                       "uses: actions/upload-artifact@v7",
                       "uses: actions/attest-build-provenance@v4"):
            self.assertIn(needle, self.release, needle)

    def test_the_test_workflow_reads_the_version_from_pyproject(self):
        self.assertIn("pyproject.toml", self.test)
        self.assertNotIn("sieve_probe-0.", self.test)
        self.assertGreaterEqual(self.test.count("pyproject.toml"), 2)


class DocVersions(unittest.TestCase):
    """PB-T27: the version statements in the docs agree with the
    pyproject version, and the reading docs exist."""

    def test_the_reading_docs_exist(self):
        for name in ("reading.md", "reading.ja.md"):
            self.assertTrue((REPO / "docs" / name).is_file(), name)

    def test_doc_version_statements_match_pyproject(self):
        version = re.search(r'(?m)^version = "([^"]+)"',
                            self.PYPROJECT_TEXT()).group(1)
        for doc in sorted((REPO / "docs").glob("*.md")):
            text = doc.read_text(encoding="utf-8")
            for found in re.finditer(r"Sieve Probe (\d+\.\d+\.\d+)", text):
                self.assertEqual(found.group(1), version,
                                 "%s: %s" % (doc.name, found.group(0)))

    @staticmethod
    def PYPROJECT_TEXT():
        return (REPO / "pyproject.toml").read_text(encoding="utf-8")


class DocsAndExamples(unittest.TestCase):
    """PB-T28: the README and the docs carry the new commands, the new
    words and output examples that equal the real output."""

    def _readmes_and_docs(self):
        return [(REPO / "README.md"), (REPO / "README.ja.md"),
                (REPO / "docs" / "collecting.md"),
                (REPO / "docs" / "collecting.ja.md"),
                (REPO / "docs" / "reading.md"),
                (REPO / "docs" / "reading.ja.md")]

    def test_the_readmes_carry_the_commands_and_words(self):
        vocabulary = (STATUS_WORDS | FINDING_WORDS | USAGE_WORDS
                      | IMPORT_FINDING_WORDS | MERGE_FINDING_WORDS)
        for name in ("README.md", "README.ja.md"):
            text = (REPO / name).read_text(encoding="utf-8")
            for token in ("stability", "series", "margin", "--top",
                          "--lint", "--against", "plan", "import",
                          "merge", "--missing", "--allow-partial",
                          "--collected-on", "coverage", "--gaps",
                          "--id-template", "--id-field", "--answer-path"):
                self.assertIn(token, text, "%s: %s" % (name, token))
            for word in vocabulary:
                self.assertIn("`%s`" % word, text, "%s: %s" % (name, word))

    def test_the_reading_docs_carry_the_margin_and_the_top_cells(self):
        for name in ("reading.md", "reading.ja.md"):
            text = (REPO / "docs" / name).read_text(encoding="utf-8")
            for word in (engine.DECLARED_SEPARATED, engine.CONFUSABLE,
                         engine.OTHER_SEPARATED, "contribution",
                         "noise_obs", "noise_ref"):
                self.assertIn(word, text, "%s: %s" % (name, word))

    def test_the_output_examples_match_the_real_output(self):
        checked = 0
        for path in self._readmes_and_docs():
            text = path.read_text(encoding="utf-8")
            for command, expected in EXAMPLE_MARKER.findall(text):
                args = shlex.split(command)
                proc = subprocess.run(
                    [sys.executable, "-m", "sieve_probe"] + args,
                    capture_output=True, cwd=str(REPO))
                self.assertIn(proc.returncode, (0, 1),
                              "%s: %s\n%s" % (path.name, command,
                                              proc.stderr))
                self.assertEqual(
                    proc.stdout.decode("utf-8"), expected + "\n",
                    "%s: %s" % (path.name, command))
                checked += 1
        self.assertGreaterEqual(checked, 8)

    def test_the_closed_word_lists_match_the_implementation(self):
        vocabulary = (STATUS_WORDS | REASON_WORDS | USAGE_WORDS
                      | FINDING_WORDS | IMPORT_FINDING_WORDS
                      | MERGE_FINDING_WORDS)
        for name in ("README.md", "README.ja.md"):
            text = (REPO / name).read_text(encoding="utf-8")
            found = VOCAB_SECTION.search(text)
            self.assertIsNotNone(found, name)
            words = set(VOCAB_WORD.findall(found.group(1)))
            self.assertEqual(words, vocabulary,
                             "%s: missing %s, extra %s" % (
                                 name, sorted(vocabulary - words),
                                 sorted(words - vocabulary)))


if __name__ == "__main__":
    unittest.main()
