"""Replay optimizations must preserve the manifest and every packed field."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import SpooledTemporaryFile, TemporaryDirectory
import unittest
from unittest.mock import patch

from bristle_paint.relief_replay import TILE, TileWriter, _roughness_region, write_archive


class ReliefRecording(unittest.TestCase):
    def test_plane_hashes_follow_direction_changes_and_full_refreshes(self):
        width, height = 7, 4 * TILE + 1
        writer = TileWriter(BytesIO(), (width, height))
        rgb, depth, finish = (bytearray(width * height * channels) for channels in (3, 4, 1))
        writer.frame(rgb, depth, dict(phase="start"), roughness=finish)
        for i, row in enumerate((3 * TILE, 3 * TILE + 3, 2 * TILE, TILE - 1, 4 * TILE, 0, 4 * TILE), 1):
            offset = row * width + 1
            rgb[3 * offset] = depth[4 * offset] = finish[offset] = i
            region = (1, row, 1, 1) if row else None
            # A distant strip can age while the brush stays near the lower edge.
            if i == 2:
                finish[0] = 255
            writer.frame(rgb, depth, dict(phase="stroke"), roughness=finish, changed=region,
                         roughness_changed=None if i == 2 else region)
            frame = writer.previous
            for plane, key in ((rgb, "albedo_sha256"), (depth, "surface_sha256"), (finish, "roughness_sha256")):
                self.assertEqual(frame[key], sha256(plane).hexdigest())

    def test_spilled_arrays_match_in_memory_archive(self):
        size = (170, 5)
        sites = size[0] * size[1]
        rgb, heights = bytes(sites * 3), bytes(sites * 4)
        changed = (159, 2, 1, 1)
        pose = dict(name='pinceau "été"', hairs=[[.25, -.5, 1.25, 2.5, 1, .38]])

        def record(writer):
            finish = bytearray(sites)
            writer.frame(rgb, heights, dict(phase="start"), roughness=finish)
            writer.frame(rgb, heights, dict(phase="stroke-start"), roughness=finish, changed_only=True)
            finish[2 * size[0] + 159] = 42
            writer.frame(rgb, heights, dict(phase="stroke", brush=pose),
                         roughness=finish, roughness_changed=changed)
            writer.frame(rgb, heights, dict(phase="stroke-end"), roughness=finish)
            return dict(source=dict(history={}), view_xywh=[0, 0, *size], pitch_um=50.)

        packed = BytesIO()
        reference = TileWriter(packed, size)
        manifest = reference.manifest(**record(reference))
        expected = json.dumps(manifest, separators=(",", ":")) + "\n"
        self.assertEqual(manifest["frames"][1]["brush"], pose)
        self.assertNotIn("brush", manifest["frames"][2])

        # Force both lists onto disk without creating a long recording.
        def spill(**kwargs):
            return SpooledTemporaryFile(max_size=1, dir=kwargs["dir"])

        with TemporaryDirectory() as temp, patch("bristle_paint.relief_replay.SpooledTemporaryFile", spill):
            dest = Path(temp) / "take"
            # Losing disk space during a spill must leave the destination
            # available for retry, without partially published fields.
            with patch("bristle_paint.relief_replay.shutil.copyfileobj", side_effect=OSError("disk full")):
                with self.assertRaisesRegex(OSError, "disk full"):
                    write_archive(dest, size, record)
            self.assertEqual(list(Path(temp).iterdir()), [])
            receipt = write_archive(dest, size, record)
            self.assertEqual((receipt["samples"], receipt["strokes"]), (3, 1))
            self.assertEqual((dest / "manifest.json").read_bytes(), expected.encode("utf-8"))
            self.assertEqual((dest / "fields.bin").read_bytes(), packed.getvalue())
            self.assertEqual(list(Path(temp).iterdir()), [dest])

    def test_aging_anywhere_outside_brush_patch_requires_full_update(self):
        width, height = 7, 6
        previous = bytearray(width * height)
        for patch_rect in ((2, 1, 3, 4), (0, 0, 2, 2), (5, 4, 2, 2), (0, 1, width, 4), (0, 0, 0, 0)):
            x, y, w, h = patch_rect
            self.assertEqual(_roughness_region(previous, previous.copy(), width, patch_rect), (0, 0, 0, 0))
            for i in range(len(previous)):
                current = previous.copy()
                if w:
                    current[y * width + x] = 1
                current[i] = 2
                inside = x <= i % width < x + w and y <= i // width < y + h
                self.assertEqual(_roughness_region(previous, current, width, patch_rect),
                                 patch_rect if inside else None, (patch_rect, i))
