"""Embed a physically sized bare height raster in a portable headless painting study."""
import argparse
import base64
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("heights", type=Path, help="bare ground .npy file, heights in micrometres")
    parser.add_argument("output", type=Path)
    parser.add_argument("--current", action="store_true", help="use the current engine and preserve the study's ground-contact settings")
    parser.add_argument("--sample-id", required=True)
    parser.add_argument("--pitch-mm", type=float, nargs=2, required=True)
    for key in ("mm-per-unit", "datum-um", "full-indent-um", "paint-unit-um"):
        parser.add_argument("--" + key, type=float, required=True)
    a = parser.parse_args()
    if a.current:
        sys.path.insert(0, str(ROOT.parent.parent / "engine"))

from engine import atomic_write, config_of, encode


def attach(study, heights, sample_id, pitch_mm, mm_per_unit, datum_um, full_indent_um, paint_unit_um,
           *, keep_contact=False):
    z = np.asarray(heights)
    if z.ndim != 2 or not np.issubdtype(z.dtype, np.number) or np.iscomplexobj(z):
        raise ValueError("the input must be a real two-dimensional height raster in micrometres")
    height, width = z.shape
    if not (0 < height <= 8192 and 0 < width <= 8192 and height * width <= 8388608):
        raise ValueError("ground raster exceeds supported dimensions")
    ground = dict(sample_id=sample_id, width=width, height=height, pitch_mm=list(pitch_mm),
                  mm_per_unit=mm_per_unit, datum_um=datum_um, full_indent_um=full_indent_um,
                  paint_unit_um=paint_unit_um,
                  height_um_f32le=base64.b64encode(z.astype("<f4").tobytes(order="C")).decode("ascii"))
    if keep_contact:
        prior=study["canvas"].get("ground_map",{})
        for key in ("contact_sampling","tuft_surface","tip_transfer","surface_response"):
            if key in prior:
                ground[key]=prior[key]
    study = dict(study, canvas=dict(study["canvas"], ground_map=ground))
    config_of(study)
    return study


if __name__ == "__main__":
    if a.output.resolve() in (a.study.resolve(), a.heights.resolve()):
        parser.error("use a separate output for the packed study")
    result = attach(json.loads(a.study.read_text()), np.load(a.heights, allow_pickle=False), a.sample_id,
                    a.pitch_mm, a.mm_per_unit, a.datum_um, a.full_indent_um, a.paint_unit_um, keep_contact=a.current)
    atomic_write(a.output, (encode(result)+"\n").encode())
