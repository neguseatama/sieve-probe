# Sieve Example v0.0.2

A scaffold for new Sieve packages. Tests, CI and a release workflow are in
place before the first line of engine code is written.

This repository is a GitHub template repository. Use "Use this template" to
start a package from it. The module `sieve_example.py` only keeps the tests
and the build running; a new package replaces it with its own.

## What is included

- `.github/workflows/test.yml` — tests on Ubuntu, Windows and macOS (Python
  3.12) and on Ubuntu with Python 3.10; a check of the public text; a check
  of the commit messages in pull requests.
- `.github/workflows/release.yml` — build, version check, release body from
  `CHANGELOG.md`, `SHA256SUMS.txt`, build provenance, a draft GitHub Release,
  and a check that the Release carries the wheel and the sdist. A manual run
  of the workflow is a rehearsal that creates no Release and no attestation.
- `tools/check_public_text.py`, `tools/check_release_assets.py`,
  `tools/check_release_version.py`, `tools/extract_changelog.py`.
- Tests for all of the above, and `pyproject.toml` with no runtime
  dependencies.

## Start a package

1. Create the repository from this template.
2. Rename `sieve_example.py` and the names in `pyproject.toml`
   (`name`, `py-modules`, `[project.scripts]`, `[project.urls]`).
3. Update the module name in `tests/` (`import sieve_example`) and the title
   of both README files.
4. Replace the sections of `CHANGELOG.md` with the first version's section.
5. Run `python3 -m unittest discover -s tests`.

## Release

Cut a tag `v<version>` after the version is the same in `pyproject.toml`, the
module, `CHANGELOG.md` and the README titles. The workflow prepares a draft
Release with the wheel, the sdist and `SHA256SUMS.txt`. Check the files
against `SHA256SUMS.txt`, upload the same two files to PyPI, then publish the
draft.

## License

MIT License. See [LICENSE](https://github.com/neguseatama/sieve-template/blob/main/LICENSE).

Copyright (c) 2026 Kai IWASAKI
