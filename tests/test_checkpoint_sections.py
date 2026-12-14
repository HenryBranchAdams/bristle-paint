"""Check the explicit native checkpoint envelope and same-layout legacy payloads."""
from io import BytesIO
from math import tau
import struct
import unittest

from test_brush_heads import Engine
from bristle_paint.painting import studio_document
from bristle_paint.restart import capture_paint_state, restore_paint_state


U32 = struct.Struct("=I")
HEADER = struct.Struct("=III8I")
SECTION = struct.Struct("=IQ")


class CheckpointSections(unittest.TestCase):
    def test_deep_lift_recovers_the_original_color_after_restore(self):
        # 32 alternating 4 µm coats. A clean roller lifts 31 of them.
        def roller(thickness, fraction):
            return dict(kind="brayer", width=24, capacity=56*24/16*thickness/40/fraction,
                        rolling=dict(version=1, radius_px=56/tau, sectors=56, compliance_um=500))

        doc = studio_document(dict(canvas=dict(width=64, height=40, smooth_ground=True),
                                   palette="winton-v1", brushes=dict(flat=8),
                                   tools=dict(base=roller(4, .82), lift=roller(124, .9))))
        line = [[0, 4, 20, 1, 90], [2, 60, 20, 1, 90]]
        crop = (8, 15, 48, 10)
        with Engine(doc) as panel:
            for i in range(32):
                color = "yellow" if i % 2 else "blue"
                panel.apply(dict(op="load", tool="base", color={color: 1}, tracer=i % 2))
                panel.apply(dict(op="stroke", tool="base", points=line))
                if i == 0:
                    blue = panel.pixels(crop, albedo=True)
            self.assertNotEqual(panel.pixels(crop, albedo=True), blue)
            for packed in (False, True):
                with Engine(doc) as restored:
                    data = BytesIO()
                    tag = capture_paint_state(panel, data, packed=packed)
                    if not packed:
                        # Both earlier layouts wrote a recipe for every fixed slot.
                        self.assertEqual(HEADER.unpack_from(data.getbuffer())[1], 3)
                        for version in (1, 2):
                            old = BytesIO(data.getvalue())
                            old.seek(4)
                            old.write(U32.pack(version))
                            old.seek(0)
                            with self.assertRaisesRegex(ValueError, "invalid native checkpoint"):
                                restore_paint_state(restored, old, tag)
                    data.seek(0)
                    restore_paint_state(restored, data, tag)
                    restored.apply(dict(op="stroke", tool="lift", points=line))
                    self.assertEqual(restored.pixels(crop, albedo=True), blue)
                    self.assertLess(max(restored.surface("tracer", crop)), 1.e-6)
                    self.assertLess(max(abs(q - .1) for q in restored.surface("amount", crop)), 1.e-6)

    def test_picked_up_color_turns_with_the_tool_after_restore(self):
        # The top stripe carries a tracer. A quarter turn puts it on the right.
        roller = dict(kind="brayer", width=26, capacity=145,
                      rolling=dict(version=1, radius_px=56/tau, sectors=56, compliance_um=500))
        for kind in ("knife", "pad", "sponge"):
            tool = dict(kind=kind, width=42, depth=36, capacity=10)
            doc = studio_document(dict(canvas=dict(width=128, height=64, smooth_ground=True),
                                       tools=dict(base=roller, tip=tool), brushes=dict(flat=8)))
            with self.subTest(kind=kind), Engine(doc) as e, Engine(doc) as resumed:
                for y, color in [(19, "#f1bf19"), (45, "#982437")]:
                    e.apply(dict(op="load", tool="base", color=color, tracer=int(y < 32)))
                    e.apply(dict(op="stroke", tool="base", points=[[0,4,y,1,90], [100,60,y,1,90]]))
                e.apply(dict(op="stroke", tool="tip", points=[[0,32,32,1,0]]))
                saved = BytesIO()
                tracer = capture_paint_state(e, saved)
                saved.seek(0)
                restore_paint_state(resumed, saved, tracer)
                for panel in (e, resumed):
                    panel.apply(dict(op="stroke", tool="tip", points=[[0,96,32,1,90]]))
                self.assertEqual(e.pixels(), resumed.pixels())
                self.assertEqual(e.stats(), resumed.stats())
                tag = e.surface("tracer")
                left = sum(t for i, t in enumerate(tag) if 64 <= i % 128 < 96)
                right = sum(t for i, t in enumerate(tag) if i % 128 >= 96)
                self.assertGreater(right, 10 * left)
                depth = e.surface("amount")
                self.assertGreater(sum(v for i, v in enumerate(depth) if 64 <= i % 128 < 96), right / 2)

    def test_rewind_discards_coats_added_outside_the_saved_paint(self):
        document = studio_document({"canvas": {"width": 64, "height": 64}, "brushes": {"flat": 8}})
        with Engine(document) as engine:
            def stripe(y):
                engine.apply({"op": "load", "brush": "flat", "color": "#2876c5"})
                engine.apply({"op": "stroke", "brush": "flat",
                              "points": [[0, 8, y, .8, 0], [200, 56, y, .8, 0]]})
                engine.apply({"op": "wait", "seconds": 86400})  # let some pigment bind

            stripe(50)
            saved = BytesIO()
            tracer = capture_paint_state(engine, saved)
            image = engine.pixels()
            stripe(12)
            later = BytesIO()
            capture_paint_state(engine, later)
            self.assertGreater(later.tell(), saved.tell())  # more cells holding partially set paint
            saved.seek(0)
            restore_paint_state(engine, saved, tracer)
            self.assertEqual(engine.pixels(), image)
            stripe(12)
            replayed = BytesIO()
            capture_paint_state(engine, replayed)
            self.assertEqual(replayed.getvalue(), later.getvalue())

    def test_surface_observation_is_transient_and_restore_invalidates_its_token(self):
        document = {"format": "bristle-paint/2", "canvas": {"width": 64, "height": 32}}
        with Engine(document) as engine:
            capture = engine.rectangle()
            original = BytesIO()
            tracer = capture_paint_state(engine, original)
            token, tiles, ground_dirty = engine.consume_surface_tiles(capture, 32, 0)
            self.assertEqual((tiles, ground_dirty), (None, True))
            next_token, tiles, ground_dirty = engine.consume_surface_tiles(capture, 32, token)
            self.assertEqual((tiles, ground_dirty), ([], False))
            engine.stop_surface_tiles(token)  # a retired reader cannot disable its successor
            current, tiles, ground_dirty = engine.consume_surface_tiles(capture, 32, next_token)
            self.assertEqual((tiles, ground_dirty), ([], False))
            watched = BytesIO()
            capture_paint_state(engine, watched)
            self.assertEqual(watched.getvalue(), original.getvalue())
            watched.seek(0)
            restore_paint_state(engine, watched, tracer)
            _, tiles, ground_dirty = engine.consume_surface_tiles(capture, 32, current)
            self.assertEqual((tiles, ground_dirty), (None, True))

    def test_native_sections_and_legacy_layout(self):
        document = {"format": "bristle-paint/2", "seed": 12,
                    "canvas": {"width": 32, "height": 24},
                    "brushes": {"flat": 8}}
        with Engine(document) as original:
            original.apply({"op": "load", "brush": "flat", "color": "#4d9a90",
                            "tracer": 1, "amount": .73})
            original.apply({"op": "stroke", "brush": "flat",
                            "points": [[0, 8, 11, .5, 0], [100, 24, 13, .5, 0]]})
            output = BytesIO()
            tracer = capture_paint_state(original, output)
            payload = output.getvalue()
            expected_rgb = original.pixels(albedo=True)
            expected_tracer = original.surface("tracer")
        magic, version, features, *_ = HEADER.unpack_from(payload)
        self.assertEqual((magic, version, features), (0x42525355, 1, 0))
        position = HEADER.size
        starts, bodies = [], []
        for expected in (1, 2, 3):
            starts.append(position)
            kind, size = SECTION.unpack_from(payload, position)
            self.assertEqual(kind, expected)
            position += SECTION.size
            self.assertGreater(size, 0)
            bodies.append(payload[position:position + size])
            position += size
        self.assertEqual(position, len(payload))
        legacy = U32.pack(0x42525354) + U32.pack(5) + payload[12:HEADER.size] + b"".join(bodies)
        for data in (payload, legacy):
            with Engine(document) as restored:
                restore_paint_state(restored, BytesIO(data), tracer)
                self.assertEqual(restored.pixels(albedo=True), expected_rgb)
                self.assertEqual(restored.surface("tracer"), expected_tracer)
        broken = [
            ("version", payload[:4] + U32.pack(2) + payload[8:]),
            ("flags", payload[:8] + U32.pack(8) + payload[12:]),
            ("unknown section", payload[:starts[0]] + U32.pack(99) + payload[starts[0] + 4:]),
            ("wrong size", payload[:starts[1]] + SECTION.pack(2, 1) + payload[starts[1] + SECTION.size:]),
            ("overflow size", payload[:starts[1]] + SECTION.pack(2, 2**64-1) + payload[starts[1] + SECTION.size:]),
            ("truncated", payload[:-1]), ("trailing", payload + b"!"),
        ]
        for reason, data in broken:
            with self.subTest(reason=reason), Engine(document) as candidate:
                with self.assertRaisesRegex(ValueError, "invalid native checkpoint"):
                    restore_paint_state(candidate, BytesIO(data), tracer)
