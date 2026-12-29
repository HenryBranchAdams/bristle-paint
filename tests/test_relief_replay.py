"""Check native tile registration and journal replay with the public command."""
from base64 import b64decode, b64encode
from hashlib import sha256
import json
from pathlib import Path
import shlex
import shutil
from contextlib import closing
import sqlite3
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile
import zlib


from fixtures.oil import legacy_study


ROOT = Path(__file__).resolve().parents[1]


def cli(*args: object, check: bool = True, commands: str | None = None,
        cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(ROOT / "paint.py"), *map(str, args)],
                          check=check, input=commands, text=True, capture_output=True, cwd=cwd)


def follow_hint(hint: str, *, cwd: Path | None = None) -> str:
    """Execute the actual suggestion, including the quoted launcher and paths."""
    command = shlex.split(hint)
    if command[:2] != [sys.executable, str(ROOT / "paint.py")]:
        raise AssertionError(f"expected the same Python and Bristle launcher, got {command[:2]}")
    return subprocess.run(command, check=True, text=True, capture_output=True, cwd=cwd).stdout


def fields(stream, manifest, frame):
    width, height = manifest["canvas_wh"]
    rgb, depth = bytearray(width * height * 3), bytearray(width * height * 4)
    for region, index in zip(manifest["regions"], frame["tiles"], strict=True):
        field = manifest["fields"][index]
        stream.seek(field["offset"])
        data = zlib.decompress(stream.read(field["size"]))
        assert sha256(data).hexdigest() == field["sha256"]
        x, y, w, h = region["vertices"]
        sx, sy, sw, sh = region["samples"]
        for row in range(y, y + h):
            dst = row * width + x
            src = (row - sy) * sw + x - sx
            rgb[dst * 3:(dst + w) * 3] = data[src * 3:(src + w) * 3]
            depth[dst * 4:(dst + w) * 4] = data[sw * sh * 3 + src * 4:sw * sh * 3 + (src + w) * 4]
    return rgb, depth


