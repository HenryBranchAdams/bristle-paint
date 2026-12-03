"""Check deposited paint from a turning flat and a moving lift."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from engine import Engine
from fixtures.oil import studio_study
from studio_setup import apply_setup


def studio_panel():
    document = studio_study()
    document["actions"] = []
    apply_setup(document, {
        "canvas": {"width": 500, "height": 250, "paper": "#eee4d3", "origin": [30, 20]},
        "brushes": {"flat": 36},
    })
    return document


def lay_pull(model, charge, poses):
    model.apply({"op": "load", "brush": "flat", "color": "#294d86",
                 "amount": charge, "tip_fraction": 1, "coat_fraction": .15})
    model.apply({"op": "stroke", "brush": "flat", "points": poses})


def average_band_width(model, crop, thickness_um):
    paint_unit_um = model.config["canvas"]["ground_map"]["paint_unit_um"]
    return sum(depth * paint_unit_um >= thickness_um for depth in model.surface("amount", crop)) / crop[2]


def deposited_center_y(model, crop):
    _, top, width, _ = crop
    amount = model.surface("amount", crop)
    return sum((top + index // width) * depth for index, depth in enumerate(amount)) / sum(amount)


class OilFlatGestures(unittest.TestCase):
    def test_loaded_flat_leaves_a_broad_band_through_a_curve(self):
        poses = [
            [0, 41, 137, 0, 58], [75, 69, 125, .62, 72],
            [180, 101, 115, .64, 75], [295, 141, 109, .64, 86],
            [410, 181, 110, .64, 95], [525, 222, 115, .64, 101],
            [640, 261, 125, .65, 103], [755, 302, 134, .62, 98],
            [870, 338, 137, .55, 83], [1005, 383, 132, 0, 76],
        ]
        regions = [(83, 96, 39, 58), (156, 96, 39, 58), (236, 96, 39, 58)]
        with Engine(studio_panel()) as model:
            lay_pull(model, .81, poses)
            for region in regions:
                self.assertGreater(average_band_width(model, region, 10), 12)
            entry, crest, exit = (deposited_center_y(model, region) for region in regions)
        self.assertLess(crest, entry - 3)
        self.assertGreater(exit, crest + 8)

    def test_moving_lift_leaves_a_thin_deposited_ending(self):
        poses = [
            [0, 39, 221, 0, 90], [70, 58, 221, .66, 90],
            [600, 227, 221, .66, 90], [750, 275, 221, .53, 86],
            [900, 323, 220, .32, 72], [1040, 369, 218, .14, 56],
            [1180, 414, 215, 0, 42],
        ]
        body = (133, 199, 48, 47)
        ending = (370, 199, 13, 47)
        with Engine(studio_panel()) as model:
            lay_pull(model, .75, poses)
            body_width = average_band_width(model, body, 2)
            ending_width = average_band_width(model, ending, 2)
        self.assertGreater(body_width, 25)
        self.assertGreater(ending_width, 1)
        self.assertLess(ending_width, body_width / 5)


if __name__ == "__main__":
    unittest.main()
