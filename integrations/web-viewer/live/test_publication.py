"""Run from the checkout root with python3 -m unittest discover -s integrations/web-viewer/live."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
from socket import create_connection
import struct
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter, sleep
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

VIEWER = Path(__file__).resolve().parents[1]
ROOT = VIEWER.parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from fixtures.wire_sample import study

from bristle_paint.journal_discovery import DiscoveryError
from bristle_paint.live_appearance import SOFT_LIGHT
from bristle_paint.native_surface import Snapshot, Update, apply, decode, encode, extract, make_update
from bristle_paint.painting import Session, new_session, oil_starter
from bristle_paint.publication import LiveSurface, cursor, validate_live_view

CROP = (12, 40, 110, 40)


class ViewPreflight(unittest.TestCase):
    def test_default_panel(self):
        self.assertEqual(validate_live_view(oil_starter()["canvas"], None), (0, 0, 600, 300))

    def test_uhd_is_opt_in_and_checks_capture_halo(self):
        canvas = dict(width=3840, height=2160)
        with self.assertRaisesRegex(ValueError, "4,194,304"):
            validate_live_view(canvas, None)
        self.assertEqual(validate_live_view(canvas, None, uhd=True), (0, 0, 3840, 2160))
        with self.assertRaisesRegex(ValueError, "8,294,400"):
            validate_live_view(dict(width=3841, height=2160), (0, 0, 3840, 2160), uhd=True)

    def test_oversized_view_is_rejected_before_publication(self):
        with TemporaryDirectory() as temporary:
            assets = Path(temporary)
            (assets / "index.html").touch()
            for width, height, limit in ((1024, 1024, "600,000"), (3840, 2160, "4,194,304")):
                with self.subTest(width=width, height=height):
                    canvas = dict(width=width, height=height)
                    session = Mock(config=dict(canvas=canvas))
                    with self.assertRaisesRegex(ValueError, rf"limit {limit}.*--live-crop") as error:
                        LiveSurface(session, assets, 0)
                    session.writer_access.assert_not_called()
                    example = str(error.exception).split("--live-crop ")[1].rstrip(".")
                    crop = tuple(map(int, example.split()))
                    self.assertEqual(validate_live_view(canvas, crop), crop)
                    with self.assertRaisesRegex(ValueError, rf"limit {limit}"):
                        validate_live_view(canvas, (0, 0, width, height))

    def test_out_of_bounds_crop_does_not_modify_existing_journal(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "index.html").touch()
            path = folder / "painting.sqlite"
            document = study()
            document["actions"] = []
            new_session(path, document)
            before = path.read_bytes()
            session = Session(path)
            try:
                with self.assertRaisesRegex(ValueError, "--live-crop must lie inside"):
                    LiveSurface(session, folder, 0, (document["canvas"]["width"], 0, 1, 1))
            finally:
                session.close()
            self.assertEqual(path.read_bytes(), before)
            self.assertFalse(path.with_name(path.name + ".writer-lock").exists())

    def test_geometry_border_counts_at_budget_boundary(self):
        canvas = dict(width=1024, height=1024)
        crop = (1, 1, 748, 798)
        self.assertEqual(validate_live_view(canvas, crop), crop)  # 750 × 800 vertices
        with self.assertRaisesRegex(ValueError, "600,800 viewer vertices.*--live-crop 1 1 749 772"):
            validate_live_view(canvas, (1, 1, 749, 798))

    def test_capture_halo_counts_against_texture_and_transport_budgets(self):
        canvas = dict(width=2049, height=2049)
        for span, at_limit, above_limit in (
            (1023, "viewer vertices", "1,050,625 viewer texture texels"),
            (2047, "viewer texture texels", "4,198,401 transport capture sites"),
        ):
            with self.subTest(span=span):
                # The corner clips the halo on two edges. Moving in one site adds both back.
                with self.assertRaisesRegex(ValueError, at_limit):
                    validate_live_view(canvas, (0, 0, span, span))
                with self.assertRaisesRegex(ValueError, above_limit):
                    validate_live_view(canvas, (1, 1, span, span))


class LiveTestCase(unittest.TestCase):
    crop = CROP
    uhd = False

    def document(self):
        return dict(study(), leveling=dict(capillary_rate=.003, yield_threshold=0))

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.assets = self.root / "assets"
        self.assets.mkdir()
        (self.assets / "index.html").write_text("live test")
        self.study = self.document()
        self.session = self.open_session("study")
        self.bridge = LiveSurface(self.session, self.assets, 0, self.crop, uhd=self.uhd)
        self.session.on_commit = self.bridge.committed
        self.session.set_live_appearance = self.bridge.set_appearance
        self.addCleanup(self.bridge.close)
        self.port = urlsplit(self.bridge.url).port

    def open_session(self, name):
        path = self.root / name
        new_session(path, {**self.study, "actions": []})
        session = Session(path)
        self.addCleanup(session.close)
        return session

    def request(self, path="/surface", method="GET", headers=None, *, include_headers=False):
        with_connection = HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            with_connection.request(method, path, headers=headers or {})
            response = with_connection.getresponse()
            result = response.status, response.read()
            return (*result, response.headers) if include_headers else result
        finally:
            with_connection.close()

    def committed_frame(self, revision, after=None, *, prepared=False):
        path = "/surface" + (f"?after={cursor(after)}" if after else "")
        deadline = perf_counter() + 5
        while perf_counter() < deadline:
            status, data = self.request(path, headers={"Accept": "application/vnd.bristle.surface.v2"} if prepared else {})
            if status == 200:
                frame = decode(data)
                if frame.stamp.revision == revision:
                    return frame
            sleep(.01)
        self.fail(f"no live frame for revision {revision}")

    def perform(self, index):
        action = dict(self.study["actions"][index])
        if action["op"] == "stroke":
            action["preview"] = False
        return self.session.handle(dict(id=f"fixture-{index}", **action))


class SparsePublication(LiveTestCase):
    # An offset capture grid with a one-cell halo and partial edge tiles.
    crop = (7, 9, 498, 239)
    uhd = True

    def document(self):
        doc = study()
        doc["canvas"].update(width=512, height=256, pixels_per_unit=1)
        doc["canvas"]["ground_map"]["pitch_mm"] = [512 * .2 / 16, 256 * .2 / 15]
        return doc

    def oracle(self, frame):
        return extract(self.session.engine, painting=self.session.identity, epoch=frame.layout.epoch,
                       sequence=frame.stamp.sequence, revision=self.session.revision,
                       digest=self.session.digest, crop=self.crop, include_ground=True, uhd=True)

    def test_sparse_and_global_reads_reconstruct_all_planes(self):
        def stroke(x, y, end_x, end_y):
            return dict(op="stroke", points=[[0, x, y, .85, 90], [360, end_x, end_y, .85, 90]])

        before = self.committed_frame(0, prepared=True)
        steps = [
            (self.study["actions"][0], False),
            (stroke(1, 8, 98, 8), False),  # crosses the top crop halo
            (stroke(10, 12, 110, 12), False),
            (stroke(410, 223, 501, 240), False),
            (dict(op="wait", seconds=6), True),
            (dict(op="stroke", tool="knife", points=[[0, 29, 14, .98, 90, .95],
                                                       [390, 82, 14, .98, 90, .95]]), False),
            (dict(op="stroke", points=[[0, 4, 16, .9, 90], [250, 501, 26, .9, 90],
                                       [500, 4, 111, .9, 90], [750, 501, 182, .9, 90]]), True),
        ]
        for revision, (action, full_read) in enumerate(steps, 1):
            with self.subTest(revision=revision):
                engine = self.session.engine
                with (patch.object(engine, "pixels", wraps=engine.pixels) as reads,
                      patch.object(engine, "surface", wraps=engine.surface) as planes):
                    self.session.handle(dict(action, id=str(revision), preview=False))
                    delta = self.committed_frame(revision, before, prepared=True)
                self.assertEqual(before.layout.capture in [c.args[0] for c in reads.call_args_list], full_read)
                self.assertNotIn("ground_um", [c.args[0] for c in planes.call_args_list])
                target = self.oracle(delta)
                self.assertEqual(delta, make_update(before, target))
                self.assertEqual(apply(before, delta), target)
                self.assertEqual(self.committed_frame(revision, prepared=True), target)
                if action["op"] == "stroke" and not full_read:
                    self.assertTrue(delta.tiles)
                if action["op"] == "wait":
                    columns = [(index % 16) for index, *_ in delta.tiles]
                    self.assertLess(min(columns), 4)
                    self.assertGreater(max(columns), 12)
                before = target

    def test_ground_and_engine_replacement_invalidate_the_capture(self):
        import ctypes as ct
        from bristle_paint.engine import color

        initial = self.committed_frame(0, prepared=True)
        engine = self.session.engine
        heights = (ct.c_float * 4)(10, 25, 30, 55)
        self.assertEqual(engine.lib.bp_set_ground(engine.handle, heights, 2, 2, 20, 500, 40,
                                                  color("#e8dbca"), 0), 1)
        self.perform(0)
        replaced = self.committed_frame(1, initial, prepared=True)
        self.assertIsInstance(replaced, Snapshot)
        self.assertEqual(replaced, self.oracle(replaced))
        self.assertNotEqual(initial.ground, replaced.ground)

        # Recreate the engine at the same logical head using the saved setup.
        self.session.reset()
        self.session.sync()
        self.bridge.committed(self.session)
        fresh = self.committed_frame(1, replaced, prepared=True)
        self.assertNotEqual(fresh.layout.epoch, replaced.layout.epoch)
        self.assertEqual(fresh, self.oracle(fresh))
        self.assertEqual(fresh.ground, initial.ground)

    def test_coalesced_strokes_and_an_in_flight_patch(self):
        self.perform(0)
        base = self.committed_frame(1, prepared=True)
        entered, release = Event(), Event()
        publish = self.bridge.publish

        def delayed(target):
            if target.stamp.revision == 2:
                entered.set()
                if not release.wait(5):
                    raise AssertionError("encoder timed out")
            publish(target)

        self.bridge.publish = delayed
        try:
            self.perform(1)
            self.assertTrue(entered.wait(2))
            first = extract(self.session.engine, painting=self.session.identity, epoch=base.layout.epoch,
                            sequence=base.stamp.sequence + 1, revision=2, digest=self.session.digest,
                            crop=self.crop, include_ground=True, uhd=True)
            for x in (268, 375):
                self.session.handle(dict(op="stroke", id=str(x), preview=False,
                                         points=[[0, x, 92, .82, 90], [180, x + 44, 94, .78, 90]]))
        finally:
            release.set()
        recovered = self.committed_frame(4, base, prepared=True)
        self.assertIsInstance(recovered, Snapshot)
        self.assertEqual(recovered, self.oracle(recovered))
        delta = self.committed_frame(4, first, prepared=True)
        self.assertEqual(delta, make_update(first, recovered))
        self.assertEqual(apply(first, delta), recovered)


class LiveTest(LiveTestCase):
    def test_patch_avoids_encoding_full_and_concurrent_recovery_shares_one_encode(self):
        before = self.committed_frame(0)
        after = f"/surface?after={cursor(before)}"
        prepared = {"Accept": "application/vnd.bristle.surface.v2"}
        recovering = Event()
        resume = Event()

        def track(frame, **options):
            if isinstance(frame, Snapshot):
                recovering.set()
                if not resume.wait(2):
                    raise AssertionError("recovery encode was not released")
            return encode(frame, **options)

        with patch("bristle_paint.publication.encode", side_effect=track) as encoder:
            # Update the paint, not just the brush's load.
            for index in range(2):
                self.perform(index)
                delta = self.committed_frame(index + 1, after=before)
                self.assertIsInstance(delta, Update)
                before = apply(before, delta)
                after = f"/surface?after={cursor(before)}"
            self.assertEqual(encoder.call_count, 2)
            self.assertFalse(recovering.is_set())
            stale = "/surface?after=" + "0" * 32 + ".0"
            with ThreadPoolExecutor(max_workers=2) as workers:
                v1 = workers.submit(self.request, stale)
                try:
                    self.assertTrue(recovering.wait(2))
                    v2 = workers.submit(self.request, stale, headers=prepared)
                    # The already-current client does not use the recovery lock.
                    self.assertEqual(self.request(after), (204, b""))
                finally:
                    resume.set()
                status1, bytes1 = v1.result(timeout=2)
                status2, bytes2 = v2.result(timeout=2)
            self.assertEqual((status1, status2), (200, 200))
            self.assertEqual(decode(bytes1), before)
            complete = decode(bytes2)
            self.assertIsNotNone(complete.ground)
            self.assertEqual(complete.rgb, before.rgb)
            self.assertEqual(complete.height, before.height)
            self.assertEqual(complete.stamp, before.stamp)
            self.assertEqual(encoder.call_count, 3)
            self.assertEqual(self.request(stale, headers=prepared), (200, bytes2))
            self.assertEqual(encoder.call_count, 3)

    def test_capture_is_restricted_to_the_session_owner(self):
        before = self.committed_frame(0)
        with ThreadPoolExecutor(max_workers=1) as worker:
            other_capture = worker.submit(self.bridge.capture, self.session)
            with self.assertRaisesRegex(RuntimeError, "session owner"):
                other_capture.result(timeout=2)
        self.assertEqual(self.committed_frame(0), before)
        self.assertEqual(self.bridge.capture(self.session).height, before.height)

    def test_appearance_updates_without_publishing_or_saving_paint(self):
        status, data, headers = self.request(include_headers=True)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(headers["X-Bristle-Appearance"]), {"preset": "soft-light"})
        version = headers["X-Bristle-Appearance-Version"]
        self.assertRegex(version, r"^[0-9a-f]{32}\.0$")
        session = version.split(".", 1)[0]
        frame = decode(data)
        after = f"/surface?after={cursor(frame)}"
        before = self.session.path.read_bytes()

        def set_appearance(**appearance):
            return self.session.handle(dict(op="set-appearance", appearance=appearance))["appearance"]

        normalized = set_appearance(preset="custom", name="  Étude ✨  ", elevation=32)
        self.assertEqual(normalized, {**SOFT_LIGHT, "preset": "custom", "name": "Étude ✨", "elevation": 32})
        status, empty, headers = self.request(after, include_headers=True)
        self.assertEqual((status, empty), (204, b""))
        self.assertTrue(headers["X-Bristle-Appearance"].isascii())
        self.assertEqual(json.loads(headers["X-Bristle-Appearance"]), normalized)
        self.assertEqual(headers["X-Bristle-Appearance-Version"], f"{session}.1")
        self.assertEqual(self.request(), (200, data))
        self.assertEqual(self.session.path.read_bytes(), before)

        for overrides, field in (({"name": "bad\r\nname"}, "name"), ({"name": " "}, "name"),
                                 ({"name": "x" * 61}, "name"), ({"key": True}, "key"),
                                 ({"fill": float("nan")}, "fill"), ({"azimuth": 361}, "azimuth"),
                                 ({"shaderSource": "anything"}, "shaderSource")):
            with self.subTest(field=field):
                with self.assertRaises(DiscoveryError) as error:
                    set_appearance(**{"preset": "custom", "name": "Test", **overrides})
                self.assertEqual(error.exception.field, f"appearance.{field}")
        _, _, headers = self.request(after, include_headers=True)
        self.assertEqual(json.loads(headers["X-Bristle-Appearance"]), normalized)
        self.assertEqual(headers["X-Bristle-Appearance-Version"], f"{session}.1")
        self.assertEqual(set_appearance(**normalized), normalized)
        _, _, headers = self.request(after, include_headers=True)
        self.assertEqual(headers["X-Bristle-Appearance-Version"], f"{session}.2")
        self.assertEqual(set_appearance(preset="soft-light"), {"preset": "soft-light"})
        _, _, headers = self.request(after, include_headers=True)
        self.assertEqual(json.loads(headers["X-Bristle-Appearance"]), {"preset": "soft-light"})
        self.assertEqual(headers["X-Bristle-Appearance-Version"], f"{session}.3")

        set_appearance(preset="custom", name="Transient")
        self.bridge.close()
        reopened = Session(self.session.path)
        self.addCleanup(reopened.close)
        bridge = LiveSurface(reopened, self.assets, 0, CROP)
        self.addCleanup(bridge.close)
        self.port = urlsplit(bridge.url).port
        status, data, headers = self.request(include_headers=True)
        self.assertEqual(status, 200)
        self.assertEqual(decode(data).stamp, frame.stamp)
        self.assertEqual(json.loads(headers["X-Bristle-Appearance"]), {"preset": "soft-light"})
        reopened_version = headers["X-Bristle-Appearance-Version"]
        self.assertRegex(reopened_version, r"^[0-9a-f]{32}\.0$")
        self.assertNotEqual(reopened_version, version)

    def test_second_writer_is_excluded_until_live_owner_releases_journal(self):
        self.perform(0)
        frame = self.committed_frame(1)
        other = Session(self.session.path)
        self.addCleanup(other.close)
        action = dict(self.study["actions"][1], id="other", preview=False)
        self.assertEqual(other.context()["revision"], 1)
        with self.assertRaisesRegex(ValueError, "active live writer"):
            other.handle(action)
        self.assertEqual(self.request(f"/surface?after={cursor(frame)}")[0], 204)
        receipt = self.perform(1)
        published = self.committed_frame(2, frame)
        self.assertEqual(published.stamp.digest, receipt["revision_id"])
        self.bridge.close()
        self.assertEqual(other.handle(action)["revision"], 3)

    def test_commits_recovery_and_observation(self):
        ground = self.committed_frame(0)
        self.assertIsInstance(ground, Snapshot)
        self.assertIsNone(ground.ground)
        status, data = self.request(headers={"Accept": "application/vnd.bristle.surface.v2"})
        self.assertEqual(status, 200)
        registered = decode(data)
        self.assertEqual(registered.ground, ground.height)
        self.assertEqual((registered.rgb, registered.height), (ground.rgb, ground.height))
        self.assertEqual(self.request("/"), (200, b"live test"))
        self.assertEqual(self.request("/surface", "POST")[0], 501)
        self.perform(0)
        frame = self.committed_frame(1, ground)
        self.assertIsInstance(frame, Update)
        self.assertEqual(frame.tiles, ())
        loaded = apply(ground, frame)
        self.assertTrue(self.perform(0)["repeated"])
        with self.assertRaises(ValueError):
            self.session.handle(dict(op="wait", id="bad", seconds=-1))
        self.session.sync()
        self.assertEqual(self.session.revision, 1)
        self.assertEqual(self.request(f"/surface?after={cursor(loaded)}")[0], 204)

        self.perform(1)
        brush = self.committed_frame(2, loaded)
        self.assertIsInstance(brush, Update)
        self.perform(2)
        knife = self.committed_frame(3, loaded)
        self.assertIsInstance(knife, Snapshot)
        self.assertIs(apply(knife, brush), knife)
        self.perform(3)
        pad = apply(knife, self.committed_frame(4, knife))
        self.assertEqual(pad, self.committed_frame(4))
        self.session.handle(dict(op="wait", id="rest", seconds=.1))
        rest = apply(pad, self.committed_frame(5, pad))
        self.assertGreater(rest.stamp.native_ms, pad.stamp.native_ms)
        self.assertNotEqual(rest.height, pad.height)
        engine = self.session.engine
        before = (self.session.revision, self.session.digest, engine.stats(), engine.brush_inventory("flat"))
        self.assertEqual(self.bridge.capture(self.session).height, rest.height)
        capture = rest.layout.capture
        direct_height = engine.surface("free_surface_um", capture)
        self.assertEqual(rest.height, struct.pack(f"<{len(direct_height)}f", *direct_height))
        self.assertEqual(rest.rgb, engine.pixels(capture, albedo=True)[2])
        for _ in range(8):
            self.assertEqual(self.committed_frame(5), rest)
        self.assertEqual(before, (self.session.revision, self.session.digest,
                                  engine.stats(), engine.brush_inventory("flat")))

        replacement = self.open_session("replacement")
        self.bridge.committed(replacement)
        replaced = self.committed_frame(0, rest)
        self.assertIsInstance(replaced, Snapshot)
        self.assertNotEqual(rest.layout.epoch, replaced.layout.epoch)
        self.assertEqual(apply(rest, replaced, replace_epoch=True), replaced)

    def test_encoder_backlog_coalesces_to_latest(self):
        entered = Event()
        release = Event()
        publish = self.bridge.publish

        def delayed(target):
            if target.stamp.revision == 1:
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("test timed out before releasing encoder")
            publish(target)

        self.bridge.publish = delayed
        ground = self.committed_frame(0)
        try:
            self.perform(0)
            self.assertTrue(entered.wait(2))
            self.perform(1)
            self.perform(2)
            self.perform(3)
            with self.bridge.condition:
                assert self.bridge.pending is not None
                pending, _ = self.bridge.pending
                self.assertEqual(pending.stamp.revision, 4)
            self.assertEqual(self.committed_frame(0), ground)
        finally:
            release.set()
        self.assertIsInstance(self.committed_frame(4, ground), Snapshot)

    def test_slow_connections_leave_writer_and_cleanup_independent(self):
        clients = []
        try:
            for _ in range(self.bridge.server.client_limit):
                client = create_connection(("127.0.0.1", self.port), timeout=1)
                clients.append(client)
                client.sendall(b"GET /surface HTTP/1.1\r\n")
            deadline = perf_counter() + 1
            while len(self.bridge.server.clients) < len(clients) and perf_counter() < deadline:
                sleep(.005)
            self.assertEqual(len(self.bridge.server.clients), len(clients))
            self.perform(0)
            self.perform(1)
            self.assertEqual(self.session.revision, 2)
            self.assertEqual(len(self.bridge.server.clients), len(clients))
            start = perf_counter()
            self.bridge.close()
            self.assertLess(perf_counter() - start, 1.5)
            self.assertFalse(self.bridge.server.clients)
            self.assertFalse(self.bridge.encoder.is_alive())
            self.assertFalse(self.bridge.http.is_alive())
            with self.assertRaises(OSError):
                create_connection(("127.0.0.1", self.port), timeout=1)
        finally:
            for client in clients:
                client.close()
