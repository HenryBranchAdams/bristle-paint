#!/usr/bin/env python3
"""Stable command for the active headless Bristle Paint engine."""
from pathlib import Path
import runpy
import sys

def main():
    active = Path(__file__).resolve().parent / "engine"
    sys.path.insert(0, str(active))
    runpy.run_path(str(active / "paint.py"), run_name="__main__")


if __name__ == "__main__":
    main()
