"""Compatibility import for the original authoring studies."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "engine"))
from brush_path import cubic_centerline, timed_path
