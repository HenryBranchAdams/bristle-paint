#!/usr/bin/env python3
"""Run from a checkout. The package is also available as python -m bristle_paint."""

from bristle_paint import BRUSH_HEADS, Panel, create, resume

__all__ = ["BRUSH_HEADS", "Panel", "create", "resume"]

if __name__ == "__main__":
    from bristle_paint.painting import main
    main()
