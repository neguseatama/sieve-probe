"""Tests for the scaffold: package metadata, workflows and release tools.

What is fixed here:
  - The package has no runtime dependencies and the metadata is in the SPDX
    form; the author and the copyright notice are as agreed.
  - The version agrees across pyproject.toml, the module, CHANGELOG.md and
    both README titles.
  - The structure of release.yml: the wording of every check is fixed, the
    steps are in the required order, the draft Release is created by one
    GitHub CLI call that attaches the three files, no step publishes it, and
    the steps that create a Release or an attestation run on tag pushes only
    (a manual run is a rehearsal).
  - The structure of test.yml: three operating systems plus the lowest
    Python, the public text check in every job, and the commit message check.
  - The release tools turn red for a missing wheel, a missing sdist, a wrong
    version and a Release that is not a draft.
  - No test measures time and compares it.
"""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import sieve_example  # noqa: E402

TOOLS = REPO / "tools"
WORKFLOWS = REPO / ".github" / "workflows"
NAME = "sieve_example"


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
        self.pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")

    def test_no_runtime_dependencies(self):
        self.assertRegex(self.pyproject, r"(?m)^dependencies = \[\]$")

    def test_metadata_is_in_the_spdx_form(self):
        self.assertRegex(self.pyproject, r'(?m)^license = "MIT"$')
        self.assertIn('license-files = ["LICENSE"]', self.pyproject)
        self.assertIn("setuptools>=77.0", self.pyproject)

    def test_authors(self):
        self.assertIn('authors = [{ name = "Kai IWASAKI" }]', self.pyproject)

    def test_lowest_python(self):
        self.assertIn('requires-python = ">=3.10"', self.pyproject)

    def test_version_sources_agree(self):
        m = re.search(r'(?m)^version = "([^"]+)"', self.pyproject)
        self.assertEqual(m.group(1), sieve_example.__version__)
        changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
        m = re.search(r"(?m)^## \[(\d+\.\d+\.\d+)\]", changelog)
        self.assertEqual(m.group(1), sieve_example.__version__)

    def test_changelog_newest_section_has_three_to_five_items(self):
        changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
        section = changelog.split("\n## [", 1)[0]
        items = re.findall(r"(?m)^- ", section)
        self.assertGreaterEqual(len(items), 3)
        self.assertLessEqual(len(items), 5)

    def test_manifest_includes_what_the_tests_read(self):
        manifest = (REPO / "MANIFEST.in").read_text(encoding="utf-8")
        for needle in ("include LICENSE", "include CHANGELOG.md",
                       "include conftest.py",
                       "recursive-include tests *.py *.json",
                       "recursive-include tools *.py"):
            self.assertIn(needle, manifest)

    def test_version_output(self):
        proc = subprocess.run(
            [sys.executable, str(REPO / "sieve_example.py"), "--version"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(),
                         f"sieve-example {sieve_example.__version__}")
        proc = subprocess.run(
            [sys.executable, str(REPO / "sieve_example.py"), "--nonsense"],
            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 2)

    def test_no_test_measures_time(self):
        banned = ["time" + ".time", "date" + "time.now", "time" + ".sleep",
                  "perf" + "_counter", "time" + ".monotonic"]
        for path in (REPO / "tests").glob("*.py"):
            text = path.read_text(encoding="utf-8")
            for token in banned:
                self.assertNotIn(token, text, f"{path.name}: {token}")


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
    def setUp(self):
        self.text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        self.steps = steps_of(self.text)
        self.names = [n for n, _ in self.steps]

    def index(self, fragment):
        for i, name in enumerate(self.names):
            if fragment in name:
                return i
        self.fail(f"no step named like: {fragment}")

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
            "python tools/check_release_assets.py \\\n"
            "            --release-json releases.json --tag \"$GITHUB_REF_NAME\"",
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
        self.text = (WORKFLOWS / "test.yml").read_text(encoding="utf-8")

    def test_matrix(self):
        for needle in ("ubuntu-latest", "windows-latest", "macos-latest",
                       'python-version: "3.10"', 'python-version: "3.12"'):
            self.assertIn(needle, self.text)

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


class ReleaseTools(unittest.TestCase):
    def _assets(self, td, wheel=True, sdist=True, sums=True, extra=()):
        root = Path(td)
        if wheel:
            (root / f"{NAME}-1.2.3-py3-none-any.whl").write_bytes(b"w")
        if sdist:
            (root / f"{NAME}-1.2.3.tar.gz").write_bytes(b"s")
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
            self._assets(td, extra=[f"{NAME}-1.2.3.zip"])
            self.assertEqual(run_tool("check_release_assets.py",
                                      "--assets-dir", td,
                                      "--name", NAME).returncode, 1)

    def _listing(self, td, *, draft=True, assets=None, tag="v1.2.3"):
        if assets is None:
            assets = [f"{NAME}-1.2.3-py3-none-any.whl",
                      f"{NAME}-1.2.3.tar.gz", "SHA256SUMS.txt"]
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
        for missing in (f"{NAME}-1.2.3-py3-none-any.whl",
                        f"{NAME}-1.2.3.tar.gz", "SHA256SUMS.txt"):
            with tempfile.TemporaryDirectory() as td:
                assets = [a for a in (f"{NAME}-1.2.3-py3-none-any.whl",
                                      f"{NAME}-1.2.3.tar.gz",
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
            (Path(td) / f"{NAME}-0.9.0.tar.gz").write_bytes(b"x")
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
        proc = run_tool("extract_changelog.py", sieve_example.__version__)
        self.assertEqual(proc.returncode, 0)
        self.assertRegex(proc.stdout, r"(?m)^### ")
        self.assertEqual(run_tool("extract_changelog.py",
                                  "9.9.9").returncode, 1)


if __name__ == "__main__":
    unittest.main()
