"""Run from the checkout root with python3 -m unittest discover -s integrations/web-viewer/live."""
from http.client import HTTPConnection
from pathlib import Path
from socket import create_connection
import struct
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter, sleep
import unittest
from urllib.parse import urlsplit

VIEWER = Path(__file__).resolve().parents[1]
ROOT = VIEWER.parents[1]
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "tests")]

from fixtures.wire_sample import study

from native_surface import Snapshot, Update, apply, decode
from paint import Session, new_session
from publication import LiveSurface, cursor

CROP = (12, 40, 110, 40)


class LiveTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.assets = self.root / "assets"
        self.assets.mkdir()
        (self.assets / "index.html").write_text("live test")
        self.study = study()
        self.study["leveling"] = dict(capillary_rate=.003, yield_threshold=0)
        self.session = self.open_session("study")
        self.bridge = LiveSurface(self.session, self.assets, 0, CROP)
        self.session.on_commit = self.bridge.committed
        self.addCleanup(self.bridge.close)
        self.port = urlsplit(self.bridge.url).port

    def open_session(self, name):
        path = self.root / name
        new_session(path, {**self.study, "actions": []})
        session = Session(path)
        self.addCleanup(session.close)
        return session

    def request(self, path="/surface", method="GET", headers=None):
        with_connection = HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            with_connection.request(method, path, headers=headers or {})
            response = with_connection.getresponse()
            return response.status, response.read()
        finally:
            with_connection.close()

    def committed_frame(self, revision, after=None):
        path = "/surface" + (f"?after={cursor(after)}" if after else "")
        deadline = perf_counter() + 5
        while perf_counter() < deadline:
            status, data = self.request(path)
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
