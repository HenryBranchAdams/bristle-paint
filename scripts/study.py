"""The shared panel, tools and image measurements for the numbered studies."""
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from engine import Engine
from planner import PlannerResolution
from studio_setup import apply_setup


def panel(res: PlannerResolution, paper: str = "#080d17", *, wash: int = 48,
          chisels: tuple[int, int] = (8, 5)) -> Engine:
    doc = json.loads((ROOT / "engine/materials/studio-oil.json").read_text())
    widths: dict[str, float] = {"wash_flat": wash, "chisel_16": 16, **{f"chisel_{n}": n for n in chisels}, "rigger_2": 2}
    blade = chisels[0]
    apply_setup(doc, {
        "canvas": {"width": res.width, "height": res.height, "paper": paper, "smooth_ground": True},
        "brushes": res.brushes(widths),
        "brush_heads": {name: "liner-v1" if name == "rigger_2" else "oil-flat-v3" for name in widths},
        "brush_profiles": {name: "compliant-dense-v1" for name in widths},
        "tools": {"knife_detail": {
            "kind": "knife", "width": res.px(blade), "depth": res.px(blade + 8), "capacity": 450.0,
        }},
    })
    return Engine(doc)


def albedo_rgb(eng: Engine) -> np.ndarray:
    width, height, raw = eng.pixels(albedo=True)
    return np.frombuffer(raw, dtype=np.uint8).reshape(height, width, 3)


def crop_box(box: tuple[int, int, int, int], scale: float) -> tuple[int, int, int, int]:
    left, top, right, bottom = box
    return round(left * scale), round(top * scale), round(right * scale), round(bottom * scale)


def save_crop(image, path, box):
    h, w = image.shape[:2]
    x0, y0, x1, y1 = box
    Image.fromarray(image[int(y0*h):int(y1*h), int(x0*w):int(x1*w)]).save(path)


def segment_distance(x, y, x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    t = np.clip(((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy), 0.0, 1.0)
    return np.hypot(x - (x0 + t * dx), y - (y0 + t * dy))
