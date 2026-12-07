"""Sieve Probe 0.6.0 acceptance tests: the id-template plan and the
wrapped-response import (PB-T50 to PB-T56).

What is fixed here:
  - `plan --id-template TEMPLATE` adds an `id` column to every request
    line, derived from `{cell}` and `{sample}`, and leaves the plain
    `plan` output byte-identical to 0.5.0.
  - `import --id-field NAME --id-template TEMPLATE --answer-path PATH`
    reads a wrapped response file: the cell and the sample come from the
    id field via the template, and the answer comes from a dotted path
    into the JSON object. The plain `import` output is unchanged.
  - The new findings (`id_unparsable`, `answer_missing`,
    `answer_not_text`) and the new usage words (`bad_template`,
    `bad_path`, `id_template_required`, `id_field_required`) keep the
    closed-vocabulary shape, and the 0.5.0 outputs, vocabulary and pins
    stay as they are.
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

RESPONSES = "examples/responses.jsonl"

PLAN_ID_FIRST_TWO = (
    '{"cell":"p01","id":"p01:0","prompt":"Pick a whole number between 1 '
    'and 10. Answer with one word only.","sample":0}\n'
    '{"cell":"p01","id":"p01:1","prompt":"Pick a whole number between 1 '
    'and 10. Answer with one word only.","sample":1}\n')

# the flagged outputs of 0.5.0 on the shipped files; the tree must
# reproduce them exactly (PB-T55)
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


def write_bytes(folder, name, data):
    path = Path(folder) / name
    path.write_bytes(data)
    return path


def wrapped_responses(folder, name="wrapped.jsonl", shuffled=False):
    """The shipped responses.jsonl wrapped into a nested form.

    Each line `{"cell":C,"sample":S,"answer":A}` becomes
    `{"id":"C:S","response":{"choices":[{"message":{"content":A}}]}}`.
    """
    lines = []
    with open(REPO / RESPONSES, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                entry = json.loads(line)
                wrapped = {
                    "id": "%s:%d" % (entry["cell"], entry["sample"]),
                    "response": {"choices": [{"message": {
                        "content": entry["answer"]}}]}}
                lines.append(json.dumps(wrapped, ensure_ascii=False))
    if shuffled:
        import random
        rnd = random.Random(12345)
        rnd.shuffle(lines)
    data = ("\n".join(lines) + "\n").encode("utf-8")
    return write_bytes(folder, name, data)


def mutated_wrapped(folder, mutator, name="wrapped.jsonl"):
    """The wrapped responses with one line changed by `mutator`."""
    lines = []
    with open(REPO / RESPONSES, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                entry = json.loads(line)
                wrapped = {
                    "id": "%s:%d" % (entry["cell"], entry["sample"]),
                    "response": {"choices": [{"message": {
                        "content": entry["answer"]}}]}}
                lines.append(wrapped)
    mutator(lines)
    data = ("\n".join(json.dumps(w, ensure_ascii=False) for w in lines)
            + "\n").encode("utf-8")
    return write_bytes(folder, name, data)


class PlanIdTemplate(unittest.TestCase):
    """PB-T50: plan --id-template adds the id column."""

    def test_the_first_two_lines_carry_the_id_column(self):
        proc = run_cli("plan", "public-1", "--samples", "2",
                       "--id-template", "{cell}:{sample}")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        lines = proc.stdout.decode("utf-8").splitlines()
        self.assertEqual(lines[:2], PLAN_ID_FIRST_TWO.rstrip("\n").split("\n"))

    def test_the_plain_plan_output_is_unchanged(self):
        proc = run_cli("plan", "public-1", "--samples", "10")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(hashlib.sha256(proc.stdout).hexdigest(),
                         OUTPUT_PINS[7][1])

    def test_the_id_column_is_between_cell_and_prompt(self):
        proc = run_cli("plan", "public-1", "--samples", "1",
                       "--id-template", "{cell}:{sample}")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        entry = json.loads(proc.stdout.decode("utf-8").splitlines()[0])
        self.assertEqual(list(entry), ["cell", "id", "prompt", "sample"])
        self.assertEqual(entry["id"], "p01:0")

    def test_the_id_template_works_with_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            partial = write_bytes(folder, "partial.json",
                                  (REPO / "examples" / "partial.json")
                                  .read_bytes())
            proc = run_cli("plan", "public-1", "--samples", "10",
                           "--missing", str(partial),
                           "--id-template", "{cell}:{sample}")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            line = proc.stdout.decode("utf-8").splitlines()[0]
            entry = json.loads(line)
            self.assertEqual(entry["id"], "p07:4")
            self.assertEqual(list(entry), ["cell", "id", "prompt", "sample"])

    def test_two_runs_are_byte_identical(self):
        a = run_cli("plan", "public-1", "--samples", "10",
                    "--id-template", "{cell}:{sample}")
        b = run_cli("plan", "public-1", "--samples", "10",
                    "--id-template", "{cell}:{sample}")
        self.assertEqual(a.stdout, b.stdout)

    def test_a_bad_template_is_refused(self):
        for template in ("{cell}", "{sample}", "{cell}{sample}",
                         "{cell}:{sample}:{extra}", "{cell}:{cell}",
                         "no placeholders"):
            proc = run_cli("plan", "public-1", "--samples", "1",
                           "--id-template", template)
            self.assertEqual(proc.returncode, 2, template)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: bad_template\n", template)
            self.assertEqual(proc.stdout, b"")


class ImportRoundTrip(unittest.TestCase):
    """PB-T51: the wrapped import round-trips to the plain import."""

    def test_the_wrapped_import_matches_the_plain_import(self):
        with tempfile.TemporaryDirectory() as folder:
            wrapped = wrapped_responses(folder)
            base_out = Path(folder) / "base.json"
            proc_base = run_cli("import", RESPONSES, "--battery", "public-1",
                                "--label", "O", "--collected-on",
                                "2026-12-01", "-o", str(base_out))
            self.assertEqual(proc_base.returncode, 0, proc_base.stdout)
            wrapped_out = Path(folder) / "wrapped.json"
            proc = run_cli("import", str(wrapped), "--battery", "public-1",
                           "--label", "O", "--collected-on", "2026-12-01",
                           "--id-field", "id", "--id-template",
                           "{cell}:{sample}", "--answer-path",
                           "response.choices.0.message.content",
                           "-o", str(wrapped_out))
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(proc.stderr, b"")
            self.assertEqual(proc.stdout.decode("utf-8"),
                             "imported: 12 cells, 36 samples (%s)\n"
                             % str(wrapped_out))
            self.assertEqual(wrapped_out.read_bytes(),
                             base_out.read_bytes())

    def test_the_input_order_does_not_change_the_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            straight = wrapped_responses(folder, "straight.jsonl")
            shuffled = wrapped_responses(folder, "shuffled.jsonl",
                                         shuffled=True)
            out_a = Path(folder) / "a.json"
            out_b = Path(folder) / "b.json"
            args = ["--battery", "public-1", "--label", "O",
                    "--collected-on", "2026-12-01", "--id-field", "id",
                    "--id-template", "{cell}:{sample}", "--answer-path",
                    "response.choices.0.message.content", "-o"]
            proc_a = run_cli("import", str(straight), *args, str(out_a))
            proc_b = run_cli("import", str(shuffled), *args, str(out_b))
            self.assertEqual(proc_a.returncode, 0, proc_a.stdout)
            self.assertEqual(proc_b.returncode, 0, proc_b.stdout)
            self.assertEqual(out_a.read_bytes(), out_b.read_bytes())


class ImportFindings(unittest.TestCase):
    """PB-T52: the new findings, the exit codes and the partial range."""

    def _import(self, folder, wrapped, name="out.json", extra=()):
        output = Path(folder) / name
        proc = run_cli("import", str(wrapped), "--battery", "public-1",
                       "--label", "O", "--collected-on", "2026-12-01",
                       "--id-field", "id", "--id-template",
                       "{cell}:{sample}", "--answer-path",
                       "response.choices.0.message.content",
                       "-o", str(output), *extra)
        return proc, output

    def test_an_unparsable_id_is_reported_with_its_line_number(self):
        def mutate(lines):
            lines[3]["id"] = "p01-0"
        with tempfile.TemporaryDirectory() as folder:
            wrapped = mutated_wrapped(folder, mutate)
            proc, output = self._import(folder, wrapped)
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertEqual(proc.stderr, b"")
            self.assertFalse(output.exists())
            self.assertIn("id_unparsable 4", proc.stdout.decode("utf-8"))

    def test_a_missing_answer_path_is_reported(self):
        def mutate(lines):
            del lines[5]["response"]["choices"]
        with tempfile.TemporaryDirectory() as folder:
            wrapped = mutated_wrapped(folder, mutate)
            proc, output = self._import(folder, wrapped)
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertFalse(output.exists())
            self.assertIn("answer_missing 6", proc.stdout.decode("utf-8"))

    def test_a_non_text_answer_is_reported(self):
        def mutate(lines):
            lines[7]["response"]["choices"][0]["message"]["content"] = 3
        with tempfile.TemporaryDirectory() as folder:
            wrapped = mutated_wrapped(folder, mutate)
            proc, output = self._import(folder, wrapped)
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertFalse(output.exists())
            self.assertIn("answer_not_text 8", proc.stdout.decode("utf-8"))

    def test_allow_partial_does_not_forgive_the_new_findings(self):
        def mutate(lines):
            lines[3]["id"] = "p01-0"
        with tempfile.TemporaryDirectory() as folder:
            wrapped = mutated_wrapped(folder, mutate)
            proc, output = self._import(folder, wrapped,
                                        extra=["--allow-partial"])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertFalse(output.exists())
            self.assertIn("id_unparsable 4", proc.stdout.decode("utf-8"))

    def test_only_one_finding_per_line(self):
        def mutate(lines):
            lines[3]["id"] = "p01-0"
            del lines[3]["response"]["choices"]
        with tempfile.TemporaryDirectory() as folder:
            wrapped = mutated_wrapped(folder, mutate)
            proc, output = self._import(folder, wrapped)
            self.assertEqual(proc.returncode, 1, proc.stdout)
            out = proc.stdout.decode("utf-8")
            # the id is checked before the answer path, so only
            # id_unparsable appears for that line (the missing_response
            # lines for the absent slots follow, as in the plain import)
            self.assertIn("id_unparsable 4\n", out)
            self.assertNotIn("answer_missing 4", out)
            self.assertNotIn("answer_not_text 4", out)


class ImportUsageErrors(unittest.TestCase):
    """PB-T53: the usage words for the new options."""

    def test_id_field_without_id_template_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            wrapped = wrapped_responses(folder)
            output = Path(folder) / "out.json"
            proc = run_cli("import", str(wrapped), "--battery", "public-1",
                           "--label", "O", "--collected-on", "2026-12-01",
                           "--id-field", "id", "-o", str(output))
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: id_template_required\n")

    def test_id_template_without_id_field_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            wrapped = wrapped_responses(folder)
            output = Path(folder) / "out.json"
            proc = run_cli("import", str(wrapped), "--battery", "public-1",
                           "--label", "O", "--collected-on", "2026-12-01",
                           "--id-template", "{cell}:{sample}",
                           "-o", str(output))
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(stderr_of(proc),
                             b"usage_error: id_field_required\n")

    def test_a_bad_path_is_refused(self):
        for path in ("a..b", "a.-1.b", ".a", "a.", "a."):
            with tempfile.TemporaryDirectory() as folder:
                wrapped = wrapped_responses(folder)
                output = Path(folder) / "out.json"
                proc = run_cli("import", str(wrapped), "--battery",
                               "public-1", "--label", "O",
                               "--collected-on", "2026-12-01",
                               "--id-field", "id", "--id-template",
                               "{cell}:{sample}", "--answer-path", path,
                               "-o", str(output))
                self.assertEqual(proc.returncode, 2, path)
                self.assertEqual(stderr_of(proc),
                                 b"usage_error: bad_path\n", path)

    def test_a_bad_id_template_is_refused(self):
        for template in ("{cell}", "{sample}", "{cell}{sample}"):
            with tempfile.TemporaryDirectory() as folder:
                wrapped = wrapped_responses(folder)
                output = Path(folder) / "out.json"
                proc = run_cli("import", str(wrapped), "--battery",
                               "public-1", "--label", "O",
                               "--collected-on", "2026-12-01",
                               "--id-field", "id", "--id-template",
                               template, "--answer-path",
                               "response.choices.0.message.content",
                               "-o", str(output))
                self.assertEqual(proc.returncode, 2, template)
                self.assertEqual(stderr_of(proc),
                                 b"usage_error: bad_template\n", template)

    def test_the_plain_import_without_the_new_options_is_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            wrapped = wrapped_responses(folder)
            output = Path(folder) / "out.json"
            # the wrapped form is not the plain form, so this must fail
            # with bad_line, not a usage error; --samples is given so the
            # expected range is known even when no line parses
            proc = run_cli("import", str(wrapped), "--battery", "public-1",
                           "--label", "O", "--collected-on", "2026-12-01",
                           "--samples", "3", "-o", str(output))
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertIn(b"bad_line", proc.stdout)


class MarkedAnswersStayOutOfTheStreams(unittest.TestCase):
    """PB-T54: marked answers never reach the standard streams."""

    def test_plan_id_template_prints_no_answers(self):
        proc = run_cli("plan", "public-1", "--samples", "1",
                       "--id-template", "{cell}:{sample}")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for marker in MARKERS:
            self.assertNotIn(marker.encode(), proc.stdout)
            self.assertNotIn(marker.lower().encode(), proc.stdout)

    def test_import_streams_carry_no_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            # build a wrapped file with marked answers; --samples 1 and
            # --allow-partial let the four cells write despite the rest
            lines = []
            for i, (cell, sample, answer) in enumerate(
                    [("p01", 0, MARKERS[0]), ("p01", 1, MARKERS[1]),
                     ("p02", 0, "a"), ("p02", 1, "b")]):
                lines.append(json.dumps({
                    "id": "%s:%d" % (cell, sample),
                    "response": {"choices": [{"message": {
                        "content": answer}}]}}, ensure_ascii=False))
            wrapped = write_bytes(folder, "wrapped.jsonl",
                                  ("\n".join(lines) + "\n").encode("utf-8"))
            output = Path(folder) / "out.json"
            proc = run_cli("import", str(wrapped), "--battery", "public-1",
                           "--label", "O", "--collected-on", "2026-12-01",
                           "--id-field", "id", "--id-template",
                           "{cell}:{sample}", "--answer-path",
                           "response.choices.0.message.content",
                           "--samples", "2", "--allow-partial",
                           "-o", str(output))
            self.assertEqual(proc.returncode, 0, proc.stdout)
            streams = proc.stdout + proc.stderr
            for marker in MARKERS:
                self.assertNotIn(marker.encode(), streams)
                self.assertNotIn(marker.lower().encode(), streams)
            # the answers stay in the file alone
            for marker in MARKERS:
                self.assertIn(marker.encode(), output.read_bytes())


class ExistingOutputsUnchanged(unittest.TestCase):
    """PB-T55: the 0.5.0 outputs, vocabulary and pins stay as they are."""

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


class VersionAndStructure060(unittest.TestCase):
    """PB-T56: the version, the changelog and the structure pins."""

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
        self.assertEqual(collect.ID_UNPARSABLE, "id_unparsable")
        self.assertEqual(collect.ANSWER_MISSING, "answer_missing")
        self.assertEqual(collect.ANSWER_NOT_TEXT, "answer_not_text")
        self.assertEqual(cli.BAD_TEMPLATE, "bad_template")
        self.assertEqual(cli.BAD_PATH, "bad_path")
        self.assertEqual(cli.ID_TEMPLATE_REQUIRED, "id_template_required")
        self.assertEqual(cli.ID_FIELD_REQUIRED, "id_field_required")

    def test_no_vendor_names_in_public_surfaces(self):
        # the public text must not carry the field-name style of a
        # specific provider (the example path uses generic keys)
        for name in ("README.md", "README.ja.md", "docs/collecting.md",
                     "docs/collecting.ja.md"):
            text = (REPO / name).read_text(encoding="utf-8")
            # the wrapped example must use generic keys, not the
            # response/choices/message/content shape of a provider
            self.assertNotIn('"choices"', text, name)
            self.assertNotIn('"message"', text, name)
            self.assertNotIn('"content"', text, name)


if __name__ == "__main__":
    unittest.main()
