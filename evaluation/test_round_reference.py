import copy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import round_reference as rr


class RoundReferenceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.case = "round-p65-run-1"
        self.bookmark = self.case + "-one-stroke"
        self.poses = [[t, x, 130, .65 if x < 265 else 0, 90] for t, x in zip(
            [0, 62, 125, 188, 250, 312, 375, 438, 500, 538], [50, 75, 100, 125, 150, 175, 200, 225, 250, 265])]
        self.events = [dict(ms=0, received="Rebelle 8 Pro here")]

        def send(ms, kind, **values):
            self.events.append(dict(ms=ms, sent=dict(event_type=kind, **values)))

        def save(ms, name, **channels):
            send(ms, "SAVE", id=name, **{key: {"filename": value} for key, value in channels.items()})

        send(10, "NEW_ARTWORK", width=320, height=260, units="px", dpi=254, paper=rr.PAPER)
        send(20, "SET_PAPER", **rr.PAPER)
        save(30, "paper", rgba_canvas="preset-blank.png")
        send(40, "SET_RANDOM_SEED", seed=2026)
        send(50, "SET_BRUSH", tool="OIL_AND_ACRYLIC", preset="Bristle/Bristle Round",
             size_px=40, color=dict(r=66, g=93, b=98))
        save(60, "empty", rgba_canvas="blank.png", rgba="blank-layer.png", bump="blank-height.exr")
        for (t, x, y, p, r), kind in zip(self.poses, rr.POINTERS):
            send(70 + t, kind, pos=dict(x=x, y=y), pressure=p, rotation=r)
        save(620, "one-stroke", rgba_canvas="finished.png", rgba="layer-color.png", bump="paint-height.exr")
        send(630, "BOOKMARK", id=self.bookmark)
        self.events.append(dict(ms=640, received=json.dumps({"id": self.bookmark})))
        self.digests = {name: sha256(name.encode()).hexdigest()
                        for name in ["finished.png", "blank.png", "layer-color.png"]}
        self.capture = dict(
            case="round-p65", run="run-1", preset="Bristle/Bristle Round",
            identity=dict(edition_greeting="Rebelle 8 Pro here", version="8.4.1", build="8004001.2",
                          session_paper="EX00 White Simple.png", session_paper_sha256=rr.PAPER_SHA256),
            installed_asset=dict(name="Bristle Round", brush_id="AQUARELLE_PAINT_OIL",
                                 installed_sha256=rr.BRUSH_SHA256, loading=.85),
            blank_rgb={"blank.png": [255]*3, "preset-blank.png": [255]*3}, blank_alpha_positive=0,
            blank_height_nonzero=0, maximum_send_error_ms=0, actual_send_ms_from_press=[p[0] for p in self.poses],
            within_timing_tolerance=True, post_save_bookmark_confirmed=True, sha256=self.digests.copy())

    def store(self):
        payload = json.dumps(self.events).encode()
        (self.directory / "events.json").write_bytes(payload)
        self.capture["sha256"]["events.json"] = sha256(payload).hexdigest()
        (self.directory / "capture.json").write_text(json.dumps(self.capture))

    def validate(self, run=1):
        return rr.validate_reference(self.directory, 65, run, self.digests, self.poses)

    def test_factory_and_private_copy(self):
        self.store()
        self.assertEqual(self.validate()["preset_source"], "factory")
        self.events[5]["sent"]["preset"] = "/path/private-presets/" + self.case + "/Bristle Round.rebelle-brush.png"
        self.store()
        with self.assertRaisesRegex(ValueError, "factory-origin"):
            self.validate()
        self.capture["working_copy_initial_sha256"] = rr.BRUSH_SHA256
        self.store()
        evidence = self.validate()
        self.assertEqual(evidence["preset_source"], "registered-private-copy")
        self.assertEqual(evidence["events_sha256"], self.capture["sha256"]["events.json"])

    def test_exact_read_bytes_and_independent_run_label(self):
        self.store()
        with self.assertRaisesRegex(ValueError, "independent run"):
            self.validate(2)
        self.capture["run"] = "run-2"
        self.store()
        with self.assertRaisesRegex(ValueError, "completion bookmark"):
            self.validate(2)
        self.capture["run"] = "run-1"
        self.store()
        with (self.directory / "events.json").open("ab") as stream:
            stream.write(b" ")
        with self.assertRaisesRegex(ValueError, "digest"):
            self.validate()
        self.store()
        self.digests["finished.png"] = self.digests["blank.png"]
        with self.assertRaisesRegex(ValueError, "digest"):
            self.validate()

    def test_reject_misregistered_setup_blank_and_commands(self):
        cases = [(1, "dpi", 72), (2, "preset", "Default/Canvas"), (5, "color", dict(r=0, g=0, b=0)),
                 (8, "pressure", .64), (8, "event_type", "POINTER_PRESS"),
                 (17, "bump", {"filename": "blank-height.exr"})]
        original = copy.deepcopy(self.events)
        for index, field, value in cases:
            with self.subTest(field=field):
                self.events = copy.deepcopy(original)
                self.events[index]["sent"][field] = value
                self.store()
                with self.assertRaises(ValueError):
                    self.validate()
        self.events = original
        self.capture["blank_height_nonzero"] = 1
        self.store()
        with self.assertRaisesRegex(ValueError, "zero alpha and height"):
            self.validate()

    def test_independent_timing_and_receipt(self):
        self.events[8]["ms"] += 20
        self.capture["actual_send_ms_from_press"][1] += 20
        self.capture["maximum_send_error_ms"] = 20
        self.store()
        self.assertEqual(self.validate()["maximum_send_error_ms"], 20)
        self.events[8]["ms"] += .01
        self.store()
        with self.assertRaisesRegex(ValueError, "timing"):
            self.validate()
        self.events[8]["ms"] -= 20.01
        self.store()
        with self.assertRaisesRegex(ValueError, "timing receipt"):
            self.validate()


if __name__ == "__main__":
    unittest.main()
