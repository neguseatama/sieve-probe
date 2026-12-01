"""pytest configuration: make the module at the repository root importable.

The repository root is put first on sys.path so that an installed copy and a
bare pytest run use the same import path (the package is a single module
that depends only on the standard library).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
