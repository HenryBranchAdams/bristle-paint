#!/usr/bin/env python3
"""Iteration 94 matched masonry-facet study: The Black Lantern Holds."""
from __future__ import annotations

import argparse
from pathlib import Path

from iter93_architectural_beacon import ROOT, paint


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--mode", choices=("rounded", "faceted", "both"), default="both")
    args = parser.parse_args()
    modes = ("rounded", "faceted") if args.mode == "both" else (args.mode,)
    for selected in modes:
        paint(
            args.width, "architectural",
            ROOT / "work" / "iter94-masonry" / str(args.width) / selected,
            crisp_masonry=selected == "faceted", iteration=94,
            title="The Black Lantern Holds",
        )
