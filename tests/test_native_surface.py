"""Check native surface framing, recovery, and the live fixture."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "integrations" / "web-viewer" / "fixtures"
sys.path[:0] = [str(ROOT / "engine"), str(FIXTURE)]

from generate import generate
from engine import Engine
from native_surface import (Layout, ResyncRequired, Snapshot, Stamp, SurfaceError,
                            UnsupportedSurface, Update, apply, decode, encode, extract,
                            make_update)


def synthetic():
    layout = Layout("engine", "kernel", "test", "epoch", (105, 50), (7, 5, 94, 1), 17.25, -21.5)
    x0, y0, w, h = layout.capture
    sites = [(x, y) for y in range(y0, y0 + h) for x in range(x0, x0 + w)]
    rgb = [(x, y, 251) for x, y in sites]
    depth = [float(x - 2 * y) for x, y in sites]
    start = Snapshot(layout, Stamp(5, 8, "0" * 64, 17),
                     bytes(c for pixel in rgb for c in pixel), struct.pack(f"<{len(depth)}f", *depth))
    # One mark straddles the first tile boundary on the second row.
    for index in (w + 31, w + 32):
        rgb[index] = (255, 128, 9)
        depth[index] = -.125
    end = Snapshot(layout, Stamp(9, 10, "a" * 64, 17),
                   bytes(c for pixel in rgb for c in pixel), struct.pack(f"<{len(depth)}f", *depth))
    return start, end


class NativeSurface(unittest.TestCase):
    def test_registration_and_pair_order(self):
        start, end = synthetic()
        self.assertEqual(start.layout.capture, (6, 4, 96, 3))
        full = encode(start)
        meta_len = struct.unpack_from("<I", full, 8)[0]
        offset = 12 + meta_len
        self.assertEqual(full[offset:offset + 3], bytes([6, 4, 251]))
        self.assertEqual(full[offset + 96 * 3:offset + 97 * 3], bytes([6, 5, 251]))
        self.assertEqual(struct.unpack_from("<f", full, offset + 96 * 3 * 3), (-2.0,))
        self.assertEqual(decode(full), start)

        patch = make_update(start, end)
        self.assertIsInstance(patch, Update)
        self.assertEqual([i for i, _, _ in patch.tiles], [0, 1])
        data = encode(patch)
        offset = 12 + struct.unpack_from("<I", data, 8)[0]
        for local_x in (31, 0):
            i = 32 + local_x
            self.assertEqual(data[offset + 3 * i:offset + 3 * i + 3], bytes([255, 128, 9]))
            self.assertEqual(struct.unpack_from("<f", data, offset + 32 * 3 * 3 + 4 * i), (-.125,))
            offset += 7 * 32 * 3
        self.assertEqual(offset, len(data))
        self.assertEqual(apply(start, decode(data)), end)

    def test_single_plane_changes_and_clipped_halo_tile(self):
        layout = Layout("engine", "kernel", "test", "epoch", (65, 35), (0, 0, 64, 34), 50, 0)
        self.assertEqual(layout.capture, (0, 0, 65, 35))
        start = Snapshot(layout, Stamp(0, 0, "0" * 64, 0),
                         bytes(65 * 35 * 3), bytes(65 * 35 * 4))
        stamp = replace(start.stamp, sequence=1)
        # The final site is in the one-column halo tile below an unchanged stripe.
        for end in (replace(start, stamp=stamp, rgb=start.rgb[:-1] + b"\xff"),
                    replace(start, stamp=stamp, height=start.height[:-4] + struct.pack("<f", -0.0))):
            update = decode(encode(make_update(start, end)))
            self.assertEqual(len(update.tiles), 1)
            index, rgb, depth = update.tiles[0]
            self.assertEqual((index, len(rgb), len(depth)), (5, 9, 12))
            self.assertEqual(apply(start, update), end)

    def test_no_change_recovery_and_replacement(self):
        start, end = synthetic()
        patch = make_update(start, end)
        earlier = replace(start, stamp=replace(start.stamp, sequence=2))
        empty = decode(encode(make_update(earlier, start)))
        self.assertEqual(empty.tiles, ())
        self.assertEqual(apply(earlier, empty), start)
        self.assertIs(apply(end, patch), end)
        self.assertIs(apply(end, start), end)
        for missing in (None, earlier):
            with self.assertRaises(ResyncRequired):
                apply(missing, patch)
            self.assertEqual(apply(missing, decode(encode(end))), end)

        new_epoch = replace(start, layout=replace(start.layout, epoch="new", canvas=(110, 50)))
        self.assertIs(make_update(end, new_epoch), new_epoch)
        with self.assertRaises(ResyncRequired):
            apply(end, new_epoch)
        self.assertEqual(apply(end, decode(encode(new_epoch)), replace_epoch=True), new_epoch)
        with self.assertRaises(ResyncRequired):
            apply(new_epoch, end)
        with self.assertRaises(ResyncRequired):
            apply(start, replace(end, layout=replace(end.layout, pitch_um=123)))
        with self.assertRaises(ResyncRequired):
            apply(start, replace(end, stamp=replace(end.stamp, revision=8)))

        every_tile = replace(end, rgb=b"\xff" * len(end.rgb))
        self.assertIs(make_update(start, every_tile), every_tile)

    def test_invalid_frames(self):
        start, end = synthetic()
        full = encode(start)
        patch = encode(make_update(start, end))

        def changed(data, **keys):
            end = 12 + struct.unpack_from("<I", data, 8)[0]
            meta = json.loads(data[12:end])
            header = json.dumps({**meta, **keys}).encode("ascii")
            return data[:8] + struct.pack("<I", len(header)) + header + data[end:]

        for frame in (b"", full[:-1], full + b"\0", b"nope" + full[4:],
                      full[:8] + struct.pack("<I", 262145) + full[12:],
                      changed(full, canvas=[0, 50]), changed(full, canvas=[16385, 50]),
                      changed(full, canvas=[8192, 8192], view=[0, 0, 4096, 4096]),
                      changed(full, view=[104, 7, 2, 1]), changed(full, pitch_um=0),
                      changed(full, datum_um=float("inf")), changed(full, extra=1),
                      changed(patch, tiles=[0, 0]), changed(patch, tiles=[1, 0]),
                      changed(patch, tiles=[0, 3]), changed(patch, tiles=None),
                      changed(patch, base=9), changed(patch, base=True),
                      full[:-4] + struct.pack("<f", float("nan")),
                      full[:-4] + struct.pack("<f", float("-inf")),
                      patch[:-4] + struct.pack("<f", float("inf"))):
            with self.subTest(prefix=frame[:24], length=len(frame)):
                with self.assertRaises(SurfaceError):
                    decode(frame)
        meta_len = struct.unpack_from("<I", full, 8)[0]
        duplicate = b'{"phase":"committed",' + full[13:12 + meta_len]
        with self.assertRaisesRegex(SurfaceError, "duplicate metadata key"):
            decode(full[:8] + struct.pack("<I", len(duplicate)) + duplicate + full[12 + meta_len:])
        with self.assertRaises(UnsupportedSurface):
            decode(full[:4] + struct.pack("<I", 3) + full[8:])
        with self.assertRaises(UnsupportedSurface):
            decode(changed(full, phase="transient"))
        with self.assertRaises(SurfaceError):
            encode(replace(start, height=start.height[:-4]))
        with self.assertRaises(SurfaceError):
            encode(replace(start, height=start.height[:-4] + struct.pack("<f", -float("inf"))))

    def test_unmapped_ground(self):
        with Engine(dict(format="bristle-paint/2", canvas=dict(width=25, height=25),
                         brushes=dict(flat=24))) as engine:
            with self.assertRaisesRegex(UnsupportedSurface, "physically mapped ground"):
                extract(engine, painting="test", epoch="one", sequence=0, revision=0, digest="0" * 64)

    def test_committed_wire_fixture(self):
        hashes = {
            "ground": "c77beb0397b36ab6036a1510bd973d9c392825d3fa39d6a3455029d26ea8cbbf",
            "load": "8a9a01f6c7955ad45c01a53585012f08715daec380e04590f66b820cdd93a81e",
            "brush": "2b2f5ebd0ba0a9d134e98142e8ec13af4947ae7b6df0e162e3cf71c0c6432225",
            "knife": "182ac605553c45a1049ed61e43682adcac35b7cb76687ae0bc90a0256f79bb87",
            "pad": "648b378e75c4160e9d3563d6514d2d75d9a0b231b0a678cab3b3955ded3308cc",
        }
        state = None
        for sequence, (name, expected) in enumerate(hashes.items()):
            with self.subTest(frame=name):
                data = (FIXTURE / f"{name}.brsl").read_bytes()
                self.assertEqual(sha256(data).hexdigest(), expected)
                frame = decode(data)
                self.assertEqual(encode(frame), data)
                state = apply(state, frame)
                self.assertEqual(state.stamp.sequence, sequence)

        self.assertEqual(sha256(state.rgb + state.height).hexdigest(),
                         "c311a26e04ede1b12c9a69f95bacc904e7483c8eaddfe3de2cfb67f52accbe13")

    def test_live_native_roundtrip(self):
        with TemporaryDirectory() as tmp:
            # The generator checks the reconstructed planes against direct reads from this engine.
            rows = generate(Path(tmp))
            self.assertGreater(rows[2]["canvas_amount"], 0)
            self.assertGreater(rows[3]["stroke"]["displaced_volume"], 0)
            self.assertGreater(rows[4]["stroke"]["picked_up"], 0)
            self.assertLess(rows[4]["canvas_amount"], rows[3]["canvas_amount"])


if __name__ == "__main__":
    unittest.main()
