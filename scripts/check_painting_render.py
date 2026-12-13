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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bristle_paint.painting import Session


def matches_native_samples(stream, expected):
    width, height, rows, info = png.Reader(file=stream).read()
    maximum = (1 << info["bitdepth"]) - 1
    colors = 1 if info["greyscale"] else 3
    for y, row in zip(range(height), rows, strict=True):
        if len(row) != width * info["planes"]:
            return False
        for x in range(width):
            start = x * info["planes"]
            color = tuple(row[start:start + colors])
            if color == info.get("transparent") or (info["alpha"] and row[start + colors] != maximum):
                return False
            rgb = color * 3 if colors == 1 else color
            offset = 3 * (y * width + x)
            if any(value * 255 != expected[offset + i] * maximum for i, value in enumerate(rgb)):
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
        stream.seek(24)  # IHDR bit depth and color type follow the width and height.
        depth, color_type = stream.read(2)
        # Pillow reduces 16-bit channels and expands packed gray before applying its transparency key.
        if depth == 16 or (color_type == 0 and depth < 8):
            stream.seek(0)
            return matches_native_samples(stream, expected)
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
