"""Check signed bristle contact and pose compaction on path-following heads."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from engine import Engine, HAIR_FIELDS


HEADS = ("round-v1", "round-v2", "filbert-v1", "rake-v1")


def study(head):
    return {"format": "bristle-paint/2", "seed": 17, "canvas": {"width": 144, "height": 108},
            "brushes": {"stamp": 26}, "brush_heads": {"stamp": head},
            "pose_sampling": "contact_clock", "footprint": "cell_integral"}


def lay_color(engine, points, *, edge_only=False, observer=None):
    load = {"op": "load", "color": "#425d62", "amount": .9}
    if edge_only:
        load["range"] = [.72, 1]
    engine.apply(load)
    engine.apply({"op": "stroke", "points": points}, observer=observer, interval_ms=60)


class BrushPathOrientation(unittest.TestCase):
    def test_nearly_perpendicular_turns_keep_the_same_loaded_side(self):
        for head in HEADS:
            with self.subTest(head=head):
                centroids = []
                for dx in (.0001, -.0001):
                    with Engine(study(head)) as engine:
                        lay_color(engine, [[0, 25, 30, .6, 0, .7], [125, 70, 30, .6, 0, .7],
                                           [250, 70 + dx, 80, .6, 0, .7]], edge_only=True)
                        values = engine.surface("amount", (49, 58, 43, 13))
                    centroids.append(sum((49 + i % 43) * value for i, value in enumerate(values)) / sum(values))
                self.assertLess(max(centroids), 70)
                self.assertAlmostEqual(*centroids, delta=.02)

    def test_exact_reversal_keeps_the_same_fibers_at_each_edge(self):
        for head in HEADS:
            with self.subTest(head=head), Engine(study(head)) as engine:
                observed = []

                def read_edges(ms, observed=observed):
                    states = engine.hair_states("stamp")
                    stride = len(HAIR_FIELDS)
                    y = HAIR_FIELDS.index("y_px")
                    observed.append((ms, states[y], states[y - stride]))

                lay_color(engine, [[0, 23, 50, .65, 0, .7], [130, 70, 50, .65, 0, .7],
                                   [260, 23, 50, .65, 0, .7]], edge_only=True, observer=read_edges)
                self.assertEqual(observed[0][0], 0)
                self.assertEqual(observed[-1][0], 260)
                self.assertTrue(all(low < 50 < high for _, low, high in observed))

    def test_moving_round_shortens_contact_in_the_pull_direction(self):
        document = study("round-v1")
        stride = len(HAIR_FIELDS)

        def touchdown(destination):
            landed = []
            with Engine(document) as engine:
                def collect(ms):
                    if ms == 0:
                        states = engine.hair_states("stamp")
                        landed.extend(tuple(states[i:i + stride]) for i in range(0, len(states), stride))

                lay_color(engine, [[0, 37, 50, .75, 90], [120, *destination, .75, 90]],
                          observer=collect)
            firm = [values for values in landed if values[HAIR_FIELDS.index("contact")] == 1]
            self.assertTrue(firm)
            spans = []
            for field in ("x_px", "y_px"):
                index = HAIR_FIELDS.index(field)
                positions = [values[index] for values in firm]
                spans.append(max(positions) - min(positions))
            return spans

        stationary_x, stationary_y = touchdown((37, 50))
        moving_x, moving_y = touchdown((87, 50))
        self.assertLess(moving_x, .4 * stationary_x)
        self.assertGreater(moving_y, .7 * stationary_y)

    def test_redundant_barrel_knots_do_not_change_the_moving_run(self):
        for head in HEADS:
            with self.subTest(head=head):
                fields = []
                for angle in (90, 35):
                    with Engine(study(head)) as engine:
                        lay_color(engine, [[0, 23, 50, .65, 90], [125, 63.5, 50, .65, angle],
                                           [250, 104, 50, .65, 90], [310, 104, 50, .65, angle],
                                           [400, 104, 50, .65, 90], [450, 104, 50, 0, 90]])
                        fields.append((engine.pixels(albedo=True)[2], engine.surface("amount")))
                self.assertEqual(*fields)

    def test_leading_hold_keeps_authored_rotation(self):
        document = study("filbert-v1")
        before_first_move = []
        for angle in (0, 90):
            with Engine(document) as engine:
                lay_color(engine, [[0, 21, 50, .65, 0], [80, 21, 50, .65, angle],
                                   [160, 21, 50, .65, 0], [320, 109, 50, .65, 0]])
                before_first_move.append(engine.surface("amount", (5, 33, 16, 35)))
        self.assertNotEqual(*before_first_move)

    def test_airborne_approach_keeps_barrel_control_for_stationary_dab(self):
        document = study("filbert-v1")
        for angle in (0, 90):
            for approach in ((28, 50), (75, 17), (75, 50)):
                with self.subTest(angle=angle, approach=approach):
                    with Engine(document) as engine:
                        lay_color(engine, [[0, *approach, 0, 0], [135, 75, 50, 0, angle],
                                           [245, 75, 50, .65, angle], [335, 75, 50, .65, angle]])
                        painted = [divmod(index, engine.width) for index, amount
                                   in enumerate(engine.surface("amount")) if amount > .01]
                    rows, cols = zip(*painted)
                    width, height = max(cols) - min(cols) + 1, max(rows) - min(rows) + 1
                    major, minor = (width, height) if angle == 0 else (height, width)
                    self.assertGreater(major, 1.3 * minor)

    def test_rotation_is_kept_at_a_stationary_dab_after_lift(self):
        document = study("filbert-v1")
        document["wet_rework"] = {"full_contact_depth": 1., "contact_boundary": "lift_off"}
        dab_fields = []
        for angle in (0, 90):
            with Engine(document) as engine:
                lay_color(engine, [[0, 21, 50, .65, 90], [140, 60, 50, .65, 90], [170, 60, 50, 0, 90],
                                   [200, 109, 55, 0, 0], [260, 109, 55, .65, 0],
                                   [330, 109, 55, .65, angle], [400, 109, 55, .65, 0]])
                dab_fields.append(engine.surface("amount", (91, 37, 37, 37)))
        self.assertNotEqual(*dab_fields)


if __name__ == "__main__":
    unittest.main()
