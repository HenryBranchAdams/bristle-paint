"""Check a delivered PNG against the default native view of its standalone journal."""
import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from paint import Session


def matches(journal, png):
    with TemporaryDirectory() as directory:
        cold = Path(directory) / "painting.sqlite"
        shutil.copyfile(journal, cold)
        with closing(Session(cold, read_only=True)) as session:
            session.sync()
            width, height, expected = session.engine.pixels()
    with Image.open(png) as image:
        if image.format != "PNG" or image.size != (width, height) or image.n_frames != 1:
            return False
        rgba = image.convert("RGBA")
        return rgba.getchannel("A").getextrema() == (255, 255) and rgba.convert("RGB").tobytes() == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("png", type=Path)
    args = parser.parse_args()
    try:
        if matches(args.journal, args.png):
            return 0
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Could not verify painting: {error}\n")
    parser.exit(1, f"{args.png} differs from the default native view of {args.journal}\n")


if __name__ == "__main__":
    raise SystemExit(main())
