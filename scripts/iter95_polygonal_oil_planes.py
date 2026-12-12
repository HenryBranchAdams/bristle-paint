#!/usr/bin/env python3
"""Iteration 95 matched polygon-facet study: The Stone Light Against the Surge."""
from __future__ import annotations

import argparse

from study import ROOT
from seascape import paint_storm


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--mode", choices=("control", "polygonal", "both"), default="both")
    args = parser.parse_args()
    modes = ("control", "polygonal") if args.mode == "both" else (args.mode,)
    for selected in modes:
        paint_storm(
            args.width, "architectural",
            ROOT / "work" / "iter95-polygonal" / str(args.width) / selected,
            crisp_masonry=selected == "control",
            polygonal_facets=selected == "polygonal",
            iteration=95,
            title="The Stone Light Against the Surge",
        )
