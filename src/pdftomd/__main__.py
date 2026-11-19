"""Executable module entry point for python -m pdftomd."""

from __future__ import annotations

import sys

from pdftomd.cli import main

if __name__ == "__main__":
    sys.exit(main())
