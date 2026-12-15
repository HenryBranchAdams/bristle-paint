"""A brush mark made in Python is an ordinary, editable journal event."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from paint import create, resume


class StudioTest(unittest.TestCase):
    def test_unnamed_fork_preserves_load_and_clock_and_discards_its_own_journal(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "original.sqlite"
            with create(path, 176, 64, brushes={"flat": 24}) as p:
                start = p.stroke((12, 18), (74, 28), color="#455a92")
                p.render(path.with_name("before.png"))
                with p.fork() as study:
                    scratch = study._session.path
                    self.assertTrue(scratch.exists())
                    study.stroke((83, 28), (151, 25))
                    study.render(path.with_name("continued.png"))
                    study.dry()
                self.assertFalse(scratch.exists())
                self.assertEqual(p.revision, start)
                p.stroke((83, 28), (151, 25))
                p.render(path.with_name("actual.png"))
                self.assertEqual(path.with_name("actual.png").read_bytes(), path.with_name("continued.png").read_bytes())
                with self.assertRaisesRegex(RuntimeError, "abandon"):
                    with p.fork(at=start) as study:
                        scratch = study._session.path
                        study.render(path.with_name("again.png"))
                        raise RuntimeError("abandon")
                self.assertFalse(scratch.exists())
                self.assertEqual(path.with_name("before.png").read_bytes(), path.with_name("again.png").read_bytes())

    def test_one_pull_can_roll_from_face_to_edge(self):
        from bristle_paint.painting import open_painting

        for brush in ("flat", "knife"):
            with self.subTest(brush=brush), TemporaryDirectory() as folder:
                path = Path(folder) / "roll.sqlite"
                with create(path, 340, 64, paper="#252f37", brushes={"flat": 32, "knife": (32, "knife")}) as p:
                    for turn, lean in (((), 0), (0, [.1]), ([0, 181], 0), (0, [0, True])):
                        with self.assertRaises(ValueError):
                            p.stroke((24, 32), (316, 32), brush=brush, color="#ff0000", turn=turn, lean=lean)
                    self.assertEqual(p.revision, 0)
                    p.stroke((24, 32), (316, 32), brush=brush, color="#f4d993", ms=600,
                             pressure=.88, turn=(0, 45, 90), lean=(-.1, 0, 0, .1))
                    self.assertEqual(p.revision, 2)
                    p.render(path.with_suffix(".png"))
                stroke = open_painting(path).actions[-1]
                self.assertNotIn("path", stroke)
                self.assertEqual([q[0] for q in stroke["points"]], [0, 200, 300, 400, 600])
                self.assertEqual([q[4] for q in stroke["points"]], [90, 120, 135, 150, 180])
                self.assertEqual([q[5] for q in stroke["points"]], [-.1, 0, 0, 0, .1])
                with resume(path) as p:
                    p.render(path.with_name("reopened.png"))
                self.assertEqual(path.with_suffix(".png").read_bytes(), path.with_name("reopened.png").read_bytes())
                with Image.open(path.with_suffix(".png")) as image:
                    broad, narrow = [sum(image.getpixel((x, y))[0] > 100 for y in range(64)) for x in (50, 298)]
                    self.assertGreater(narrow, 0)
                    self.assertGreater(broad, 2 * narrow)

    def test_wet_tools_carry_color_across_a_restart(self):
        for head in ("sponge", "knife", "card"):
            with self.subTest(head=head), TemporaryDirectory() as folder:
                root = Path(folder)
                journal = root / "wash.sqlite"
                tool = (26, head)
                with self.assertRaisesRegex(ValueError, "alongside"), create(journal, 156, 70, brushes={"edge": tool}):
                    self.fail("a tool needs a brush in the kit")
                self.assertFalse(journal.exists())
                with create(journal, 156, 70, brushes={"flat": 24, "edge": tool}) as p:
                    p.stroke((10, 32), (64, 32), brush="edge", color="#264e86", pressure=.86)
                    p.wipe("edge")
                    p.stroke((16, 32), (56, 32), brush="edge", pressure=.9, lean=1)
                    p.render(root / "wet.png")
                with resume(journal) as p:
                    with self.assertRaisesRegex(ValueError, "split load"):
                        p.stroke((88, 32), (140, 32), brush="edge", color=("#8e452a", "#478d67"))
                    self.assertEqual(p.stroke((88, 32), (140, 32), brush="edge", pressure=.9), 5)
                    p.render(root / "carried.png")
                with Image.open(root / "wet.png") as before, Image.open(root / "carried.png") as after:
                    receiver = (80, 15, 154, 49)
                    # Picked-up blue darkens previously bare cotton across the gap.
                    red = before.crop(receiver).getchannel("R").getextrema()[0]
                    self.assertLess(after.crop(receiver).getchannel("R").getextrema()[0], red - 10)
                with resume(journal) as p:
                    p.render(root / "replay.png")
                    self.assertEqual((root / "replay.png").read_bytes(), (root / "carried.png").read_bytes())
                    p.wipe("edge")
                    p.dry()
                    p.stroke((16, 32), (56, 32), brush="edge", pressure=.9, lean=1)
                    self.assertEqual(p._session.engine.wet_tool_inventory("edge")["load"], 0)

    def test_a_quick_edit_to_a_slow_copy_can_reopen_without_the_original(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "original.sqlite"
            edited = source.with_name("edited.sqlite")
            earlier = source.with_name("earlier.sqlite")
            preview = source.with_name("preview.sqlite")
            with patch("bristle_paint.painting.AUTO_CHECKPOINT_SECONDS", 0), create(source, 92, 64) as base:
                mark = base.stroke((8, 42), (72, 19), color="#325b75")
            with resume(source) as base:
                base.stroke((80, 22), (41, 44), color="#aa7357")
                middle = base.revision
                base.stroke((20, 5), (22, 55))
                # Opening a view between the parent's checkpoint and its head
                # must not count the tail of the existing journal as a new edit.
                with base.fork(preview, at=middle) as view:
                    view.render(preview.with_suffix(".png"))
                for target, at in ((edited, None), (earlier, mark)):
                    with base.fork(target, at=at) as branch:
                        branch.stroke((80, 22), (41, 44))
                        branch.render(target.with_suffix(".png"))
            self.assertFalse(preview.with_suffix(".sqlite.checkpoint").exists())
            source.rename(source.with_suffix(".away"))
            source.with_suffix(".sqlite.checkpoint").rename(source.with_suffix(".other"))
            for target in (edited, earlier):
                with patch("bristle_paint.painting.Session.apply_paint", side_effect=AssertionError("replayed")):
                    with resume(target) as branch:
                        branch.render(target.with_suffix(".again.png"))
                self.assertEqual(target.with_suffix(".png").read_bytes(),
                                 target.with_suffix(".again.png").read_bytes())
            self.assertNotEqual(edited.with_suffix(".png").read_bytes(), earlier.with_suffix(".png").read_bytes())

    def test_a_clean_pad_can_reveal_dry_paint_and_keep_it_on_replay(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "ice.sqlite"
            detail = path.with_suffix(".png")
            with create(path, 132, 68, brushes={"flat": 34, "tip": (4, "pad")}) as p:
                p.stroke((1, 34), (131, 34), color="#dfac5b", pressure=.8)
                p.dry()
                p.stroke((1, 34), (131, 34), color="#142743", pressure=.8)
                p.render(detail)
                before = detail.read_bytes()
                with self.assertRaisesRegex(ValueError, "pad"):
                    p.stroke((10, 34), (120, 34), brush="tip", color="#ffffff")
                self.assertEqual(p.stroke((10, 34), (120, 34), brush="tip", pressure=.95), 6)
                p.render(detail)
                lifted = detail.read_bytes()
                self.assertNotEqual(lifted, before)
                with Image.open(detail) as paint:
                    # The exposed center is warmer than the dark paint on either side.
                    red = paint.getchannel("R")
                    self.assertGreater(red.getpixel((54, 34)), max(red.getpixel((54, y)) for y in (28, 40)))
                self.assertEqual(p.wipe("tip"), 7)
                p.dry()
                p.render(detail)
                dry = detail.read_bytes()
                p.stroke((10, 28), (120, 28), brush="tip", pressure=1.)
                p.render(detail)
                self.assertEqual(detail.read_bytes(), dry)
            with resume(path) as p:
                with p.fork(path.with_name("six.sqlite"), at=6) as copy:
                    copy.render(detail)
                    self.assertEqual(detail.read_bytes(), lifted)
                    self.assertGreater(copy._session.engine.wet_tool_inventory("tip")["load"], 0)
                self.assertEqual(p._session.engine.wet_tool_inventory("tip")["load"], 0)
                self.assertEqual(p.wipe("flat"), 10)

    def test_an_empty_mop_uses_wet_paint_and_replays_the_same_stroke(self):
        from bristle_paint.painting import PRE_CURING_PLANE_ENGINE, PRE_MOP_ENGINE, open_painting, validate_saved_setup
        from bristle_paint.painting import studio_document

        with TemporaryDirectory() as folder:
            root = Path(folder)
            journal = root / "paint.sqlite"
            with create(journal, 112, 72, brushes={"flat": (28, "filbert-v1"), "soft": (26, "mop-v1")}) as panel:
                panel.stroke((2, 26), (110, 26), color="#113655", pressure=.65)
                panel.stroke((2, 46), (110, 46), color="#edd597", pressure=.65)
                panel.render(root / "edge.png")
                self.assertEqual(panel.stroke((6, 36), (104, 36), brush="soft", pressure=.42), 5)
                panel.render(root / "wet.png")
            wet = (root / "wet.png").read_bytes()
            self.assertNotEqual(wet, (root / "edge.png").read_bytes())
            # A later build must recognize journals written by this one. This
            # also catches an accidental change to the engine's source digest.
            with patch("bristle_paint.painting.ENGINE_ID", "future"), resume(journal) as reopened:
                reopened.render(root / "reopened.png")
            self.assertEqual((root / "reopened.png").read_bytes(), wet)
            document = open_painting(journal).document
            with self.assertRaisesRegex(ValueError, "surface pickup"):
                validate_saved_setup(document, PRE_CURING_PLANE_ENGINE)
            document = studio_document(dict(brushes=dict(flat=28, soft=26),
                                            brush_heads=dict(flat="filbert-v1", soft="mop-v1")), legacy=True)
            validate_saved_setup(document, PRE_CURING_PLANE_ENGINE)
            with self.assertRaisesRegex(ValueError, "mop-v1"):
                validate_saved_setup(document, PRE_MOP_ENGINE)
            with self.assertRaisesRegex(ValueError, "another kernel build 'unknown'"):
                validate_saved_setup(document, "unknown")

    def test_details_match_the_lit_panel_across_paint_and_canvas_edges(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with create(root / "panel.sqlite", 121, 73, brushes={"flat": 31}) as p:
                mark = p.stroke((-5, 4), (55, 63), (122, 43), color="#7c3621")
                p.render(root / "whole.png")
                detail = root / "detail.png"
                with Image.open(root / "whole.png") as whole:
                    for x, y, w, h in [(0, 0, 1, 1), (31, 39, 23, 19), (90, 13, 31, 60)]:
                        p.render(detail, crop=(x, y, w, h))
                        with Image.open(detail) as region:
                            self.assertEqual(region.size, (w, h))
                            self.assertEqual(region.tobytes(), whole.crop((x, y, x+w, y+h)).tobytes())
                previous = detail.read_bytes()
                for crop in [(-1, 0, 4, 4), (0, 0, 0, 1), (120, 0, 2, 1)]:
                    with self.assertRaisesRegex(ValueError, "crop"):
                        p.render(detail, crop=crop)
                self.assertEqual(detail.read_bytes(), previous)
                self.assertEqual(p.revision, mark)

    def test_turning_the_light_moves_its_shadows_and_leaves_the_journal_alone(self):
        from bristle_paint.engine import png

        with TemporaryDirectory() as folder:
            root = Path(folder)
            still = root / "print.png"
            with create(root / "panel.sqlite", 100, 64, brushes={"ridge": (18, "oil-flat-v4")}) as p:
                # Build enough relief to cast a shadow under the high studio light.
                for _ in range(3):
                    p.stroke((17, 56), (52, 9), (73, 48), color="#865337", pressure=.72, amount=1.)
                mark = p.revision
                p.render(still)
                before = still.read_bytes()
                engine = p._session.engine
                lamp = engine.current_light()
                # The oil light and its shadow both start at 225 degrees.
                turned = dict(lamp, azimuth_deg=45, cast_shadow=dict(lamp["cast_shadow"], azimuth_deg=45))
                expected = png(engine.pixels(light=turned))
                self.assertNotEqual(expected, before)
                self.assertNotEqual(expected, png(engine.pixels(light=dict(lamp, azimuth_deg=45))))
                p.render(still, light_turn=180)
                self.assertEqual(still.read_bytes(), expected)
                crop = (26, 6, 33, 44)
                p.render(still, crop=crop, light_turn=-180)
                self.assertEqual(still.read_bytes(), png(engine.pixels(crop, light=turned)))
                for bad in (361, -361, float("nan"), True):
                    with self.assertRaisesRegex(ValueError, "light_turn"):
                        p.render(still, light_turn=bad)
                p.render(still)
                self.assertEqual(still.read_bytes(), before)
                self.assertEqual(p.revision, mark)

    def test_from_blank_canvas_through_a_saved_revision(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "panel.sqlite"
            with create(path, 144, 86, brushes={"flat": 26}) as p:
                self.assertEqual(p.stroke((10, 65), (80, 43), (124, 60), color="#ac322b"), 2)
                p.render(root / "first.png")
                # Neither a fresh load nor a broken stroke should survive a failed gesture.
                with self.assertRaises(ValueError):
                    p.stroke((1, 4), (24, 10), brush="missing", color="#112233")
                self.assertEqual(p.stroke((112, 28), (50, 22), (33, 34), pressure=(.2, .72, .04)), 3)
                p.render(root / "second.png")
            self.assertNotEqual((root / "first.png").read_bytes(), (root / "second.png").read_bytes())
            with self.assertRaises(FileExistsError):
                with create(path, 98, 68):
                    self.fail("creating a new panel must not replace a painting")
            with resume(path) as p:
                self.assertEqual(p.revision, 3)
                p.render(root / "resumed.png")
                p.wait(65)
                p.stroke((18, 25), (78, 53), color="#995332", ms=216)
            self.assertEqual((root / "resumed.png").read_bytes(), (root / "second.png").read_bytes())
            with sqlite3.connect(path) as db:
                actions = [json.loads(row[0]) for row in db.execute("select action from events order by rev")]
            db.close()
            self.assertEqual([a["op"] for a in actions], ["load", "stroke", "stroke", "wait", "load", "stroke"])
            self.assertEqual(actions[-1]["points"][-1][0], 216)
            command = [sys.executable, str(Path(__file__).resolve().parents[1] / "paint.py")]
            for rev, file in ((2, "first"), (3, "second")):
                output = root / f"at-{rev}.png"
                subprocess.run([*command, "render", path, output, "--at", str(rev)], check=True, capture_output=True)
                self.assertEqual(output.read_bytes(), (root / f"{file}.png").read_bytes())

    def test_a_stale_brush_cannot_silently_paint_over_new_work(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "panel.sqlite"
            with create(path, 100, 60) as p, resume(path) as second:
                p.stroke((20, 32), (56, 18), color="#293c70")
                with self.assertRaisesRegex(ValueError, "revision"):
                    second.stroke((15, 41), (84, 27), color="#e35c2a")
            with resume(path) as reopened:
                self.assertEqual(reopened.revision, 2)

    def test_named_round_partial_charge_and_fork_after_reopening(self):
        with TemporaryDirectory() as folder, patch("bristle_paint.painting.AUTO_CHECKPOINT_SECONDS", 0):
            path = Path(folder) / "panel.sqlite"
            other = path.with_name("alternate.sqlite")
            with self.assertRaises(FileNotFoundError), resume(path):
                self.fail("resuming must not create a blank journal")
            self.assertFalse(path.exists())
            with create(path, 90, 60, brushes={"small": (8, "round-v2")}) as p:
                mark = p.stroke((5, 15), (81, 40), color="#337740", amount=.6, pressure=.52)
                p.render(path.with_name("first.png"))
                with self.assertRaisesRegex(ValueError, "color"):
                    p.stroke((3, 4), (40, 21), amount=.5)
                self.assertEqual(p.revision, mark)
                p.wait(65)
                p.fork(other, at=mark)
                with self.assertRaises(FileExistsError):
                    p.fork(other)
                with self.assertRaises(ValueError):
                    p.render(path)
            with self.assertRaisesRegex(ValueError, "closed"):
                p.render(path.with_name("late.png"))
            self.assertTrue(path.with_suffix(".sqlite.checkpoint").exists())
            with resume(other) as alternate:
                self.assertEqual(alternate.revision, mark)
                alternate.render(path.with_name("fork.png"))
                alternate.stroke((13, 28), (29, 48), color="#ac322b")
            self.assertEqual(path.with_name("first.png").read_bytes(), path.with_name("fork.png").read_bytes())
            with resume(path) as original:
                self.assertEqual(original.revision, mark + 1)
            with sqlite3.connect(other) as db:
                load = json.loads(db.execute("select action from events where rev=1").fetchone()[0])
                canvas = json.loads(db.execute("select config from meta").fetchone()[0])["canvas"]
            db.close()
            self.assertEqual((load["amount"], load["brush"]), (.6, "small"))
            self.assertEqual(canvas.get("pixels_per_unit", 1), 1)
            self.assertEqual(canvas["ground_map"]["mm_per_unit"], canvas["ground_map"]["pitch_mm"][0])

    def test_bad_inputs_leave_the_live_paint_in_place(self):
        with TemporaryDirectory() as folder:
            with create(Path(folder) / "panel.sqlite", 76, 48, brushes={"8": 8, "rag": (5, "pad")}) as p:
                p.stroke((6, 23), (69, 23), color="#e1a927")
                wet = p._session.engine
                with self.assertRaisesRegex(ValueError, "unknown brush '7'"):
                    p.stroke((12, 27), (67, 27), brush="7", color="#b15d45")
                with self.assertRaisesRegex(ValueError, "unknown brush 'tag'"):
                    p.wipe("tag")
                with self.assertRaisesRegex(ValueError, "two distinct points"):
                    p.glaze((4, 9), (4, 9), width=6, color="#333344")
                with self.assertRaisesRegex(ValueError, "width"):
                    p.glaze((3, 1), (12, 3), width=-2, color="#333344")
                with self.assertRaisesRegex(ValueError, "opacity"):
                    p.glaze((3, 1), (12, 3), width=8, color="#333344", opacity=1.2)
                with self.assertRaisesRegex(ValueError, "seconds"):
                    p.wait(-1)
                with self.assertRaisesRegex(ValueError, "pad"):
                    p.stroke((5, 8), (62, 7), brush="rag", color="#221100")
                with self.assertRaisesRegex(ValueError, "x"):
                    p.stroke((3, 8), (5000, 7), color=("#221100", "#332200"))
                self.assertIs(p._session.engine, wet)
                self.assertEqual(p.stroke((10, 23), (62, 23), brush="rag"), 3)

    def test_two_colors_ride_one_brush_and_replay_from_the_journal(self):
        from bristle_paint.painting import open_painting

        with TemporaryDirectory() as folder:
            path = Path(folder) / "ribbon.sqlite"
            with create(path, 130, 56, brushes={"flat": 24, "rag": (4, "pad")}) as p:
                red, blue = "#cc2616", "#104bbc"
                p.stroke((5, 27), (125, 27), color=(red, blue), pressure=.8, amount=.7)
                p.render(path.with_suffix(".png"))
                wet = p._session.engine
                self.assertEqual(wet.stats()["wiped"], 0)
                for brush, pair in [("flat", (red, "bad")), ("rag", (red, blue))]:
                    with self.assertRaises(ValueError):
                        p.stroke((15, 12), (100, 22), brush=brush, color=pair)
                self.assertIs(p._session.engine, wet)
                self.assertEqual(p.revision, 4)
            actions = open_painting(path).actions
            self.assertEqual([row["op"] for row in actions], ["wipe", "load", "load", "stroke"])
            self.assertEqual([row["amount"] for row in actions[1:3]], [.7, .7])
            with Image.open(path.with_suffix(".png")) as image:
                top = image.getpixel((60, 21))
                bottom = image.getpixel((60, 33))
                self.assertGreater(top[0], top[2] + 50)
                self.assertGreater(bottom[2], bottom[0] + 50)
            with resume(path) as restored:
                restored.render(path.with_name("restored.png"))
            self.assertEqual(path.with_suffix(".png").read_bytes(), path.with_name("restored.png").read_bytes())

    def test_a_rejected_stroke_rolls_back_the_fresh_load(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "panel.sqlite"
            with create(path, 100, 60) as p:
                p.stroke((10, 25), (80, 25), color="#1f433b")
                with self.assertRaises(ValueError):
                    p._session.append(dict(op="load", color="#fdfeff"),
                                      dict(op="stroke", brush="missing", points=[]))
                self.assertEqual(p.revision, 2)
                p.stroke((20, 40), (70, 40))
                p.render(path.with_name("live.png"))
            with resume(path) as restored:
                self.assertEqual(restored.revision, 3)
                restored.render(path.with_name("restored.png"))
            self.assertEqual(path.with_name("live.png").read_bytes(), path.with_name("restored.png").read_bytes())

    def test_repeating_a_stroke_in_a_stale_panel_is_not_a_retry(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "panel.sqlite"
            with create(path, 110, 84) as p, resume(path) as other:
                p.stroke((15, 38), (91, 25), color="#415597")
                p.wait(8)
                with self.assertRaisesRegex(ValueError, "revision"):
                    other.stroke((15, 38), (91, 25), color="#415597")
                self.assertEqual(other.revision, 0)

    def test_only_requested_receipts_store_brush_reports(self):
        from contextlib import closing
        from bristle_paint.painting import Session

        with TemporaryDirectory() as folder:
            path = Path(folder) / "panel.sqlite"
            with create(path, 110, 84) as p:
                p.stroke((15, 38), (91, 25), color="#415597")
                p.wait(8)
            with closing(Session(path)) as live:
                charge = dict(op="load", color="#cda554", id="ochre")
                first = live.handle(charge)
                actions = [dict(op="load", color="#c04c28"),
                           dict(op="stroke", points=[[0, 13, 58, .2, 0], [100, 99, 46, .5, 0]])]
                choice = live.handle(dict(op="preview-stroke", actions=actions))["keep"]
                kept = live.handle(choice)
                self.assertIn("brushes", first)
                self.assertIn("brushes", kept)
            with closing(Session(path)) as again:
                self.assertEqual(again.handle(charge), dict(first, repeated=True))
                self.assertEqual(again.handle(choice), dict(kept, repeated=True))
                receipts = [row[0] for row in again.db.execute("SELECT rev FROM events WHERE stats <> '{}' ORDER BY rev")]
                self.assertEqual(receipts, [4, 6])

    def test_paint_on_a_copy_without_replaying_the_parent(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "original.sqlite"
            duplicate = path.with_name("alternate.sqlite")
            with create(path, 120, 90, brushes={"drop": (12, "round-v2")}) as base:
                base.stroke((12, 48), (105, 26), color="#d87143")
                base.render(path.with_name("before.png"))
                with patch("bristle_paint.painting.Session.apply_paint", side_effect=AssertionError("replayed")), base.fork(duplicate) as alt:
                    alt.render(path.with_name("start.png"))
                self.assertEqual(path.with_name("before.png").read_bytes(), path.with_name("start.png").read_bytes())
                with base.fork(path.with_name("wet.sqlite")) as wet:
                    wet.stroke((93, 50), (43, 53))
                    wet.render(path.with_name("wet.png"))
                base.render(path.with_name("still.png"))
                self.assertEqual(base.revision, 2)
                self.assertEqual(path.with_name("before.png").read_bytes(), path.with_name("still.png").read_bytes())
                self.assertNotEqual(path.with_name("before.png").read_bytes(), path.with_name("wet.png").read_bytes())
            with resume(path.with_name("wet.sqlite")) as cold:
                cold.render(path.with_name("cold.png"))
                self.assertEqual(path.with_name("wet.png").read_bytes(), path.with_name("cold.png").read_bytes())

    def test_older_copy_uses_matching_history_even_when_advanced_before_opening(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "original.sqlite"
            with create(path, 140, 86) as p:
                mark = p.stroke((15, 38), (91, 25), color="#415597")
                p.render(path.with_name("mark.png"))
                study = p.fork(path.with_name("detail.sqlite"))
                p.stroke((40, 63), (80, 74), color="#a75534")
                with study as detail, p.fork(path.with_name("older.sqlite"), at=mark) as older:
                    for copy in (detail, older):
                        self.assertEqual(copy.revision, mark)
                        copy.render(path.with_name("copy.png"))
                        self.assertEqual(path.with_name("copy.png").read_bytes(), path.with_name("mark.png").read_bytes())

    def test_a_fork_can_use_an_earlier_checkpoint_only_through_its_verified_prefix(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "original.sqlite"
            with patch("bristle_paint.painting.AUTO_CHECKPOINT_SECONDS", 0), create(path, 96, 60) as base:
                mark = base.stroke((9, 15), (78, 29), color="#983d18")
                base.render(path.with_name("red.png"))
            with resume(path) as base:
                base.stroke((9, 46), (84, 35), color="#52648d")
                with patch("bristle_paint.painting.Session.apply_paint", side_effect=AssertionError("replayed prefix")):
                    with base.fork(path.with_name("prefix.sqlite"), at=mark) as copy:
                        copy.render(path.with_name("prefix.png"))
                self.assertEqual(path.with_name("prefix.png").read_bytes(), path.with_name("red.png").read_bytes())
                # An earlier checkpoint cannot stand in for the pristine canvas.
                with base.fork(path.with_name("blank.sqlite"), at=0) as blank:
                    self.assertEqual(blank.revision, 0)
                    blank.render(path.with_name("blank.png"))
                self.assertNotEqual(path.with_name("red.png").read_bytes(), path.with_name("blank.png").read_bytes())
                copy = base.fork(path.with_name("changed.sqlite"))
                with sqlite3.connect(path.with_name("changed.sqlite")) as db:
                    db.execute("UPDATE events SET action='{}' WHERE rev=1")
                db.close()
                with self.assertRaisesRegex(ValueError, "revision check"), copy:
                    self.fail("a matching last row cannot authorize a changed history")
