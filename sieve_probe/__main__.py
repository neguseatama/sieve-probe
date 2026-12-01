"""python -m sieve_probe — the same commands as the sieve-probe script."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
