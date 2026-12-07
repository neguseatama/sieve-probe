"""Structure pins: metadata, workflows, the release tools and the source.

What is fixed here:
  - pyproject.toml: no runtime dependencies, the SPDX license form, the
    author, the lowest Python (3.10) and the version agreement across the
    four sources (pyproject, the package, CHANGELOG.md, both READMEs).
  - release.yml: the wording of every check, the step order, one GitHub CLI
    call that attaches the three files, no publishing step, the staged-files
    check that fails when the wheel or the sdist is missing, and the pinned
    action versions.
  - test.yml: three operating systems plus the lowest Python, the public
    text check in every job and the pull request commit message check.
  - The package imports exactly the pinned standard-library modules and none
    of the network modules.
  - No test measures an absolute time; only the scaling test holds a
    monotonic counter, and only for a ratio.
"""

import ast
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

TOOLS = REPO / "tools"
WORKFLOWS = REPO / ".github" / "workflows"
NAME = "sieve_probe"
PROJECT = "sieve-probe"
VERSION = re.search(r'(?m)^version = "([^"]+)"',
                    (REPO / "pyproject.toml").read_text(
                        encoding="utf-8")).group(1)


def read(path):
    return Path(path).read_text(encoding="utf-8")


def run_tool(script, *args):
    return subprocess.run(
        [sys.executable, str(TOOLS / script), *[str(a) for a in args]],
        capture_output=True, text=True, encoding="utf-8")


def steps_of(workflow_text):
    """Split a workflow into {step name: step text} (in file order)."""
    parts = re.split(r"^      - ", workflow_text, flags=re.M)[1:]
    steps = []
    for part in parts:
        m = re.search(r"name: (.+)", part)
        steps.append((m.group(1).strip() if m else part.split("\n")[0], part))
    return steps


class Metadata(unittest.TestCase):
    def setUp(self):
        self.pyproject = read(REPO / "pyproject.toml")

    def _module_version(self):
        # read from the source file, so the test needs no import
        source = read(REPO / "sieve_probe" / "__init__.py")
        m = re.search(r'(?m)^__version__ = "([^"]+)"$', source)
        self.assertIsNotNone(m)
        return m.group(1)

    def test_no_runtime_dependencies(self):
        self.assertRegex(self.pyproject, r"(?m)^dependencies = \[\]$")

    def test_metadata_is_in_the_spdx_form(self):
        self.assertRegex(self.pyproject, r'(?m)^license = "MIT"$')
        self.assertIn('license-files = ["LICENSE"]', self.pyproject)
        self.assertIn("setuptools>=77.0", self.pyproject)

    def test_authors(self):
        self.assertIn('authors = [{ name = "Kai IWASAKI" }]', self.pyproject)

    def test_the_project_name(self):
        self.assertRegex(self.pyproject, r'(?m)^name = "%s"$' % PROJECT)
        self.assertIn('sieve-probe = "sieve_probe.cli:main"', self.pyproject)

    def test_lowest_python(self):
        self.assertIn('requires-python = ">=3.10"', self.pyproject)

    def test_version_sources_agree(self):
        m = re.search(r'(?m)^version = "([^"]+)"', self.pyproject)
        self.assertEqual(m.group(1), self._module_version())
        self.assertEqual(m.group(1), VERSION)
        changelog = read(REPO / "CHANGELOG.md")
        m = re.search(r"(?m)^## \[(\d+\.\d+\.\d+)\]", changelog)
        self.assertEqual(m.group(1), VERSION)
        for name in ("README.md", "README.ja.md"):
            title = "# Sieve Probe v%s" % VERSION
            text = read(REPO / name)
            self.assertIn(title, text, name)
            self.assertEqual(text.count(title), 1, name)

    def test_changelog_newest_section_has_three_to_five_items(self):
        changelog = read(REPO / "CHANGELOG.md")
        section = changelog.split("\n## [", 1)[0]
        items = re.findall(r"(?m)^- ", section)
        self.assertGreaterEqual(len(items), 3)
        self.assertLessEqual(len(items), 5)

    def test_manifest_includes_what_the_tests_read(self):
        manifest = read(REPO / "MANIFEST.in")
        for needle in ("include LICENSE", "include CHANGELOG.md",
                       "include conftest.py",
                       "recursive-include tests *.py *.json",
                       "recursive-include tools *.py",
                       "recursive-include docs *.md",
                       "recursive-include sieve_probe *.py *.json"):
            self.assertIn(needle, manifest)

    def test_version_output(self):
        proc = subprocess.run(
            [sys.executable, "-m", "sieve_probe", "--version"],
            capture_output=True, text=True, encoding="utf-8", cwd=str(REPO))
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "sieve-probe %s" % VERSION)
        proc = subprocess.run(
            [sys.executable, "-m", "sieve_probe", "--nonsense"],
            capture_output=True, text=True, encoding="utf-8", cwd=str(REPO))
        self.assertEqual(proc.returncode, 2)

    def test_no_test_measures_an_absolute_time(self):
        banned = ["time" + ".time", "date" + "time.now", "time" + ".sleep",
                  "time" + ".monotonic"]
        for path in (REPO / "tests").glob("*.py"):
            text = read(path)
            for token in banned:
                self.assertNotIn(token, text, "%s: %s" % (path.name, token))
            if path.name != "test_scaling.py":
                self.assertNotIn("perf" + "_counter", text, path.name)


