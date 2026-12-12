#!/usr/bin/env python3
"""Iteration 93 matched beacon study: The Watchtower in the Undertow."""
from __future__ import annotations

import argparse


from study import ROOT
from seascape import paint_storm


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--mode", choices=("soft", "architectural", "both"), default="both")
    args = parser.parse_args()
    modes = ("soft", "architectural") if args.mode == "both" else (args.mode,)
    for selected in modes:
        paint_storm(args.width, selected, ROOT / "work" / "iter93-beacon" / str(args.width) / selected)
