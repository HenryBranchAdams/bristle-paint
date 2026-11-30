"""A barrel-operated oil flat seats its narrow working edge and spends its finite charge."""
import io
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from engine import Engine, HAIR_FIELDS, TRANSFER_KINDS
from restart import capture_paint_state, restore_paint_state


EVENT = struct.Struct("<dddiiiiii")


def study(shaped=True):
    doc = {
        "format": "bristle-paint/2", "seed": 2026,
        "canvas": {"width": 160, "height": 92, "pixels_per_unit": 2, "paper": "#ffffff",
                   "ground_map": {"sample_id": "level priming", "width": 1, "height": 1,
                                  "pitch_mm": [16, 9.2], "mm_per_unit": .2, "datum_um": 0,
                                  "full_indent_um": 500, "paint_unit_um": 40, "height_um_f32le": "AAAAAA=="}},
        "brushes": {"flat": 40}, "footprint": "cell_integral", "pose_sampling": "contact_clock",
    }
    if shaped:
        doc["brush_heads"] = {"flat": "oil-flat-v1"}
    return doc


CHARGE = {"op": "load", "brush": "flat", "color": "#425d62", "amount": .86, "tracer": .31,
          "tip_fraction": 1, "coat_fraction": .15}


def pull(y, pressure, rotation):
    return {"op": "stroke", "brush": "flat", "points": [
        [0, 25, y, pressure, rotation], [265, 133, y, pressure, rotation], [300, 145, y, 0, rotation]]}


def section_width(shaped, pressure, rotation):
    with Engine(study(shaped)) as sim:
        sim.apply(CHARGE)
        sim.apply(pull(44, pressure, rotation))
        section = sim.surface("amount", (90, 0, 1, 92))
        cutoff = .1 * max(section)
        visible = [i for i, amount in enumerate(section) if amount > cutoff]
        return visible[-1] - visible[0] + 1


class OilFlatBrush(unittest.TestCase):
    def test_barrel_turns_the_edge_and_pressure_engages_the_shoulders(self):
        light = section_width(True, .25, 90)
        pressed = section_width(True, .70, 90)
        self.assertLess(light, pressed)
        self.assertLess(section_width(True, .70, 0), pressed)
        self.assertLess(pressed, section_width(False, .70, 90))

    def test_sideways_travel_opens_the_wet_edge_of_version_two(self):
        def seated_span(head, rise):
            doc = study()
            doc["brush_heads"] = {"flat": head}
            with Engine(doc) as model:
                model.apply(CHARGE)
                spans = []
                def measure(ms):
                    if 85 <= ms <= 145:
                        state = model.hair_states("flat")
                        count = len(HAIR_FIELDS)
                        across = [state[i + HAIR_FIELDS.index("y_px")] for i in range(0, len(state), count)
                                  if state[i + HAIR_FIELDS.index("contact")] == 1]
                        if across:
                            spans.append(max(across) - min(across))

                model.apply({"op": "stroke", "brush": "flat", "points": [
                    [0, 35, 46, .56, 90], [185, 105, 46 + rise, .56, 90]]}, observer=measure, interval_ms=10)
                self.assertTrue(spans)
                return sum(spans) / len(spans)

        straight = seated_span("oil-flat-v2", 0)
        for rise in (-25, 25):
            with self.subTest(rise=rise):
                tilted = seated_span("oil-flat-v2", rise)
                self.assertGreater(tilted, 1.35 * straight)
                self.assertGreater(tilted, 1.35 * seated_span("oil-flat-v1", rise))

    def test_checkpoint_preserves_wet_toe_and_signed_mixture_transfer(self):
        for head in ("oil-flat-v1", "oil-flat-v2"):
            with self.subTest(head=head):
                self.check_wet_toe(head)

    def check_wet_toe(self, head):
        doc = study()
        doc["brush_heads"] = {"flat": head}
        with Engine(doc) as sim, Engine(doc) as resumed:
            sim.apply(CHARGE)
            sim.apply(pull(30, .4, 90))
            saved = io.BytesIO()
            capture_paint_state(sim, saved)
            saved.seek(0)
            restore_paint_state(resumed, saved, sim.tracer_in_use)
            results = []
            for model in (sim, resumed):
                before = sum(model.surface("amount")) / 4
                donor = sum(model.surface("tracer")) / 4
                records = []
                model.apply(pull(59, .6, 90), transfer_sink=records.append)
                trace = b"".join(records)
                total = tag = belly = 0.
                for _, volume, tracer, _, _, _, _, kind, contact in EVENT.iter_unpack(trace):
                    name = TRANSFER_KINDS[kind]
                    sign = -1 if name == "pickup" else 1
                    total += sign * volume
                    tag += sign * tracer
                    if name == "pressed_belly":
                        self.assertEqual(contact, 1)
                        belly += volume
                self.assertGreater(belly, 0.)
                self.assertAlmostEqual(total, sum(model.surface("amount")) / 4 - before, delta=.001)
                self.assertAlmostEqual(tag, sum(model.surface("tracer")) / 4 - donor, delta=.001)
                self.assertAlmostEqual(tag, .31 * total, delta=.001)
                self.assertLess(abs(model.stats()["balance_error"]), .001)
                results.append((model.pixels(), model.surface("free_surface_um"), model.hair_states("flat"), trace))
            self.assertEqual(*results)


if __name__ == "__main__":
    unittest.main()
