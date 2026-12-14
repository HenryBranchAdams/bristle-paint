"""A pressure-driven trickle beside a stroke must preserve underpaint colors."""
from copy import deepcopy
from io import BytesIO
import unittest

from bristle_paint.engine import DAY, Engine, config_of, dry_time
from bristle_paint.painting import oil_starter, studio_document, validate_saved_setup
from bristle_paint.restart import capture_paint_state, restore_paint_state


class StudioWetEdges(unittest.TestCase):
    def test_swept_film_travels_with_the_hairs_before_the_brush_lifts(self):
        # A broad pull runs across the same wet stripe, first with a clean
        # brush, then with a full red one. Only the stripe carries a tracer.
        doc = studio_document(dict(canvas=dict(width=480, height=976), brushes={"donor": 40, "mark": 38}))
        doc["canvas"].update(width=120, height=244, pixels_per_unit=1)
        doc["wet_rework"].update(pickup_layers="surface", drying_clock="oil")
        doc.update(seed=845, open_seconds=DAY, wet_exchange="sliding_film")
        with self.assertRaisesRegex(ValueError, "sliding_film"):
            validate_saved_setup(config_of(doc), "fb51ee61a86a7680285427e19ce7e584de248cc36e198a3a9829aebe2ce5f277")

        def pull(model, loaded=False, dry=False):
            with Engine(dict(doc, wet_exchange=model)) as e:
                e.apply(dict(op="load", brush="donor", color="#1a52ef", tracer=1, amount=.8))
                e.apply(dict(op="stroke", brush="donor", points=[[0, 6, 46, .85, 90], [300, 114, 46, .85, 90]]))
                if dry:
                    e.apply(dict(op="wait", seconds=7*DAY))
                if loaded:
                    e.apply(dict(op="load", brush="mark", color="#ff492f", amount=.95))
                e.apply(dict(op="stroke", brush="mark", points=[
                    [0, 60, 6, .78, 0], [460, 60, 195, .78, 0], [540, 60, 223, 0, 0]]))
                blue = e.surface("tracer")
                ledger = e.stats()["tracer"]
                self.assertAlmostEqual((sum(blue) + sum(ledger["on_brushes"].values())) / ledger["supplied"], 1., places=6)
                return (*[sum(blue[y*120:(y+38)*120]) for y in (76, 114, 152, 196)], ledger["on_brushes"]["mark"])

        _, old_middle, _, old_end, _ = pull("shared_receding_contact")
        near, middle, far, end, held = pull("sliding_film")
        self.assertGreater(near, middle)
        self.assertGreater(middle, far)
        self.assertGreater(far, 0)
        self.assertGreater(held, 0)
        self.assertGreater(middle, old_middle)
        self.assertLess(end, old_end)
        self.assertTrue(all(v > 0 for v in pull("sliding_film", loaded=True)))
        self.assertEqual(pull("sliding_film", loaded=True, dry=True), (0, 0, 0, 0, 0))

    def test_oil_pickup_after_a_rest_and_restart(self):
        doc = studio_document(dict(palette="winton-v1", canvas=dict(width=112, height=94),
                                   brushes={"base": 46, "sweeper": 22}, brush_heads={"base": "filbert-v1"}))
        doc["canvas"]["pixels_per_unit"] = 1
        doc["canvas"]["ground_map"]["mm_per_unit"] = .05
        doc["wet_rework"].update(pickup_layers="surface", drying_clock="oil")
        del doc["open_seconds"]
        config = config_of(doc)
        self.assertEqual(config["open_seconds"], DAY)
        with self.assertRaisesRegex(ValueError, "oil drying"):
            config_of(dict(doc, open_seconds=60))
        with self.assertRaisesRegex(ValueError, "surface"):
            config_of(dict(doc, wet_rework=dict(doc["wet_rework"], pickup_layers="workable")))
        with self.assertRaisesRegex(ValueError, "oil drying"):
            validate_saved_setup(config, "7aa13e0db8daf859a2da350fab0e5085c5bf081cbd4741a5b1f6b263990ffb4b")

        def crossing(tube, days):
            with Engine(doc) as brush, Engine(doc) as restored:
                brush.apply(dict(op="load", brush="base", color={tube: 1}, tracer=1, amount=1, tip_fraction=1))
                brush.apply(dict(op="stroke", brush="base", points=[[0, 5, 31, .76, 90], [260, 107, 31, .76, 90]]))
                color = brush.pixels(albedo=True)
                height = brush.surface("free_surface_um")
                brush.apply(dict(op="wait", seconds=days*DAY/2))
                saved = BytesIO()
                tag = capture_paint_state(brush, saved)
                restore_paint_state(restored, BytesIO(saved.getvalue()), tag)
                for engine in (brush, restored):
                    engine.apply(dict(op="wait", seconds=days*DAY/2))
                    self.assertEqual(engine.pixels(albedo=True), color)
                    self.assertLess(max(abs(a-b) for a, b in zip(height, engine.surface("free_surface_um"))), 2e-5)
                    engine.apply(dict(op="stroke", brush="sweeper", points=[[0, 38, 9, .61, 0], [300, 63, 80, .61, 10]]))
                self.assertEqual(brush.stats(), restored.stats())
                self.assertEqual(brush.pixels(), restored.pixels())
                picked = brush.stats()["tracer"]["last_picked_up"]
                brush.apply(dict(op="wait", seconds=dry_time(config), set_glaze=True))
                self.assertEqual(max(brush.surface("mobile")), 0)
                return picked

        fresh = crossing("umber", 0)
        self.assertGreater(fresh, crossing("umber", 1))
        self.assertGreater(crossing("white", 2), 0)
        self.assertEqual(crossing("umber", 2), 0)
        self.assertEqual(crossing("white", 5), 0)

    def test_shallow_crossing_shelters_the_blue_underpaint(self):
        doc = studio_document(dict(canvas=dict(width=162, height=116), brushes={"load": 54, "mark": 23},
                                   brush_heads={"load": "filbert-v1"}))
        doc["canvas"]["pixels_per_unit"] = 1
        doc["canvas"]["ground_map"]["mm_per_unit"] = .05
        doc["wet_rework"].update(full_contact_depth=.18, pickup_layers="surface")
        pooled = deepcopy(doc)
        pooled["wet_rework"]["pickup_layers"] = "workable"
        with Engine(doc) as paint, Engine(doc) as copy, Engine(pooled) as earlier:
            for i in range(5):
                start, end = (157, 4) if i % 2 else (4, 157)
                for engine in (paint, earlier):
                    engine.apply(dict(op="load", brush="load", amount=.98, tip_fraction=1, coat_fraction=.18,
                                      color="#eddaa9" if i else "#153a69", tracer=int(i == 0)))
                    engine.apply(dict(op="stroke", brush="load", points=[[0, start, 52, .74, 90], [385, end, 52, .74, 90]]))
            saved = BytesIO()
            tagged = capture_paint_state(paint, saved)
            restore_paint_state(copy, BytesIO(saved.getvalue()), tagged)
            for engine in (paint, copy, earlier):
                engine.apply(dict(op="stroke", brush="mark", points=[
                    [0, 63, 33, .83, 0], [170, 69, 59, .83, 0], [430, 86, 98, .83, 0], [510, 92, 109, .1, 0]]))
                stats = engine.stats()["tracer"]
                total = stats["wiped"] + sum(stats["on_brushes"].values()) + sum(engine.surface("tracer"))
                self.assertAlmostEqual(total / stats["supplied"], 1., places=6)
            self.assertEqual(paint.pixels(), copy.pixels())
            self.assertEqual(paint.stats(), copy.stats())
            new, old = paint.stats(), earlier.stats()
            self.assertAlmostEqual(new["last_stroke"]["picked_up"], old["last_stroke"]["picked_up"], delta=.01)
            self.assertGreater(new["tracer"]["last_picked_up"], 0)
            self.assertLess(new["tracer"]["last_picked_up"], old["tracer"]["last_picked_up"] / 2)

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
