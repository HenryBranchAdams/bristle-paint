"""Coat eight cured ridges. Compare the white caught at their crests."""

import argparse
import json
from math import fsum
from pathlib import Path

from bristle_paint import Impasto
from ..easel import LIGHT, RAKE, BACK, archive


def trial(out, scale=3):
    out.mkdir(parents=True, exist_ok=True)
    tests = (
        ("flat", "blade", .22, False),
        ("spring", "spring", .22, False),
        ("return", "spring", .22, True),
        ("pressed", "spring", .92, False),
    )
    rows = {}
    with Impasto(
        140, 100, pitch_um=40, scale=scale, tooth=.54, lateral=0, steps=2,
        _format="bristle-impasto-v3", paper="#152a38", seed=629, brushes={"ridge": (6, "filbert")},
    ) as p:
        for i, x in enumerate((19, 33, 47, 57, 72, 89, 105, 121)):
            p.stroke(
                (x + 6, 8), (x - 3, 69), (x - 1, 94), brush="ridge",
                color=("#344355", "#694832", "#372d3c")[i % 3],
                pressure=(.52, .9, .67), body=218 + 16 * i, ms=124,
            )
        p.dry()
        # Rank the pre-existing relief in the entire nominal sweep rectangle.
        crop = tuple(n * scale for n in (29, 10, 82, 78))
        height = p.surface(crop=crop)
        threshold = sorted(height)[3 * len(height) // 4]
        for label, head, pressure, reverse in tests:
            with p.fork() as q:
                # Use the same tool name to keep seeded pocket geometry identical.
                q.brush("toe", 82, head)
                q.dip({"white": 1}, brush="toe", amount=.016, body=105)
                initial = q.stats()
                start, end = (70, 10), (70, 88)
                if reverse:
                    start, end = end, start
                laid = q.lay(start, end, brush="toe", pressure=pressure, ms=128)
                paint = q.surface("white", crop=crop)
                crest = fsum(v for v, h in zip(paint, height, strict=True) if h >= threshold)
                final = q.stats()
                rows[label] = dict(
                    head=head, pressure=pressure, reversed=reverse, pitch_um=q.pitch_um,
                    loaded_nl=1000 * initial["brushes"]["toe"], laid_nl=1000 * laid,
                    held_nl=1000 * final["brushes"]["toe"],
                    balance_change_nl=1000 * (final["balance_error"] - initial["balance_error"]),
                    crest_fraction=crest / fsum(paint),
                    coverage_over_0_2um=sum(v > .2 for v in paint) / len(paint),
                )
                print(label, rows[label], flush=True)
                archive(q, out / f"{label}.json.gz")
                with q.plate() as plate:
                    for suffix, light in (("", LIGHT), ("-west", RAKE), ("-east", BACK)):
                        plate.render(out / f"{label}{suffix}.png", size=(560, 400), **light)
    (out / "measures.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--scale", type=int, default=3)
    args = parser.parse_args()
    trial(args.out, args.scale)
