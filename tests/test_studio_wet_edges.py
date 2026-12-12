"""A pressure-driven trickle beside a stroke must preserve underpaint colors."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from engine import Engine
from painting import oil_starter


class StudioWetEdges(unittest.TestCase):
    def test_thin_pressure_deposit_preserves_the_wet_stack(self):
        studio = oil_starter()
        canvas = studio["canvas"]
        canvas.update(width=132, height=84, paper="#9fa49d")
        canvas["ground_map"].update(width=1, height=1, pitch_mm=[6.6, 4.2],
                                    height_um_f32le="AAAAAA==", sample_id="flat ground")
        studio["brushes"] = {"ground": 52, "mark": 14}
        earlier = deepcopy(studio)
        earlier["wet_rework"].pop("buried_optics", None)
        remote = (18, 68, 78, 4)
        mark = (35, 40, 60, 15)

        def paint(config):
            with Engine(config) as engine:
                for color, amount, pressure in (("#1d303e", .95, .72), ("#e4ded1", .87, .74),
                                                ("#b39b87", .22, .41)):
                    engine.apply(dict(op="load", brush="ground", color=color, amount=amount,
                                      tip_fraction=1, coat_fraction=.12))
                    engine.apply(dict(op="stroke", brush="ground", points=[
                        [0, -6, 43, pressure, 90], [250, 55, 43, pressure, 90], [500, 140, 43, pressure, 90]]))
                engine.apply(dict(op="load", brush="mark", color="#315646", amount=.9,
                                  tracer=1, tip_fraction=1, coat_fraction=.05))
                before = [engine.pixels(rect, albedo=True)[2] for rect in (remote, mark)]
                height = engine.surface("free_surface_um", remote)
                direct = []
                engine.apply(dict(op="stroke", brush="mark", points=[
                    [0, 37, 47, .66, 78], [140, 67, 48, .74, 86], [240, 95, 48, 0, 86]]),
                    transfer_sink=direct.append, transfer_crop=remote)
                self.assertEqual(direct, [])
                rise = max(abs(a-b) for a, b in zip(height, engine.surface("free_surface_um", remote)))
                self.assertGreater(rise, 0.)
                self.assertLess(rise, .1)  # Micrometres. Only a thin pressure-driven deposit reached here.
                self.assertGreater(max(engine.surface("tracer", remote)), 0.)
                self.assertGreater(max(engine.surface("tracer", mark)), 1.)
                shifts = [max(abs(a-b) for a, b in zip(old, engine.pixels(rect, albedo=True)[2]))
                          for old, rect in zip(before, (remote, mark))]
                material = {name: engine.surface(name).tobytes() for name in
                            ("amount", "tracer", "buried", "bound", "mobile", "free_surface_um", "firm_surface_um")}
                return shifts, material

        (old_remote, old_mark), old_fields = paint(earlier)
        (new_remote, new_mark), fields = paint(studio)
        self.assertGreater(old_remote, 40)
        self.assertLessEqual(new_remote, 3)
        self.assertGreater(new_mark, 90)
        self.assertEqual(new_mark, old_mark)
        for name in fields:
            with self.subTest(field=name):
                self.assertTrue(fields[name] == old_fields[name])


if __name__ == "__main__":
    unittest.main()
