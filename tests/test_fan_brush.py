"""Check a fan's commanded orientation and finite continuing paint delivery."""
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine, config_of
from painting import oil_starter
from studio_setup import apply_setup


PANEL_WIDTH = 170
PANEL_HEIGHT = 184


def fan_study(width):
    return {
        "format": "bristle-paint/2",
        "seed": 39,
        "canvas": {"width": PANEL_WIDTH, "height": PANEL_HEIGHT, "paper": "#ffffff"},
        "brushes": {"feather": width},
        "brush_heads": {"feather": "fan-v1"},
        "footprint": "cell_integral",
        "pose_sampling": "contact_clock",
    }


def cross_section(engine, y, half_width=18):
    amounts = engine.surface("amount", (65, y - half_width, 40, 2 * half_width + 1))
    return [sum(amounts[i:i + 40]) for i in range(0, len(amounts), 40)]


def spread(profile):
    mass = sum(profile)
    center = sum(y * amount for y, amount in enumerate(profile)) / mass
    return math.sqrt(sum(amount * (y - center) ** 2 for y, amount in enumerate(profile)) / mass)


class FanBrush(unittest.TestCase):
    def test_the_fan_turns_with_the_ferrule_at_two_widths(self):
        for width in (20, 40):
            widths = []
            for angle in (0, 45, 90):
                with Engine(fan_study(width)) as engine:
                    engine.apply({"op": "load", "color": "#546671"})
                    engine.apply({"op": "stroke", "points": [[0, 24, 90, .5, angle],
                                                            [380, 145, 90, .5, angle],
                                                            [420, 145, 90, 0, angle]]})
                    widths.append(spread(cross_section(engine, 90)))
            edge, diagonal, broad = widths
            with self.subTest(width=width):
                self.assertLess(edge, diagonal)
                self.assertLess(diagonal, broad)
                self.assertGreater(broad, edge * 1.7)

    def test_one_finite_load_paints_three_passes(self):
        with Engine(fan_study(30)) as engine:
            engine.apply({"op": "load", "color": "#546671"})
            engine.apply({"op": "stroke", "points": [[0, 24, 36, .5, 90], [340, 145, 36, .5, 90],
                                                     [440, 145, 78, .5, 90], [780, 24, 78, .5, 90],
                                                     [880, 24, 120, .5, 90], [1220, 145, 120, .5, 90],
                                                     [1250, 145, 120, 0, 90]]})
            early = cross_section(engine, 36)
            later = cross_section(engine, 120)
            self.assertGreater(sum(early), 0)
            self.assertGreater(sum(later), .65 * sum(early))
            self.assertAlmostEqual(spread(later), spread(early), delta=.7)
            engine.apply({"op": "wipe"})
            engine.apply({"op": "stroke", "points": [[0, 24, 163, .5, 90], [340, 145, 163, .5, 90]]})
            self.assertEqual(sum(cross_section(engine, 163)), 0)

    def test_mixed_studio_kit_uses_metering_built_into_the_fan(self):
        document = oil_starter()
        inherited_feed = document["brush_feed"]
        apply_setup(document, {"canvas": {"width": 12, "height": 12},
                               "brushes": {"flat": 10, "feather": 8}, "brush_heads": {"feather": "fan-v1"}})
        saved = config_of(document)
        self.assertEqual(saved["brush_heads"], {"feather": "fan-v1"})
        self.assertEqual(saved["brush_feed"], {"by_brush": {"flat": inherited_feed}})


if __name__ == "__main__":
    unittest.main()
