"""Check a live preview against the subsequently committed native actions."""
import json
from pathlib import Path
import sqlite3
import struct
from tempfile import TemporaryDirectory
import unittest
import zlib

from test_relief_replay import cli


def rgb_rows(path):
    # The engine's PNG writer emits unfiltered RGB in a single IDAT chunk.
    data = Path(path).read_bytes()
    width, height = struct.unpack_from(">II", data, 16)
    scanlines = zlib.decompress(data[41:-12])
    stride = 1 + width * 3
    return [scanlines[y * stride + 1:(y + 1) * stride] for y in range(height)]


class StrokePreview(unittest.TestCase):
    def test_preview_preserves_head_and_material_and_matches_commit(self):
        with TemporaryDirectory() as temp:
            journal = Path(temp) / "painting.sqlite"

            def serve(requests, *options):
                commands = "".join(json.dumps(request) + "\n" for request in requests)
                return [json.loads(line) for line in
                        cli("serve", journal, "--context", *options, commands=commands).stdout.splitlines()]

            donor = dict(op="stroke", brush="flat", points=[[0, 82, 85, .7, 90],
                                                           [190, 151, 86, .7, 90],
                                                           [225, 161, 87, 0, 90]])
            crop = [64, 61, 126, 60]
            guard = [17, 20, 12, 14]
            _, _, painted = serve([
                dict(op="load", id="donor", color="#274a87", amount=.88, tracer=1),
                dict(donor, id="underpaint", preview=False),
            ], "--oil-fast")
            path = dict(op="stroke", brush="flat", points=[[0, 81, 98, 0, 98],
                                                          [38, 95, 95, .57, 98],
                                                          [205, 170, 83, .66, 90],
                                                          [228, 180, 80, 0, 90]])
            load = dict(op="load", color="#ad6343", amount=.79)
            probe = dict(op="preview-stroke", actions=[load, path], crop=crop, guard_crop=guard,
                         if_revision=2, if_revision_id=painted["revision_id"])
            light_path = dict(path, points=[[ms, x, y, pressure * .7, angle]
                                           for ms, x, y, pressure, angle in path["points"]])
            variants = [dict(label="Fresh load", actions=[load, path]),
                        dict(label="Lighter retained charge", actions=[light_path])]
            compare = dict(probe, variants=variants, overlay=True)
            del compare["actions"]
            invalid_variant = dict(label="Bad brush", actions=[dict(path, brush="missing")])
            saved = journal.read_bytes()
            _, before, original_charge, stale, rejected, preview, held = serve([
                dict(op="observe", crop=crop), dict(op="inventory", brush="flat"),
                dict(probe, if_revision=1),
                dict(probe, actions=[load, dict(path, brush="missing")]),
                probe, dict(probe, actions=[light_path], overlay=True),
            ])
            _, stale_batch, bad_batch, ambiguous, batch, plain_batch, after_charge, after = serve([
                dict(compare, if_revision=1),
                dict(compare, variants=[variants[0], invalid_variant]),
                dict(compare, actions=[path]),
                compare, dict(compare, variants=variants[:1], overlay=False),
                dict(op="inventory", brush="flat"),
                dict(op="observe", crop=crop),
            ])
            self.assertFalse(stale["ok"])
            self.assertIn("expected revision 1", stale["error"])
            self.assertFalse(rejected["ok"])
            self.assertIn("unknown brush", rejected["error"])
            self.assertFalse(stale_batch["ok"])
            self.assertIn("expected revision 1", stale_batch["error"])
            self.assertFalse(bad_batch["ok"])
            self.assertIn("unknown brush", bad_batch["error"])
            self.assertFalse(ambiguous["ok"])
            self.assertIn("either actions or variants", ambiguous["error"])
            self.assertEqual(journal.read_bytes(), saved)
            self.assertEqual(original_charge, after_charge)
            self.assertEqual(before, after)
            self.assertEqual(after["revision"], 2)
            self.assertEqual(preview["revision_id"], painted["revision_id"])
            self.assertEqual(preview["guard"], dict(crop=guard, rgb_equal=True, amount_equal=True,
                                                    free_surface_um_equal=True))
            self.assertGreater(preview["rgb_change"]["changed_sites"], 0)
            self.assertGreater(preview["trial_stats"]["last_stroke"]["picked_up"], 0)
            self.assertGreater(held["trial_stats"]["last_stroke"]["deposited"], 0)
            self.assertNotEqual(Path(held["image"]).read_bytes(), Path(preview["image"]).read_bytes())
            self.assertEqual(Path(preview["before_image"]).read_bytes(), Path(before["image"]).read_bytes())
            self.assertTrue(batch["ok"], batch)
            self.assertTrue(plain_batch["ok"], plain_batch)
            self.assertNotIn("overlay_image", preview)
            self.assertNotIn("overlay_image", plain_batch)
            self.assertEqual(len(plain_batch["variants"]), 1)
            self.assertEqual([item["label"] for item in batch["variants"]],
                             [item["label"] for item in variants])
            for key in ("revision", "revision_id", "crop", "paint_before"):
                self.assertEqual(batch[key], preview[key], key)
            self.assertEqual(Path(batch["before_image"]).read_bytes(), Path(before["image"]).read_bytes())
            for item, single in zip(batch["variants"], [preview, held]):
                self.assertEqual(Path(item["image"]).read_bytes(), Path(single["image"]).read_bytes())
                for key in ("rgb_change", "guard", "paint_after", "trial_stats"):
                    self.assertEqual(item[key], single[key], key)

            baseline = rgb_rows(batch["before_image"])
            fresh = rgb_rows(preview["image"])
            retained = rgb_rows(held["image"])
            divider = b"\x40" * 6
            self.assertEqual(rgb_rows(batch["comparison_image"]),
                             [divider.join(row) for row in zip(baseline, fresh, retained)])
            overlay_rows = rgb_rows(batch["overlay_image"])
            tinted_retained = rgb_rows(held["overlay_image"])
            stride = crop[2] * 3
            self.assertEqual([row[:stride] for row in overlay_rows], baseline)
            self.assertEqual([row[-stride:] for row in overlay_rows], tinted_retained)
            tinted_fresh = [row[stride + len(divider):2 * stride + len(divider)] for row in overlay_rows]
            changed = 0
            for original, candidate, tinted in zip(baseline, fresh, tinted_fresh):
                for x in range(0, stride, 3):
                    pixel = slice(x, x + 3)
                    self.assertEqual(original[pixel] != candidate[pixel], candidate[pixel] != tinted[pixel])
                    changed += original[pixel] != candidate[pixel]
            self.assertEqual(changed, preview["rgb_change"]["changed_sites"])

            _, committed, observed = serve([batch["variants"][0]["keep"], dict(op="observe", crop=crop)])
            self.assertEqual(Path(preview["image"]).read_bytes(), Path(observed["image"]).read_bytes())
            self.assertIn("tracer", preview["trial_stats"])
            self.assertEqual(committed, dict(preview["trial_stats"], ok=True, revision=4,
                                             revision_id=observed["revision_id"], repeated=False))

    def test_keep_reopens_retries_and_rolls_back_a_partial_choice(self):
        with TemporaryDirectory() as temp:
            journal = Path(temp) / "painting.sqlite"

            def serve(*requests):
                commands = "".join(json.dumps(request) + "\n" for request in requests)
                return [json.loads(line) for line in cli("serve", journal, "--context", commands=commands).stdout.splitlines()[1:]]

            wipe = dict(op="wipe", fraction=.7)
            load = dict(op="load", color="#b85332", range=[.6, 1])
            mark = dict(op="stroke", points=[[0, 45, 70, .55, 90], [150, 117, 72, 0, 74]])
            blue = dict(load, color="#376092")
            actions = [wipe, load, mark]
            compare, before = serve(dict(op="preview-stroke", variants=[
                dict(label="warm", actions=actions), dict(label="cool", actions=[blue, mark]),
            ]), dict(op="inventory"))
            self.assertTrue(compare["ok"], compare)
            warm, cool = compare["variants"]
            choice = warm["keep"]

            with sqlite3.connect(journal) as db:
                db.execute("CREATE TRIGGER fail_mark BEFORE INSERT ON events WHEN NEW.rev=3 "
                           "BEGIN SELECT RAISE(ABORT, 'interrupted after loading'); END")
            failed, still_blank, inventory = serve(choice, dict(op="context"), dict(op="inventory"))
            self.assertIn("interrupted after loading", failed["error"])
            self.assertEqual(still_blank["revision"], 0)
            self.assertEqual(inventory, before)
            with sqlite3.connect(journal) as db:
                db.execute("DROP TRIGGER fail_mark")

            kept, observed, stale, next_edit = serve(choice, dict(op="observe"), cool["keep"],
                                                    dict(op="wait", id="dry", seconds=1))
            self.assertEqual(Path(observed["image"]).read_bytes(), Path(warm["image"]).read_bytes())
            self.assertNotIn("tracer", warm["trial_stats"])
            self.assertEqual(kept, dict(warm["trial_stats"], ok=True, revision=3,
                                       revision_id=observed["revision_id"], repeated=False))
            self.assertFalse(stale["ok"])
            self.assertEqual(next_edit["revision"], 4)
            again, head = serve(choice, dict(op="context"))
            self.assertEqual(again, dict(kept, repeated=True))
            self.assertEqual(head["revision"], 4)
            with sqlite3.connect(journal) as db:
                saved = [json.loads(row[0]) for row in db.execute("SELECT action FROM events WHERE rev<=3 ORDER BY rev")]
            self.assertEqual(saved, actions)

    def test_pad_trial_does_not_keep_the_pickup(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study, journal = folder / "blank.json", folder / "paint.sqlite"
            study.write_text(json.dumps({
                "format": "bristle-paint/2", "seed": 17, "open_seconds": 60,
                "canvas": {"width": 120, "height": 86, "paper": "#84766b"},
                "brushes": {"flat": 16},
                "tools": {"pad": {"kind": "pad", "width": 12, "depth": 10, "capacity": 50}},
                "actions": [],
            }))
            lift = dict(op="stroke", tool="pad", points=[[0, 65, 42, .89, 90]])
            crop = [49, 26, 38, 29]
            requests = [
                dict(op="load", id="blue", color="#376092", amount=.8),
                dict(op="stroke", id="field", points=[[0, 27, 42, .6, 90], [220, 93, 42, .65, 90]],
                     preview=False),
                dict(op="preview-stroke", actions=[lift], guard_crop=[0, 0, 12, 14], crop=crop,
                     if_revision=2),
                dict(op="inventory", tool="pad"),
                dict(lift, id="lift", preview=crop),
            ]
            replies = [json.loads(line) for line in cli(
                "serve", journal, "--study", study, "--context",
                commands="".join(json.dumps(request) + "\n" for request in requests),
            ).stdout.splitlines()]
            _, _, _, trial, inventory, committed = replies
            self.assertTrue(all(row["ok"] for row in replies), replies)
            self.assertGreater(trial["trial_stats"]["tools"]["pad"]["load"], 0)
            self.assertEqual(inventory["load"], 0)
            self.assertEqual(trial["guard"], {"crop": [0, 0, 12, 14], "rgb_equal": True, "amount_equal": True})
            self.assertEqual(committed["tools"], trial["trial_stats"]["tools"])
            self.assertEqual(Path(committed["image"]).read_bytes(), Path(trial["image"]).read_bytes())


if __name__ == "__main__":
    unittest.main()
