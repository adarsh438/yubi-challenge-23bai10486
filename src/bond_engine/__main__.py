"""Module entrypoint for `python -m bond_engine`."""

from __future__ import annotations

import sys

from bond_engine.cli import main

if __name__ == "__main__":
    sys.exit(main())