NO_WORKFLOWS = "workflow files are not part of the sdist"


class WorkflowFilesArePresentInACheckout(unittest.TestCase):
    """The workflow tests below skip when the files are absent (an unpacked
    sdist has none). In a git checkout the files must exist, so that deleting
    them cannot silently switch the workflow tests off."""

    def test_workflows_exist_in_a_git_checkout(self):
        if not (REPO / ".git").exists():
            self.skipTest("not a git checkout")
        for name in ("test.yml", "release.yml"):
            self.assertTrue((WORKFLOWS / name).is_file(), name)


@unittest.skipUnless(WORKFLOWS.is_dir(), NO_WORKFLOWS)
class ReleaseWorkflow(unittest.TestCase):
    """The release workflow keeps the staged-files check in place: the folder
    that is about to be attached must hold the wheel, the sdist and
    SHA256SUMS.txt, and that check runs before anything is attached."""

    def setUp(self):
        self.text = read(WORKFLOWS / "release.yml")
        self.steps = steps_of(self.text)
        self.names = [n for n, _ in self.steps]

    def index(self, fragment):
        for i, name in enumerate(self.names):
            if fragment in name:
                return i
        self.fail("no step named like: %s" % fragment)

    def body(self, fragment):
        return self.steps[self.index(fragment)][1]

    def test_triggers(self):
        self.assertIn('tags: ["v*"]', self.text)
        self.assertIn("workflow_dispatch:", self.text)

    def test_checks_have_fixed_wording(self):
        for needle in (
            "python tools/check_public_text.py\n",
            "python tools/check_public_text.py --text release_body.md",
            "python tools/check_release_version.py",
            "python tools/extract_changelog.py",
            "sha256sum *.whl *.tar.gz > SHA256SUMS.txt",
            "sha256sum -c SHA256SUMS.txt",
            "python tools/check_release_assets.py --assets-dir release-assets",
            "python tools/check_release_assets.py --release-json "
            "releases.json --tag \"$GITHUB_REF_NAME\"; then exit 0; fi",
            "actions/attest-build-provenance",
            "gh release create \"$GITHUB_REF_NAME\"",
            "--draft --verify-tag",
            "--title \"$GITHUB_REF_NAME\"",
            "--notes-file release_body.md",
            "release-assets/*.whl release-assets/*.tar.gz "
            "release-assets/SHA256SUMS.txt",
        ):
            self.assertIn(needle, self.text, needle)

    def test_steps_run_in_the_required_order(self):
        order = [
            "public text check",
            "build sdist and wheel",
            "verify version matches",
            "extract changelog body",
            "public text check of the release body",
            "stage release assets",
            "verify the staged files against SHA256SUMS.txt",
            "verify release assets",
            "generate provenance attestation",
            "create DRAFT GitHub Release",
            "verify the draft Release has the wheel and sdist",
        ]
        positions = [self.index(fragment) for fragment in order]
        self.assertEqual(positions, sorted(positions), order)

    def test_release_and_attestation_run_on_tag_pushes_only(self):
        tag_only = ("github.event_name == 'push' && "
                    "startsWith(github.ref, 'refs/tags/v')")
        for fragment in ("generate provenance attestation",
                         "create DRAFT GitHub Release",
                         "verify the draft Release has the wheel and sdist"):
            self.assertIn(tag_only, self.body(fragment), fragment)

    def test_the_release_is_always_a_draft(self):
        body = self.body("create DRAFT GitHub Release")
        self.assertIn("--draft --verify-tag", body)
        self.assertNotIn("--draft=false", body)
        self.assertNotIn("publish", body.lower().replace("published", ""))

    def test_the_draft_is_created_in_one_call_with_all_three_files(self):
        body = self.body("create DRAFT GitHub Release")
        self.assertIn('gh release create "$GITHUB_REF_NAME"', body)
        self.assertIn("release-assets/*.whl release-assets/*.tar.gz "
                      "release-assets/SHA256SUMS.txt", body)

    def test_no_step_publishes_or_edits_the_release(self):
        self.assertNotIn("softprops", self.text)
        lowered = self.text.lower()
        for token in ("gh release edit", "gh release upload",
                      "--draft=false"):
            self.assertNotIn(token, lowered)

    def test_workflows_use_the_pinned_action_versions(self):
        for needle in ("uses: actions/checkout@v7",
                       "uses: actions/setup-python@v7",
                       "uses: actions/upload-artifact@v7",
                       "uses: actions/attest-build-provenance@v4"):
            self.assertIn(needle, self.text, needle)
        for old in ("actions/checkout@v4", "actions/setup-python@v5",
                    "actions/upload-artifact@v4",
                    "actions/attest-build-provenance@v1"):
            self.assertNotIn(old, self.text, old)

    def test_no_step_uploads_to_pypi(self):
        lowered = self.text.lower()
        for token in ("twine", "pypi-publish", "pypi.org/legacy"):
            self.assertNotIn(token, lowered)

    def test_attestation_and_assets_use_the_same_build_outputs(self):
        attest = self.body("generate provenance attestation")
        self.assertIn("dist/*.whl", attest)
        self.assertIn("dist/*.tar.gz", attest)
        stage = self.body("stage release assets")
        self.assertIn("cp dist/*.whl dist/*.tar.gz release-assets/", stage)

    def test_permissions_cover_release_and_attestation(self):
        for needle in ("contents: write", "id-token: write",
                       "attestations: write"):
            self.assertIn(needle, self.text)

    def test_extra_patterns_step_precedes_the_first_check(self):
        self.assertLess(self.index("extra public text patterns"),
                        self.index("public text check"))
        self.assertIn("PUBLIC_TEXT_EXTRA_PATTERNS", self.text)


