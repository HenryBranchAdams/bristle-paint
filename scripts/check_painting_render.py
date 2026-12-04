"""Check a delivered PNG by replaying its standalone journal on the same platform and renderer build."""
import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory

from PIL import Image
import png

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from paint import Session


def matches_16bit(stream, expected):
    # Pillow reduces multichannel 16-bit PNGs to eight bits. Read the stored samples directly.
    width, height, rows, info = png.Reader(file=stream).read()
    colors = 1 if info["greyscale"] else 3
    for y, row in zip(range(height), rows, strict=True):
        if len(row) != width * info["planes"]:
            return False
        for x in range(width):
            start = x * info["planes"]
            color = tuple(row[start:start + colors])
            if color == info.get("transparent") or (info["alpha"] and row[start + colors] != 65535):
                return False
            rgb = color * 3 if colors == 1 else color
            offset = 3 * (y * width + x)
            if any(value != 257 * expected[offset + i] for i, value in enumerate(rgb)):
                return False
    return True


def matches(journal, png_path):
    with TemporaryDirectory() as directory:
        cold = Path(directory) / "painting.sqlite"
        shutil.copyfile(journal, cold)
        with closing(Session(cold, read_only=True)) as session:
            session.sync()
            width, height, expected = session.engine.pixels()
    with png_path.open("rb") as stream, Image.open(stream) as image:
        if image.format != "PNG" or image.size != (width, height) or image.n_frames != 1:
            return False
        stream.seek(24)  # PNG IHDR bit depth, after the width and height.
        if stream.read(1) == b"\x10":
            stream.seek(0)
            return matches_16bit(stream, expected)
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
    except (OSError, ValueError, png.Error, sqlite3.Error) as error:
        parser.exit(1, f"Could not verify painting: {error}\n")
    parser.exit(1, f"{args.png} differs from the default native view of {args.journal}\n")


if __name__ == "__main__":
    raise SystemExit(main())
