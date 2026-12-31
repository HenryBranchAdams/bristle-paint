"""Check the Scales simulation separately from the camera and lamp.

From the repository root run

    python -m experiments.impasto.paint scales
    python -m experiments.impasto.studies.hang scales
    python -m experiments.impasto.studies.check_scales

Reference build on x86-64 Linux with GCC 14.2, Python 3.12 and two render
threads. The complete Salt-and-Blood v1 journal uses a 1x pilot, 30x
detail and 1200 µm halo, as specified by paint.py. The plate fingerprint
excludes ZIP timestamps and compression. It is specific to the build.
For comparisons across builds, allow one 8-bit level of mean absolute RGB
error and at most 1% of pixels with any channel differing by more than 8.
"""

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageChops, ImageStat

from experiments.impasto.paint import ROOT

JOURNAL = "d26a0c871a2c94f778c234fada1386a2e3163d35c8a86968255b2b2ddaf91756"
PLATE = "295211351faa5c93d7d7431e6dad46cc085550042b5bf80d54061ac04cc9a9a4"


def fingerprint(path):
    digest = sha256()
    with ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            digest.update(archive.read(name))
    return digest.hexdigest()


def compare(actual, reference):
    if actual.size != reference.size:
        raise ValueError("Scales image dimensions differ")
    diff = ImageChops.difference(actual.convert("RGB"), reference.convert("RGB"))
    mean = sum(ImageStat.Stat(diff).mean) / 3
    r, g, b = diff.split()
    peak = ImageChops.lighter(r, ImageChops.lighter(g, b))
    fraction = sum(peak.histogram()[9:]) / (actual.width * actual.height)
    print(f"Mean absolute RGB error {mean:.4f}, pixels exceeding 8 levels {fraction:.3%}")
    return mean <= 1 and fraction <= 0.01


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--image-only", action="store_true", help="Allow plate drift across builds")
    args = cli.parse_args()
    work = Path("work/impasto")
    journal = ROOT / "journals" / "Salt-and-Blood.json.gz"
    if sha256(journal.read_bytes()).hexdigest() != JOURNAL:
        raise SystemExit("The journal differs from the reference")
    digest = fingerprint(work / "zm62.plate")
    print("Plate SHA-256", digest, "(match)" if digest == PLATE else "(different build or simulation)")
    with Image.open(work / "Scales-Gold.png") as actual, Image.open(ROOT / "gallery/Scales-Gold.png") as ref:
        if not compare(actual, ref):
            raise SystemExit("Scales-Gold exceeds the reference tolerance")
    if digest != PLATE and not args.image_only:
        raise SystemExit("Plate differs from the reference. Use --image-only for a cross-build comparison.")


if __name__ == "__main__":
    main()
