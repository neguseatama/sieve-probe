"""sieve_example.py — a minimal module that keeps the scaffold's tests running.

The scaffold contains no engine code. This module exists so that the tests,
the build and the release workflow have something to run against. A new
package replaces it with its own module (see README.md).
"""

import sys

__version__ = "0.0.2"


def main(argv=None):
    """Print the version for `--version`; otherwise print usage and exit 2."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--version"]:
        print(f"sieve-example {__version__}")
        return 0
    sys.stderr.write("usage: sieve-example --version\n")
    return 2


if __name__ == "__main__":
    sys.exit(main())