class ReliefReplay(unittest.TestCase):
    @unittest.skipUnless((shutil.which("bristle-relief") or shutil.which("fframes-cargo"))
                         and shutil.which("ffprobe"), "needs the optional renderer and FFprobe")
    def test_board_plan_and_cut_use_the_same_read_only_recording(self):
        from bristle_paint.painting import studio_document

        doc = studio_document(dict(canvas=dict(width=100, height=64), brushes=dict(fine=12)))
        doc["actions"] = [
            dict(op="load", brush="fine", color="#af7830", amount=.94),
            dict(op="stroke", brush="fine", points=[[0, 14, 19, .52, 67], [80, 85, 22, .86, 73]]),
            dict(op="wait", seconds=86400),
            dict(op="stroke", brush="fine", points=[[0, 14, 27, .52, 67], [80, 85, 35, .86, 73]]),
        ]
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study, take = folder / "oil.json", folder / "take"
            shots, video = folder / "shots.json", folder / "film.mp4"
            study.write_text(json.dumps(doc))
            cli("relief-replay", "capture", study, take, "--every-ms", 80, "--detail", 1, 2, 10)
            original = {file: file.read_bytes() for file in [study, *take.iterdir()]}
            sheet = folder / "board.png"
            board = json.loads(cli("relief-replay", "board", take, sheet, "--count", 8).stdout)
            self.assertEqual(board["revisions"], [0, 2, 3, 4])
            self.assertIn(b"sRGB", sheet.read_bytes())
            cuts = [dict(name="Lift", after=1, at=4, seconds=1.5, hold=.5, softbox=True,
                         crop=[10, 10, 50, 32], crop_to=[0, 0, 100, 64], light_to=[135, 30]),
                    dict(after=2, at=2, seconds=.5, tilt=10, tilt_to=0, groove_shadows=True)]
            shots.write_text(json.dumps(cuts))
            command = ["relief-replay", "edit", take, shots]
            settings = ["--cpu", "--cues", "--fps", 20, "--long-edge", 100]
            plan = json.loads(cli(*command, *settings).stdout)
            self.assertIsNone(plan["video"])
            self.assertEqual((plan["frames"], plan["size"]), (40, [100, 64]))
            first, last = plan["shots"]
            self.assertEqual((first["strokes"], first["without_motion"], first["skipped_endings"]), (2, 1, 0))
            self.assertEqual((last["frame"], last["frames"]), (30, 10))
            self.assertEqual(first["cues"][-1]["frames"], 10)
            self.assertEqual(last["cues"][0]["frame"], 30)
            self.assertEqual(last["cues"][0]["revision"], 2)
            preview = json.loads(cli(*command, *settings, "--shot", 2).stdout)
            self.assertEqual((preview["frames"], preview["size"]), (10, plan["size"]))
            self.assertEqual(preview["shots"][0]["cues"][0]["frame"], 0)
            film = json.loads(cli(*command, video, *settings).stdout)
            self.assertEqual(plan["shots"], film["shots"])
            decoded = subprocess.check_output([
                "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                "stream=nb_read_frames", "-of", "csv=p=0", video,
            ])
            self.assertEqual(int(decoded), 40)
            self.assertNotEqual(cli(*command, video, *settings, check=False).returncode, 0)
            for bad in ([], [dict(seconds=0)], [dict(seconds=1, ligth=[1, 2])],
                        [dict(seconds=2, after=4, at=2)], [dict(seconds=1, hold=1)], [dict(seconds=1, at=80)]):
                shots.write_text(json.dumps(bad))
                other = folder / "bad.mp4"
                self.assertNotEqual(cli(*command, other, *settings, check=False).returncode, 0)
                self.assertFalse(other.exists())
            self.assertEqual(original, {file: file.read_bytes() for file in [study, *take.iterdir()]})


    def test_brush_endings_keep_contact_without_repainting(self):
        from bristle_paint.engine import Engine, HAIR_FIELDS
        from bristle_paint.journal import Painting
        from bristle_paint.painting import studio_document
        from bristle_paint.relief_replay import capture

        doc = studio_document(dict(canvas=dict(width=84, height=56), brushes=dict(tip=14)))
        doc["actions"] = [
            dict(op="load", brush="tip", color="#254965", amount=.9),
            dict(op="stroke", brush="tip", points=[[0, 12, 32, .9, 75], [90, 68, 23, .9, 75]]),
            dict(op="stroke", brush="tip", points=[[0, 40, 38, .12, 40]]),
            dict(op="stroke", brush="tip", points=[[0, 12, 24, .8, 65], [70, 64, 25, 0, 65]]),
            dict(op="wait", seconds=10),
        ]
        expected = []
        with Engine(doc) as engine:
            for action in doc["actions"]:
                if action["op"] == "stroke":
                    contacts = []

                    def observe(_ms, contacts=contacts):
                        contacts[:] = engine.hair_states("tip")[HAIR_FIELDS.index("contact")::len(HAIR_FIELDS)]

                    engine.apply(action, observer=observe, interval_ms=30)
                    expected.append(contacts)
                else:
                    engine.apply(action)
        self.assertTrue(any(expected[0]))
        self.assertTrue(any(expected[1]) and not all(expected[1]))
        self.assertFalse(any(expected[2]))
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            state = Painting.from_study(doc).passage(0)
            for name, enabled in [("plain", False), ("artist", True)]:
                capture(doc, state, folder / name, None, 30, record_brush=enabled)
            plain, artist = [json.loads((folder / n / "manifest.json").read_bytes())["frames"]
                             for n in ("plain", "artist")]
            self.assertNotIn("brush", artist[0])
            self.assertNotIn("brush", artist[-1])
            ends = [f for f in artist if f["phase"] == "stroke-end"]
            self.assertEqual(len(ends), 3)
            for final, contacts in zip(ends, expected, strict=True):
                pose = final["brush"]
                self.assertEqual([h[4] for h in pose["hairs"]], contacts)
                self.assertEqual(len(pose["hair_paint"]), len(contacts))
            self.assertEqual([{k: v for k, v in f.items() if k != "brush"} for f in ends],
                             [f for f in plain if f["phase"] == "stroke-end"])

    def test_restoring_legacy_ground_is_independent_of_the_oil_lamp(self):
        from bristle_paint.engine import Engine, default_surface_light, window_light
        from bristle_paint.painting import studio_document
        from bristle_paint.replay_ground import legacy_scan, restored_ground
        from bristle_paint.measurement import f32le

        doc = studio_document(None)
        rect = (4, 5, 12, 9)
        with Engine(doc) as current:
            expected = f32le(current.surface("ground_um", rect))
        doc["canvas"]["ground_map"]["height_um_f32le"] = legacy_scan()
        for lamp in (default_surface_light(oil=True), window_light()):
            with self.subTest(lamp=lamp["model"]), Engine(doc | {"canvas": dict(doc["canvas"], light=lamp)}) as old:
                self.assertEqual(restored_ground(old, rect), expected)
                self.assertEqual(old.current_light()["model"], lamp["model"])

    def test_edit_selects_a_renderer_that_understands_disabled_shot_options(self):
        from argparse import Namespace
        from bristle_paint import relief_replay

        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "fields.bin").touch()
            (folder / "manifest.json").write_text("{}")
            shots = folder / "shots.json"
            args = Namespace(op="relief-replay", relief_op="edit", source=folder, output=None,
                             shots=shots, cpu=True)
            for name, feature in (("artist_view", "artist-studio-v2"), ("left_handed", "artist-studio-v2"),
                                  ("motion_blur", "brush-motion-blur-v1")):
                shots.write_text(json.dumps([{"seconds": 1, name: False}]))
                with self.subTest(option=name), patch.object(relief_replay, "renderer_command",
                                                             return_value=(["renderer"], None)) as command, \
                        patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
                    relief_replay.render(args)
                    self.assertIn(feature, command.call_args.kwargs["features"])



    @unittest.skipUnless(shutil.which("bristle-relief"), "needs the optional renderer")
    def test_artist_view_uses_saved_guides_and_preserves_the_journal(self):
        from bristle_paint import create

        with TemporaryDirectory() as temp:
            folder = Path(temp)
            journal, take = folder / "oil.sqlite", folder / "take"
            with create(journal, 96, 64, brushes={"tip": (14, "filbert-v1")}) as panel:
                panel.stroke((9, 39), (77, 13), color="#324771", pressure=.75, ms=80)
                panel.stroke((83, 46), (46, 47), pressure=.24, ms=40)
            original = journal.read_bytes()
            command = ["relief-replay", "capture", journal, take, "--record-brush"]
            cli(*command)
            manifest = json.loads((take / "manifest.json").read_bytes())
            self.assertTrue(manifest["brush_track"])
            self.assertEqual((manifest["interval_ms"], manifest["brush_samples"]), (12, 12))
            still = folder / "still.png"
            options = ["--artist-view", "--left-handed", "--cpu", "--long-edge", 112]
            one = json.loads(cli("relief-replay", "still", journal, still, *options).stdout)
            self.assertEqual(one["environment_model"], "artist-studio-v2")
            self.assertTrue(one["left_handed"])
            self.assertEqual(one["brush_recording"]["individual_paint_poses"], 1)
            self.assertEqual(still.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

            def plan(blur):
                shots = folder / "shots.json"
                shots.write_text(json.dumps([dict(seconds=1.5, artist_view=True, left_handed=True, motion_blur=blur)]))
                return json.loads(cli("relief-replay", "edit", take, shots, "--cpu", "--fps", 24,
                                      "--cues", "--long-edge", 112).stdout)["shots"][0]

            plain, blurred = plan(False), plan(True)
            self.assertEqual(plain["frames"], 36)
            self.assertEqual(plain["cues"], blurred["cues"])
            self.assertFalse(plain["motion_blur"])
            self.assertTrue(blurred["motion_blur"])
            self.assertGreater(plain["brush_recording"]["guided_poses"], 2)
            self.assertEqual(journal.read_bytes(), original)
            self.assertFalse(list(folder.glob(".bristle-relief-*")))



    def test_detail_only_changes_sampling_within_selected_passages(self):
        from bristle_paint.painting import studio_document

        doc = studio_document(dict(canvas=dict(width=100, height=64), brushes=dict(fine=12),
                                   wet_rework=dict(pickup_layers="surface", drying_clock="oil")))
        doc["actions"] = [dict(op="load", brush="fine", color="#af7830", amount=.94)]
        for y in (19, 26, 30):
            doc["actions"].append(dict(op="stroke", brush="fine",
                                       points=[[0, 14, y, .56, 67], [80, 85, y + 2, .86, 73]]))
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study = folder / "oil.json"
            study.write_text(json.dumps(doc))

            def record(name, interval, *options):
                cli("relief-replay", "capture", study, folder / name, "--every-ms", interval, *options)
                manifest = json.loads((folder / name / "manifest.json").read_text())
                return [(frame["revision"], frame["phase"], frame["native_ms"],
                         [manifest["fields"][i]["sha256"] for i in frame["tiles"] + frame["roughness_tiles"]])
                        for frame in manifest["frames"]]

            coarse = record("normal", 80)
            fine = record("fine", 10)
            mix = record("directed", 80, "--detail", 1, 2, 10, "--detail", 3, 4, 10)
            self.assertEqual([f for f in mix if f[1] != "stroke"], coarse)
            self.assertEqual(mix, [f for f in fine if f[0] != 3 or f[1] != "stroke"])
            self.assertEqual(sum(f[1] == "stroke" for f in mix), 14)
            for bad in [(2, 2, 5), (3, 5, 5), (2, 3, "nan"), (1, 4, 10, "--detail", 2, 3, 5)]:
                result = cli("relief-replay", "capture", study, folder / "bad", "--detail", *bad, check=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((folder / "bad").exists())

    def test_oil_capture_records_age_even_when_geometry_is_unchanged(self):
        from math import sqrt
        from bristle_paint.engine import Engine
        from bristle_paint.journal import Painting
        from bristle_paint.painting import studio_document
        from bristle_paint.relief_replay import capture
        from bristle_paint.texture_replay import action_duration, observe_actions

        doc = studio_document(dict(canvas=dict(width=346, height=104), brushes=dict(fine=21),
                                   wet_rework=dict(pickup_layers="surface", drying_clock="oil")))
        doc["actions"] = [
            dict(op="glaze", region=[11, 17, 162, 46], thickness_um=20, opacity=.1, color="#5d3044"),
            dict(op="wait", seconds=60),
            dict(op="load", brush="fine", color="#fff0c7", amount=.94),
            dict(op="stroke", brush="fine", points=[[0, 234, 32, .56, 67], [237, 327, 61, .86, 73]]),
            dict(op="wait", seconds=300),
            dict(op="wait", seconds=7 * 86400),
        ]
        history = Painting.from_study(doc).passage(0)
        expected = []
        with Engine(doc) as brush:
            def sample(*_args, changed_only=False):
                plane = bytes(int(255 * sqrt(alpha) + .5) for alpha in brush.surface("roughness"))
                if not changed_only or plane != expected[-1]:
                    expected.append(plane)

            observe_actions(brush, [(a, action_duration(a)) for a in doc["actions"]], 0, 65, sample)
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            try:
                import zstandard
            except ImportError:
                codecs = ["zlib"]
            else:
                codecs = ["zlib", "zstd-shuffle"]
            for codec in codecs:
                target = folder / codec
                capture(doc, history, target, None, 65, codec=codec)
                manifest = json.loads((target / "manifest.json").read_bytes())
                self.assertEqual(manifest["format"], "bristle-native-tile-replay/3")
                self.assertEqual(manifest["codec"], codec)
                frames = manifest["frames"]
                self.assertEqual(frames[1]["tiles"], frames[2]["tiles"])
                self.assertNotEqual(frames[1]["roughness_tiles"], frames[2]["roughness_tiles"])
                packed = (target / "fields.bin").read_bytes()
                for frame, plane in zip(frames, expected, strict=True):
                    self.assertEqual(frame["roughness_sha256"], sha256(plane).hexdigest())
                    for reg, index in zip(manifest["regions"], frame["roughness_tiles"], strict=True):
                        field = manifest["fields"][index]
                        data = packed[field["offset"]:field["offset"] + field["size"]]
                        decoded = zlib.decompress(data) if codec == "zlib" else zstandard.ZstdDecompressor().decompress(data)
                        x, y, w, h = reg["samples"]
                        self.assertEqual(decoded, b"".join(plane[row*346+x:row*346+x+w] for row in range(y, y+h)))
                if not shutil.which("bristle-relief"):
                    continue
                for index in (1, 2):
                    result = cli("relief-replay", "still", target, target / f"{index}.png",
                                 "--cpu", "--sample", index, "--light", 20, 82)
                    self.assertTrue(json.loads(result.stdout)["recorded_roughness"])
                    if codec != "zlib":
                        self.assertEqual((target / f"{index}.png").read_bytes(),
                                         (folder / "zlib" / f"{index}.png").read_bytes())
                self.assertNotEqual((target / "1.png").read_bytes(), (target / "2.png").read_bytes())
                manifest["fields"][frames[2]["roughness_tiles"][0]]["sha256"] = "0" * 64
                (target / "manifest.json").write_text(json.dumps(manifest))
                rejected = cli("relief-replay", "still", target, target / "bad.png",
                               "--cpu", "--sample", 2, check=False)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertIn("size or hash check", rejected.stderr)

    def test_sparse_capture_matches_full_reads_at_every_sample(self):
        from bristle_paint.engine import Engine
        from bristle_paint.journal import Painting
        from bristle_paint.native_surface import paste
        from bristle_paint.relief_replay import capture
        from fixtures.wire_sample import study

        doc = study()
        doc["canvas"].update(width=320, height=300)
        doc["canvas"]["ground_map"]["pitch_mm"] = [2, 2]
        doc["actions"].extend([
            dict(op="wait", seconds=.25),
            dict(op="glaze", region=[170, 84, 1, 12], thickness_um=8, opacity=.3, color="#903343"),
            dict(op="stroke", points=[[0, 94, 85, .72, 90], [80, 136, 85, .8, 90]]),
            dict(op="stroke", points=[[0, 4, 4, 0, 0], [45, 8, 5, 0, 0]]),
        ])
        # This offset view straddles both tile seams and clips a moving brush.
        crop = (10, 12, 238, 191)
        for case in ("brush", "slump", "leveling"):
            if case == "slump":
                doc["wet_rework"]["peak_slump_um"] = 5
            if case == "leveling":
                doc["wet_rework"].pop("peak_slump_um")
                doc["leveling"] = dict(capillary_rate=.003, yield_threshold=0)
            with self.subTest(case=case), TemporaryDirectory() as folder:
                actual, expected = Path(folder) / "actual", Path(folder) / "expected"
                history = Painting.from_study(doc).passage(1)
                with patch.object(Engine, "consume_surface_tiles", return_value=(0, None, True)):
                    capture(doc, history, expected, crop, 42)
                with patch("bristle_paint.relief_replay.paste", wraps=paste) as copies:
                    capture(doc, history, actual, crop, 42)
                if case == "brush":
                    self.assertGreater(copies.call_count, 0)
                for name in ("manifest.json", "fields.bin"):
                    self.assertEqual(sha256((actual / name).read_bytes()).digest(),
                                     sha256((expected / name).read_bytes()).digest())

    def test_height_range_keeps_binary_extrema_and_rejects_interior_nan(self):
        from bristle_paint.engine import Engine, height_range

        with Engine(dict(format="bristle-paint/2", canvas=dict(width=24, height=24))):
            for value in (0., float("nan"), float("inf"), -float("inf")):
                frame = struct.pack("<5f", 1.5, -3., value, -0., 1.)
                expected = (-3., 1.5) if value == 0 else None
                self.assertEqual(height_range(frame), expected)
                self.assertEqual(height_range(memoryview(frame)), expected)

    def test_installed_renderer_runs_without_a_source_checkout(self):
        from argparse import Namespace
        from bristle_paint import relief_replay

        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "fields.bin").touch()
            (folder / "manifest.json").write_text("{}")
            args = Namespace(op="relief-replay", source=folder, output=folder / "out.png",
                             cpu=True, finish=None, profile=None, softbox=False)
            with patch.object(relief_replay, "ADAPTER", folder / "missing"):
                # A wheel has no Rust crate, even if Cargo is on PATH.
                with patch.object(shutil, "which", side_effect={"cargo": "/bin/cargo"}.get):
                    with self.assertRaisesRegex(RuntimeError, "Install bristle-relief"):
                        relief_replay.renderer_command(True, "profile")
                # Run a real child process so a nonexistent working directory fails.
                probe = "import json, sys; assert json.load(sys.stdin)['source'] == sys.argv[1]"
                command = [sys.executable, "-c", probe, str(folder.resolve())]
                with patch.object(relief_replay, "renderer_command", return_value=(command, None)):
                    relief_replay.render(args)

    def test_older_installed_renderer_cannot_claim_the_new_default(self):
        # The installed v1 binary reports the same wire protocol and its original feature.
        from bristle_paint.relief_replay import ADAPTER, renderer_command
        paths = {"bristle-relief": "/bin/example-renderer", "cargo": "/bin/example-cargo"}

        def probe(command, **_):
            text = "bristle-relief-cli/2" if command[-1] == "--protocol-version" else "fresh-oil-restoration-v1"
            return subprocess.CompletedProcess(command, 0, stdout=text)

        with patch("bristle_paint.relief_replay.shutil.which", side_effect=paths.get), patch("bristle_paint.relief_replay.subprocess.run", side_effect=probe):
            self.assertEqual(renderer_command(True, "fresh-oil-v1"), ([paths["bristle-relief"]], None))
            for feature in ("studio-meter-v1", "studio-softbox-v1", "camera-travel-v1", "painting-timing-v3",
                            "oil-roughness-v1", "zstd-shuffle-v1", "frame-cues-v1", "groove-shadows-v1"):
                command, cwd = renderer_command(True, "fresh-oil-v1", features={feature})
                self.assertEqual((command[0], cwd), (paths["cargo"], ADAPTER))
            paths["fframes-cargo"] = "/bin/wrapper"
            self.assertEqual(renderer_command(True, "fresh-oil-v1"), ([paths["bristle-relief"]], None))
            command, cwd = renderer_command(True, "fresh-oil-v2")
            self.assertEqual(cwd, ADAPTER)
            self.assertEqual(command[0], paths.pop("fframes-cargo"))
            self.assertEqual(command[command.index("--bin") + 1], "bristle-relief")
            del paths["cargo"]
            with self.assertRaisesRegex(RuntimeError, "Rebuild the installed"):
                renderer_command(True, "fresh-oil-v2")

    def test_opt_in_zstd_capture_keeps_canonical_fields(self):
        try:
            import zstandard
        except ImportError:
            self.skipTest("optional zstandard package unavailable")
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            study = folder / "study.json"
            fixture = legacy_study()
            fixture["actions"] = fixture["actions"][:2]
            fixture["canvas"]["light"] = dict(azimuth_deg=132, elevation_deg=23, ambient=.6)
            study.write_text(json.dumps(fixture))
            folders = [folder / "v1", folder / "v2"]
            for archive, codec in zip(folders, ("zlib", "zstd-shuffle"), strict=True):
                cli("relief-replay", "capture", study, archive, "--crop", 85, 117, 5, 5, "--codec", codec)
            records = [json.loads((archive / "manifest.json").read_bytes()) for archive in folders]
            self.assertEqual([row["format"] for row in records],
                             ["bristle-native-tile-replay/1", "bristle-native-tile-replay/2"])
            self.assertEqual(records[0]["frames"], records[1]["frames"])
            self.assertEqual([row["light_direction"] for row in records], [[132, 23], [132, 23]])
            streams = [(archive / "fields.bin").read_bytes() for archive in folders]
            pairs = zip(records[0]["fields"], records[1]["fields"], strict=True)
            sizes = {}
            for frame in records[0]["frames"]:
                for reg, index in zip(records[0]["regions"], frame["tiles"], strict=True):
                    sizes[index] = reg["samples"][2] * reg["samples"][3]
            cases = [(old, new, sizes[i] * 3) for i, (old, new) in enumerate(pairs)]
            for key in ("ground_f32le", "restored_ground_f32le"):
                if key in records[0]:
                    cases.append((records[0][key], records[1][key], 0))
            for old, new, split in cases:
                self.assertEqual(old["sha256"], new["sha256"])
                raw = zlib.decompress(streams[0][old["offset"]:old["offset"]+old["size"]])
                data = zstandard.ZstdDecompressor().decompress(
                    streams[1][new["offset"]:new["offset"]+new["size"]], max_output_size=len(raw))
                count = (len(data)-split)//4
                unshuffled = bytearray(len(data)-split)
                for lane in range(4):
                    unshuffled[lane::4] = data[split+lane*count:split+(lane+1)*count]
                self.assertEqual(raw, data[:split] + unshuffled)

            renderer = shutil.which("bristle-relief")
            if renderer:
                def still(archive, output, *, check=True):
                    return cli("relief-replay", "still", archive, output,
                               "--cpu", "--profile", "neutral-v1", check=check)

                for i, archive in enumerate(folders):
                    still(archive, folder / f"{i}.png")
                self.assertEqual((folder/"0.png").read_bytes(), (folder/"1.png").read_bytes())
                field = records[1]["fields"][records[1]["frames"][-1]["tiles"][0]]
                original_hash = field["sha256"]
                field["sha256"] = "0" * 64
                (folders[1] / "manifest.json").write_text(json.dumps(records[1]))
                rejected = still(folders[1], folder/"bad.png", check=False)
                self.assertNotEqual(rejected.returncode, 0)
                self.assertIn("size or hash check", rejected.stderr)
                field["sha256"] = original_hash
                store = folders[1] / "fields.bin"
                for replacement, message in [
                    (zstandard.compress(b"x" * 5000), "size or hash check"),
                    (streams[1][field["offset"]:field["offset"]+field["size"]] +
                     zstandard.compress(b"extra frame"), "expected one Zstandard frame"),
                ]:
                    field.update(offset=len(streams[1]), size=len(replacement))
                    store.write_bytes(streams[1] + replacement)
                    (folders[1] / "manifest.json").write_text(json.dumps(records[1]))
                    rejected = still(folders[1], folder/"bad.png", check=False)
                    self.assertNotEqual(rejected.returncode, 0)
                    self.assertIn(message, rejected.stderr)

    def test_legacy_repair_uses_the_whole_scan_before_cropping(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            old = legacy_study()
            old["actions"] = []
            study = folder / "study.json"
            study.write_text(json.dumps(old))
            options = ["--crop", 85, 117, 5, 5]
            capture = folder / "known"
            cli("relief-replay", "capture", study, capture, *options)
            manifest = json.loads((capture / "manifest.json").read_bytes())
            self.assertEqual(manifest["ground_f32le"]["sha256"], manifest["frames"][0]["surface_sha256"])
            replacement = manifest["restored_ground_f32le"]["sha256"]
            self.assertNotEqual(replacement, manifest["ground_f32le"]["sha256"])
            bundle = folder / "oil.zip"
            cli("texture-replay", study, bundle, *options)
            with ZipFile(bundle) as archive:
                self.assertEqual(json.loads(archive.read("manifest.json"))["restored_ground_sha256"], replacement)

            # A different canvas shares this entire crop, halo and physical scale.
            scan = old["canvas"]["ground_map"]
            data = bytearray(b64decode(scan["height_um_f32le"]))
            struct.pack_into("<f", data, 0, 42.125)
            scan["height_um_f32le"] = b64encode(data).decode()
            study.write_text(json.dumps(old))
            other = folder / "different"
            cli("relief-replay", "capture", study, other, *options)
            ambiguous = json.loads((other / "manifest.json").read_bytes())
            self.assertEqual(ambiguous["ground_f32le"], manifest["ground_f32le"])
            self.assertNotIn("restored_ground_f32le", ambiguous)

    @unittest.skipUnless((shutil.which("bristle-relief") or shutil.which("fframes-cargo"))
                         and shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "needs an installed relief renderer, FFmpeg and FFprobe")
    def test_render_revisions_timing_and_color_round_trip(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            size = 32
            color = bytes([32, 96, 192]) * (size * size)
            field = color + bytes(4 * size * size)
            packed = zlib.compress(field)
            rect = [0, 0, size, size]
            states = [(10, "start", 0), (12, "stroke-start", 0), (12, "stroke", 40), (12, "stroke-end", 100),
                      (13, "wait-end", 840100), (15, "stroke-end", 840100)]
            manifest: dict[str, object] = dict(format="bristle-native-tile-replay/1", canvas_wh=[size, size],
                            revision=16, strokes=2, pitch_um=50, datum_um=0, min_um=0, max_um=0,
                            regions=[dict(vertices=rect, samples=rect)],
                            fields=[dict(offset=0, size=len(packed), sha256=sha256(field).hexdigest())],
                            frames=[dict(revision=r, phase=p, native_ms=t, tiles=[0]) for r, p, t in states])
            (folder / "manifest.json").write_text(json.dumps(manifest))
            (folder / "fields.bin").write_bytes(packed)
            still, video = folder / "still.png", folder / "replay.mp4"
            common = ["--cpu", "--profile", "neutral-v1"]
            photo = json.loads(cli("relief-replay", "still", folder, still, "--at", 16, *common).stdout)
            self.assertEqual((photo["requested_revision"], photo["revision"], photo["sample"]), (16, 15, 5))
            self.assertIn(b"sRGB", still.read_bytes())
            report = json.loads(cli("relief-replay", "render", folder, video, "--after", 11, "--at", 16,
                                    "--speed", 1, "--fps", 20, "--hold", .1, *common).stdout)
            self.assertEqual((report["samples"], report["stroke_endings"], report["shortened_waits"]), (6, 2, 1))
            # Initial state, mid-stroke, release, dry state, two frames of final paint.
            self.assertEqual(report["coalesced_contacts"], 1)
            self.assertEqual(report["frames"], 6)
            stream = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                "stream=color_space,color_primaries,color_transfer,color_range,nb_read_frames", "-of", "json", video,
            ]))["streams"][0]
            self.assertEqual(stream, dict(color_space="bt709", color_primaries="bt709", color_range="tv",
                                          color_transfer="iec61966-2-1", nb_read_frames="6"))
            container = video.read_bytes()
            offset = container.index(b"colrnclx") + 8
            self.assertEqual(struct.unpack_from(">HHHB", container, offset), (1, 13, 1, 0))
            avc = subprocess.check_output(["ffmpeg", "-v", "error", "-i", video, "-c:v", "copy", "-f", "h264", "-"])
            transfer = subprocess.check_output([
                "ffprobe", "-v", "error", "-f", "h264", "-show_entries", "stream=color_transfer",
                "-of", "default=nw=1:nk=1", "-",
            ], input=avc)
            self.assertEqual(transfer.strip(), b"iec61966-2-1")

            # A flat free surface with primer on the left and a deep paint deposit on
            # the right. Both halves have exactly the same color, height and normal.
            def fresh_sides(name, *angles, source=folder):
                path = source / name
                receipt = json.loads(cli("relief-replay", "still", source, path, "--cpu", *angles).stdout)
                pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-pix_fmt",
                                                  "rgb24", "-f", "rawvideo", "-"])
                centers = [(size // 2 * size + x) * 3 for x in (size // 4, size * 3 // 4)]
                return receipt, [pixels[i:i + 3] for i in centers]

            fallback, sides = fresh_sides("ambiguous.png", "--light", 0, 85)
            self.assertEqual(fallback["appearance"]["id"], "studio-v2")
            self.assertEqual(fallback["finish"], "fresh-oil-v2")
            self.assertIsNone(fallback["ground_f32le_sha256"])
            self.assertEqual(sides[0], sides[1])
            shaded, _ = fresh_sides("level.png", "--light", 0, 85, "--groove-shadows")
            self.assertTrue(shaded["groove_shadows"])
            self.assertEqual((folder / "level.png").read_bytes(), (folder / "ambiguous.png").read_bytes())

            # A vintage capture might contain a real raised mark with no separate ground.
            ridge = folder / "unregistered-ridge"
            ridge.mkdir()
            # Include a narrow channel between ridges, with a flat floor at x=24.
            depth = [80. if x in (22, 26) else max(0., 80. - 12. * abs(x - 12)) for x in range(size)] * size
            relief = color + struct.pack(f"<{len(depth)}f", *depth)
            blob = zlib.compress(relief)
            (ridge / "fields.bin").write_bytes(blob)
            (ridge / "manifest.json").write_text(json.dumps(dict(manifest, max_um=80., fields=[
                dict(offset=0, size=len(blob), sha256=sha256(relief).hexdigest())])))
            _, (slope, floor) = fresh_sides("new.png", source=ridge)
            _, (same_slope, shadow) = fresh_sides("shadows.png", "--groove-shadows", source=ridge)
            self.assertEqual(slope, same_slope)
            self.assertLess(shadow[2], floor[2])
            fresh_sides("previous.png", "--finish", "fresh-oil-v1", source=ridge)
            fresh_sides("flat.png", "--flat", source=ridge)
            self.assertEqual((ridge / "new.png").read_bytes(), (ridge / "previous.png").read_bytes())
            self.assertNotEqual((ridge / "new.png").read_bytes(), (ridge / "flat.png").read_bytes())
            for flags in (("--flat",), ("--profile", "neutral-v1")):
                bad = cli("relief-replay", "still", ridge, ridge / "bad.png", "--cpu",
                          "--groove-shadows", *flags, check=False)
                self.assertIn("--groove-shadows needs lit relief", bad.stderr)

            ground = struct.pack("<" + "f" * size, *([0.] * (size // 2) + [-100.] * (size // 2))) * size
            ground_bytes = zlib.compress(ground)
            manifest["ground_f32le"] = dict(offset=len(packed), size=len(ground_bytes), sha256=sha256(ground).hexdigest())
            (folder / "fields.bin").write_bytes(packed + ground_bytes)
            (folder / "manifest.json").write_text(json.dumps(manifest))
            registered, sides = fresh_sides("fresh.png", "--light", 0, 85)
            self.assertEqual(registered["ground_f32le_sha256"], sha256(ground).hexdigest())
            self.assertNotEqual(sides[0], sides[1])
            neutral = json.loads(cli("relief-replay", "still", folder, folder / "fresh-neutral.png",
                                     "--finish", "fresh-oil-v1", *common).stdout)
            self.assertIsNone(neutral["ground_f32le_sha256"])
            self.assertEqual((folder / "fresh-neutral.png").read_bytes(), still.read_bytes())

            # Keep the loaded half close to its pigment under low light and near glare.
            for elevation in (None, 10, 52, 85):
                angles = () if elevation is None else ("--light", 225, elevation)
                view, (_, oil) = fresh_sides(f"card-{elevation}.png", *angles)
                self.assertLessEqual(max(abs(a - b) for a, b in zip(oil, color[:3], strict=True)), 8)
                if elevation is None:
                    self.assertEqual(view["light_directions"][0], [225, 28])
                self.assertEqual(view["metering"], "studio-meter-v1")
            self.assertIsNone(neutral["metering"])
            _, (_, gallery) = fresh_sides("gallery.png", "--light", 225, 85)
            box, (_, gleam) = fresh_sides("softbox.png", "--softbox", "--light", 225, 85)
            self.assertEqual(box["metering"], "studio-softbox-v1")
            self.assertNotEqual(gleam, gallery)
            bad = cli("relief-replay", "still", folder, folder / "bad.png",
                      "--profile", "neutral-v1", "--softbox", check=False)
            self.assertIn("--softbox needs the studio light", bad.stderr)
            manifest["light_direction"] = [132, 23]
            (folder / "manifest.json").write_text(json.dumps(manifest))
            saved, _ = fresh_sides("saved.png")
            override, _ = fresh_sides("turned.png", "--light", 2, 17)
            self.assertEqual(saved["light_directions"][0], [132, 23])
            self.assertEqual(override["light_directions"][0], [2, 17])

            def max_rgb_error(matrix, input_range):
                decoded = subprocess.check_output([
                    "ffmpeg", "-v", "error", "-i", video, "-vf",
                    f"scale=in_color_matrix={matrix}:in_range={input_range}:out_range=pc,format=rgb24",
                    "-frames:v", "1", "-f", "rawvideo", "-threads", "1", "-",
                ])
                self.assertEqual(len(decoded), len(color))
                return max(abs(a - b) for a, b in zip(color, decoded, strict=True))

            self.assertLessEqual(max_rgb_error("bt709", "tv"), 2, "BT.709 limited-range decode")
            self.assertGreater(max_rgb_error("bt601", "tv"), 2, "wrong matrix control")
            self.assertGreater(max_rgb_error("bt709", "pc"), 2, "wrong input range control")
            other = folder / "other.mp4"
            passage = json.loads(cli("relief-replay", "render", folder, other, "--after", 12, "--at", 14,
                                     "--hold", 0, *common).stdout)
            self.assertEqual((passage["from_sample"], passage["to_sample"], passage["stroke_endings"]), (3, 4, 0))
            self.assertEqual(passage["frames"], 2)
            native = json.loads(cli("relief-replay", "render", folder, folder / "native.mp4", "--at", 12,
                                    "--timing", "native", "--fps", 20, "--speed", 1, "--hold", 0, *common).stdout)
            self.assertEqual((native["frames"], native["coalesced_contacts"], native["stroke_endings"]), (4, 0, 1))
            fast = json.loads(cli("relief-replay", "render", folder, folder / "fast.mp4", "--at", 12,
                                  "--fps", 20, "--speed", 10, "--hold", 0, "--cues", *common).stdout)
            self.assertEqual((fast["frames"], fast["coalesced_contacts"], fast["coalesced_motion"]), (2, 1, 1))
            self.assertEqual(fast["cues"], [
                dict(sample=0, revision=10, phase="start", frame=0, frames=1),
                dict(sample=3, revision=12, phase="stroke-end", frame=1, frames=1),
            ])
            self.assertEqual((fast["stroke_endings"], native["coalesced_motion"]), (1, 0))
            for start, end in [(9, 10), (17, 17), (11, 10)]:
                failed = cli("relief-replay", "render", folder, folder / "bad.mp4",
                             "--after", start, "--at", end, *common, check=False)
                self.assertNotEqual(failed.returncode, 0)
                self.assertFalse((folder / "bad.mp4").exists())

            # A held sample has no paint changes. Follow a left-to-right ramp
            # to prove the camera traverses the whole shot, including the hold.
            ramp = b"".join(bytes([16 + 7*x]) * 3 for x in range(size)) * size + bytes(4 * size * size)
            packed = zlib.compress(ramp)
            (folder / "fields.bin").write_bytes(packed)
            (folder / "manifest.json").write_text(json.dumps(dict(manifest, fields=[
                dict(offset=0, size=len(packed), sha256=sha256(ramp).hexdigest())])))
            move = folder / "move.mp4"
            shot = json.loads(cli("relief-replay", "render", folder, move, "--from-sample", 5, "--fps", 24,
                                  "--crop", 0, 0, 8, 8, "--crop-to", 16, 16, 16, 16,
                                  "--long-edge", 32, "--hold", 1, "--cues", *common).stdout)
            self.assertEqual(shot["cues"], [dict(sample=5, revision=15, phase="stroke-end", frame=0, frames=24)])
            self.assertEqual(shot["end_registration"]["crop_in_view_xywh"], [16, 16, 16, 16])
            decoded = subprocess.check_output(["ffmpeg", "-v", "error", "-i", move, "-pix_fmt", "gray",
                                               "-f", "rawvideo", "-"])
            centers = decoded[16*32+16::32*32]
            self.assertEqual(len(centers), 24)
            self.assertAlmostEqual(centers[0], 41, delta=4)
            self.assertAlmostEqual(centers[-1], 182, delta=4)
            self.assertTrue(all(-2 <= b - a <= 17 for a, b in zip(centers, centers[1:])))
            failed = cli("relief-replay", "render", folder, folder / "bad.mp4",
                         "--crop-to", 17, 16, 16, 16, *common, check=False)
            self.assertIn("must fit within", failed.stderr)
            self.assertFalse((folder / "bad.mp4").exists())

    def test_crossing_registered_through_every_native_sample(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            document = legacy_study()
            document["actions"].extend([dict(op="wait", seconds=.25),
                                        dict(op="stroke", points=[[0, 215, 123, .62, 42]])])
            study = folder / "crossing.json"
            study.write_text(json.dumps(document))
            journal = folder / "crossing.sqlite"
            cli("serve", journal, "--study", study, commands='{"op":"quit"}\n')
            journal_bytes = journal.read_bytes()

            # The region has a surrounding halo and crosses tile edges on both axes.
            options = ["--after", 2, "--crop", 67, 41, 482, 208, "--every-ms", 65]
            bundle, capture, from_journal = (folder / name for name in ("control.zip", "native", "journal"))
            cli("texture-replay", study, bundle, *options)
            cli("relief-replay", "capture", study, capture, *options)
            cli("relief-replay", "capture", journal, from_journal, "--journal", *options)
            for name in ("manifest.json", "fields.bin"):
                self.assertEqual((capture / name).read_bytes(), (from_journal / name).read_bytes())
            self.assertEqual(journal.read_bytes(), journal_bytes)

            manifest = json.loads((capture / "manifest.json").read_bytes())
            self.assertEqual(manifest["canvas_wh"], [484, 210])
            self.assertEqual(manifest["view_xywh"], [1, 1, 482, 208])
            frames = manifest["frames"]
            self.assertGreater(len(manifest["regions"]), 4)
            self.assertEqual([f["revision"] for f in frames if f["phase"] == "stroke-end"], [5, 6, 7, 8, 10])
            self.assertEqual(frames[-1]["native_ms"], frames[-2]["native_ms"])
            self.assertEqual(frames[-2]["phase"], "wait-end")

            with ZipFile(bundle) as reference, (capture / "fields.bin").open("rb") as stream:
                expected = json.loads(reference.read("manifest.json"))
                ground = manifest["ground_f32le"]
                stream.seek(ground["offset"])
                raw = zlib.decompress(stream.read(ground["size"]))
                self.assertEqual(sha256(raw).hexdigest(), ground["sha256"])
                self.assertEqual(reference.read("ground_um.npy")[-len(raw):], raw)
                self.assertEqual(manifest["source"]["history"], expected["history"])
                self.assertEqual(len(frames), len(expected["frames"]))
                _, _, w, h = manifest["view_xywh"]
                stride = manifest["canvas_wh"][0] * 3
                for frame, control in zip(frames, expected["frames"], strict=True):
                    self.assertEqual((frame["revision"], frame["native_ms"], frame["phase"]),
                                     (control["revision"], control["time_ms"], control["phase"]))
                    rgb, depth = fields(stream, manifest, frame)
                    self.assertEqual(sha256(rgb).hexdigest(), frame["albedo_sha256"])
                    cropped = b"".join(rgb[row * stride + 3:row * stride + 3 + w * 3] for row in range(1, h + 1))
                    self.assertEqual(sha256(cropped).hexdigest(), control["albedo_rgb_sha256"])
                    self.assertEqual(sha256(depth).hexdigest(), control["height_f32le_sha256"])

            with closing(sqlite3.connect(journal)) as db, db:
                db.execute("UPDATE events SET digest=? WHERE rev=5", ("0" * 64,))
            invalid = folder / "invalid"
            bad = cli("relief-replay", "capture", journal, invalid, "--journal", *options, check=False)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("stored gesture history failed", bad.stderr)
            self.assertFalse(invalid.exists())


if __name__ == "__main__":
    unittest.main()
