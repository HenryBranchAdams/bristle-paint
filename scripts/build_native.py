"""Prebuild the same content-addressed kernel used by the painting CLI."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from engine import ROOT, compile_native, native_name


def main():
    destination = ROOT / "bin" / native_name()
    compile_native(destination)
    print(destination)


if __name__ == "__main__":
    main()