@unittest.skipUnless(WORKFLOWS.is_dir(), NO_WORKFLOWS)
class TestWorkflow(unittest.TestCase):
    def setUp(self):
        self.text = read(WORKFLOWS / "test.yml")

    def test_matrix(self):
        for needle in ("ubuntu-latest", "windows-latest", "macos-latest",
                       'python-version: "3.10"', 'python-version: "3.12"'):
            self.assertIn(needle, self.text)
        self.assertNotIn('python-version: "3.9"', self.text)

    def test_public_text_check_runs_in_every_job(self):
        jobs = re.split(r"(?m)^  (?=test:|packaging:)", self.text)[1:]
        self.assertEqual(len(jobs), 2)
        for job in jobs:
            self.assertIn("python tools/check_public_text.py\n", job)
            self.assertIn("PUBLIC_TEXT_EXTRA_PATTERNS", job)

    def test_pull_request_commit_messages_are_checked(self):
        self.assertIn("pull_request", self.text)
        self.assertIn("git log --format=%B", self.text)
        self.assertIn("python tools/check_public_text.py --text "
                      "commit_messages.txt", self.text)
        self.assertIn("fetch-depth: 0", self.text)

    def test_workflows_use_the_pinned_action_versions(self):
        for needle in ("uses: actions/checkout@v7",
                       "uses: actions/setup-python@v7"):
            self.assertIn(needle, self.text, needle)
        for old in ("actions/checkout@v4", "actions/setup-python@v5"):
            self.assertNotIn(old, self.text, old)


