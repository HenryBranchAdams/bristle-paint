"""Register the measured cotton relief to the physical size of a gesture document."""
import base64
from pathlib import Path

import numpy as np

GROUND=Path(__file__).resolve().parents[1]/"outputs/flat-oil-ground/evidence/cotton-grounds.npz"


def on_ground(doc, relief, mode):
    if mode == "procedural":
        return doc
    # Four 50 µm source samples per material unit. Reflect the measured
    # patch at its boundaries to extend it across the whole simulated pull.
    canvas = doc["canvas"]
    scale = canvas.get("pixels_per_unit", 1)
    rows, cols = (4 * canvas[key] // scale for key in ("height", "width"))
    source = np.rot90(relief) if mode == "turned" else relief
    raster = np.pad(source, ((0, max(0, rows-source.shape[0])), (0, max(0, cols-source.shape[1]))),
                    mode="symmetric")[:rows,:cols]
    if mode == "level":
        raster = np.zeros_like(raster)
    ground = dict(sample_id="plain cotton relief / "+mode, height=rows, width=cols,
                  pitch_mm=[.05,.05], mm_per_unit=.2, datum_um=0, full_indent_um=500,
                  paint_unit_um=40, contact_sampling="source_area",
                  height_um_f32le=base64.b64encode(raster.astype("<f4").tobytes()).decode())
    return dict(doc, canvas=dict(canvas, ground_map=ground))