class SourceTree(unittest.TestCase):
    """The package imports exactly the pinned standard-library modules and
    none of the network modules."""

    ALLOWED = {"argparse", "fractions", "hashlib", "importlib", "json",
               "pathlib", "re", "sys", "unicodedata"}
    NETWORK = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib",
               "telnetlib", "xmlrpc", "asyncio"}

    def _package_files(self):
        root = REPO / "sieve_probe"
        return sorted(root.glob("*.py")) + sorted(root.glob("data/*"))

    def test_the_package_exists_with_the_expected_files(self):
        names = {path.name for path in self._package_files()}
        for expected in ("__init__.py", "__main__.py", "cli.py", "collect.py",
                         "engine.py", "fixedmath.py", "inputs.py",
                         "normalize.py", "publicdata.py", "public-1.json"):
            self.assertIn(expected, names)

    def test_imports_are_the_pinned_standard_library_modules(self):
        imported = set()
        for path in self._package_files():
            if path.suffix != ".py":
                continue
            tree = ast.parse(read(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom):
                    if node.module and node.level == 0:
                        imported.add(node.module.split(".")[0])
        self.assertEqual(imported, self.ALLOWED,
                         "the import set moved: %s" % sorted(imported))
        self.assertEqual(imported & self.NETWORK, set())

    def test_the_data_file_is_the_bundled_battery(self):
        data = json.loads(read(REPO / "sieve_probe" / "data" /
                               "public-1.json"))
        self.assertEqual(data["probe_battery_version"], 1)
        self.assertEqual([cell["id"] for cell in data["cells"]],
                         ["p%02d" % n for n in range(1, 13)])
        for cell in data["cells"]:
            self.assertTrue(cell["prompt"].endswith("Answer with one word "
                                                    "only."), cell["id"])


class ReleaseTools(unittest.TestCase):
    def _assets(self, td, wheel=True, sdist=True, sums=True, extra=()):
        root = Path(td)
        if wheel:
            (root / ("%s-1.2.3-py3-none-any.whl" % NAME)).write_bytes(b"w")
        if sdist:
            (root / ("%s-1.2.3.tar.gz" % NAME)).write_bytes(b"s")
        if sums:
            (root / "SHA256SUMS.txt").write_text("x\n", encoding="utf-8")
        for name in extra:
            (root / name).write_bytes(b"x")
        return root

    def test_assets_complete_is_green(self):
        with tempfile.TemporaryDirectory() as td:
            self._assets(td)
            proc = run_tool("check_release_assets.py", "--assets-dir", td,
                            "--name", NAME)
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_assets_without_wheel_is_red(self):
        with tempfile.TemporaryDirectory() as td:
            self._assets(td, wheel=False)
            proc = run_tool("check_release_assets.py", "--assets-dir", td,
                            "--name", NAME)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("wheel", proc.stderr)

    def test_assets_without_sdist_is_red(self):
        with tempfile.TemporaryDirectory() as td:
            self._assets(td, sdist=False)
            proc = run_tool("check_release_assets.py", "--assets-dir", td,
                            "--name", NAME)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("sdist", proc.stderr)

    def test_assets_without_sums_or_with_extra_artifact_is_red(self):
        with tempfile.TemporaryDirectory() as td:
            self._assets(td, sums=False)
            self.assertEqual(run_tool("check_release_assets.py",
                                      "--assets-dir", td,
                                      "--name", NAME).returncode, 1)
        with tempfile.TemporaryDirectory() as td:
            self._assets(td, extra=["%s-1.2.3.zip" % NAME])
            self.assertEqual(run_tool("check_release_assets.py",
                                      "--assets-dir", td,
                                      "--name", NAME).returncode, 1)

    def _listing(self, td, *, draft=True, assets=None, tag="v1.2.3"):
        if assets is None:
            assets = ["%s-1.2.3-py3-none-any.whl" % NAME,
                      "%s-1.2.3.tar.gz" % NAME, "SHA256SUMS.txt"]
        path = Path(td) / "releases.json"
        path.write_text(json.dumps([
            {"tag_name": "v0.0.0", "draft": False, "assets": []},
            {"tag_name": tag, "draft": draft,
             "assets": [{"name": n} for n in assets]}]), encoding="utf-8")
        return path

    def _run_listing(self, path):
        return run_tool("check_release_assets.py", "--release-json", path,
                        "--tag", "v1.2.3", "--name", NAME)

    def test_draft_release_with_all_assets_is_green(self):
        with tempfile.TemporaryDirectory() as td:
            proc = self._run_listing(self._listing(td))
            self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_draft_release_missing_an_asset_is_red(self):
        for missing in ("%s-1.2.3-py3-none-any.whl" % NAME,
                        "%s-1.2.3.tar.gz" % NAME, "SHA256SUMS.txt"):
            with tempfile.TemporaryDirectory() as td:
                assets = [a for a in ("%s-1.2.3-py3-none-any.whl" % NAME,
                                      "%s-1.2.3.tar.gz" % NAME,
                                      "SHA256SUMS.txt") if a != missing]
                proc = self._run_listing(self._listing(td, assets=assets))
                self.assertEqual(proc.returncode, 1, missing)

    def test_a_release_that_is_not_a_draft_is_red(self):
        with tempfile.TemporaryDirectory() as td:
            proc = self._run_listing(self._listing(td, draft=False))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("not a draft", proc.stderr)

    def test_no_release_for_the_tag_is_red(self):
        with tempfile.TemporaryDirectory() as td:
            proc = self._run_listing(self._listing(td, tag="v9.9.9"))
            self.assertEqual(proc.returncode, 1)

    def test_usage_errors_exit_two(self):
        self.assertEqual(run_tool("check_release_assets.py").returncode, 2)
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(run_tool("check_release_assets.py",
                                      "--release-json",
                                      Path(td) / "none.json",
                                      "--tag", "v1.2.3").returncode, 2)

    def test_version_match_and_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            self._assets(td, sums=False)
            ok = run_tool("check_release_version.py", "--tag", "v1.2.3",
                          "--dist", td, "--name", NAME)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            bad = run_tool("check_release_version.py", "--tag", "v1.2.4",
                           "--dist", td, "--name", NAME)
            self.assertEqual(bad.returncode, 1)
            (Path(td) / ("%s-0.9.0.tar.gz" % NAME)).write_bytes(b"x")
            mixed = run_tool("check_release_version.py", "--tag", "v1.2.3",
                             "--dist", td, "--name", NAME)
            self.assertEqual(mixed.returncode, 1)
            form = run_tool("check_release_version.py", "--tag", "1.2.3",
                            "--dist", td, "--name", NAME)
            self.assertEqual(form.returncode, 2)

    def test_the_project_name_is_read_from_pyproject(self):
        sys.path.insert(0, str(TOOLS))
        try:
            import check_release_version as crv
        finally:
            sys.path.pop(0)
        self.assertEqual(crv.project_prefix(), NAME)
        self.assertEqual(crv.project_prefix("Some-Name.x"), "some_name_x")

    def test_changelog_extraction(self):
        proc = run_tool("extract_changelog.py", VERSION)
        self.assertEqual(proc.returncode, 0)
        self.assertRegex(proc.stdout, r"(?m)^### ")
        self.assertEqual(run_tool("extract_changelog.py",
                                  "9.9.9").returncode, 1)


if __name__ == "__main__":
    unittest.main()
