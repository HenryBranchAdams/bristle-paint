"""The viewer consumes live material, including after a mid-transfer restart."""
import base64
import csv
from http.client import HTTPConnection
import gzip
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
import zipfile

import numpy as np

from bristle_paint import Impasto
from experiments.voice.viewer import Studio, load, material
from experiments.voice.viewer.http import server


def study():
    p = Impasto(80, 61, pitch_um=80, scale=3, tooth=.24, steps=2, lateral=0,
                brushes={"ground": 14, "spark": (6, "filbert")})
    p.stroke((9, 15), (65, 18), brush="ground", color="#472325", pressure=.75, body=120)
    p.dry()
    p.stroke((16, 16), (25, 15), brush="spark", color={"white": 1}, pressure=.68, body=200)
    return p


class HairTest(unittest.TestCase):
    def test_a_single_tine_leaves_a_trace_on_the_other_side(self):
        from experiments.voice.viewer.hair import trace

        rack = {"steel": (21, "blade"), "north-light": (14, "hog")}
        with TemporaryDirectory() as work, Impasto(96, 96, pitch_um=52, scale=4,
                brushes=rack, tooth=0, grind_um=0, steps=3, _format="bristle-impasto-v3") as p:
            brush = "north-light"
            for a, b, thickness in [(.16, .31, 161), (.37, .47, 147), (.7, .79, 101)]:
                p.dip({"white": 1}, brush=brush, body=thickness, span=(a, b), yield_pa=580)
            p.stroke((31, 18), (30, 21), (28, 28), brush=brush, pressure=(.21, .41, .17),
                     turn=11, lean=.31, ms=93, shear=.22, tack=.37)
            before = p.field()
            scene = dict(skim=[[30, 13], [30, 34]], lay=[[63, 65], [67, 71]])
            out = Path(work)/"single"
            rows = trace(p, scene, out, proof=False)
            self.assertEqual(p.field(), before)
            self.assertGreater(len(rows), 1)
            self.assertGreater(max(r["on_other_tines"] for r in rows), .01)
            self.assertGreater(max(r["landed"] for r in rows), .01)
            with load(out/"blue-cuff.json.gz") as blue, load(out/"white-cuff.json.gz") as white:
                self.assertEqual(blue.surface(), white.surface())
                self.assertNotEqual(blue.surface("blue"), white.surface("blue"))
                self.assertEqual(blue.stats()["supplied"], white.stats()["supplied"])
                view = json.loads((out/"scene.json").read_text())
                studio = Studio(load(out/view["journal"]), view, out)
                self.addCleanup(studio.close)
                self.assertEqual(studio.tube, "blue")
                studio.command(dict(op="skim", version=0, points=view["skim"]))
                self.assertGreater(studio.tracer, 0)
                studio.command(dict(op="lay", version=1, points=view["lay"]))
                self.assertEqual(studio.live.journal(), blue.journal())


class ExhibitionTest(unittest.TestCase):
    def test_both_first_views_and_the_last_touches_belong_to_the_film(self):
        from experiments.voice.viewer import HERE, echo_path
        from experiments.voice.viewer.field import Field

        film = HERE.parent/"film"

        def read(path):
            return json.loads(gzip.decompress(path.read_bytes()))

        for directory in (HERE, film):
            scene = json.loads((directory/"scene.json").read_text())
            field = Field(HERE/"portrait.field", scene, directory/scene["journal"])
            self.assertEqual(sum(w*h for x, y, w, h in field.hashes), 3200*4000)
        spec = json.loads((HERE/"scene.json").read_text())["echo"]
        base = read(film/"transferred.json.gz")
        step = base["setup"]["pitch_um"]
        for side in ("in", "out"):
            journal = read(HERE/"echo"/(side+".json.gz"))
            final = journal["actions"].pop()
            self.assertEqual(journal, base)
            a, b = echo_path(spec, step, side)
            self.assertEqual(final, dict(op="lay", brush="steel", start=list(a), end=list(b),
                                         pressure=1, lean=0, ms=spec["ms"]))


class StudioTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.studio = Studio(study(), {"blade_width": 17}, temp.name)
        self.addCleanup(self.studio.close)
        p = self.studio.origin
        self.box = 0, 0, p.width, p.height
        self.skim = [[20, 5], [20, 24]]
        self.lay = [[60, 40], [57, 52]]

    def do(self, op, **kwargs):
        return self.studio.command(dict(op=op, version=self.studio.version, **kwargs))

    def test_opening_counts_real_actions_and_only_reuses_exact_cache(self):
        p = self.studio.origin
        root = self.studio.directory
        source = root / "portrait.json.gz"
        source.write_bytes(gzip.compress(json.dumps(p.journal()).encode()))
        progress = []

        def opening(_label, count, total):
            if count is not None:
                progress.append((count, total))

        with load(source, cache_dir=root, progress=opening) as cold:
            self.assertEqual(cold.field(), p.field())
        self.assertEqual(progress, [(1, 3), (2, 3), (3, 3)])
        progress.clear()
        with load(source, cache_dir=root, progress=opening) as warm:
            self.assertEqual(warm.field(), p.field())
        self.assertEqual(progress, [])
        cache, = root.glob("*.wet")
        with p.fork() as edited:
            edited.dry()
            edited.checkpoint(cache)
        prior = cache.read_bytes()
        with self.assertWarnsRegex(UserWarning, "mismatched cache"):
            with load(source, cache_dir=root, progress=opening) as replayed:
                self.assertEqual(replayed.field(), p.field())
        self.assertEqual(cache.read_bytes(), prior)
        self.assertEqual(progress, [(1, 3), (2, 3), (3, 3)])

    def test_material_rectangles_reassemble_exactly(self):
        p = self.studio.origin
        z, rgba, trace = unpack(material(p, self.box, "white"), self.box)
        for rect in [(31, 20, 72, 49), (52, 21, 38, 70), (0, 0, 1, 2), (198, 143, 42, 40)]:
            i, j, w, h = rect
            for plane, cropped in zip((z, rgba, trace), unpack(material(p, rect, "white"), rect), strict=True):
                np.testing.assert_array_equal(cropped, plane[j:j+h, i:i+w])
        # Display encoding is bounded. No edited image ever returns to the panel.
        with p.plate(lateral=0) as plate:
            np.testing.assert_allclose(z.ravel(), plate.surface("elevation"), atol=1e-5)
            for k, channel in enumerate(("red", "green", "blue", "alpha")):
                d = rgba[:, :, k].ravel().astype(float)/255
                if k < 3:
                    d = d**2
                np.testing.assert_allclose(d, plate.surface(channel), atol=1/255)
        self.assertGreater(trace.max(), 10)
        self.assertEqual(p.revision, 3)

    def test_read_only_field_matches_every_cell_and_rejects_an_edited_history(self):
        from experiments.voice.viewer.field import Field, rearrange, store

        data = os.urandom(8193*9)
        self.assertEqual(rearrange(rearrange(data), decode=True), data)
        s = self.studio
        scene = dict(blade_width=17)
        journal = s.directory/"journal.json.gz"
        journal.write_bytes(gzip.compress(json.dumps(s.origin.journal()).encode()))
        path = s.directory/"surface.field"
        store(s.origin, scene, path)
        f = Field(path, scene, journal)
        f.verify(s)
        self.assertEqual(f.read(self.box), material(s.origin, self.box, "white"))
        with self.assertRaises(ValueError):
            f.read((1, 2, 5, 8))
        with self.assertRaisesRegex(ValueError, "scene"):
            Field(path, dict(scene, blade_width=12), journal)
        self.do("skim", points=self.skim)
        with self.assertRaisesRegex(ValueError, "surface"):
            f.verify(s)
        self.do("save")
        with self.assertRaisesRegex(ValueError, "journal"):
            Field(path, scene, s.saved)

    def test_clean_knife_restart_and_reuse(self):
        s = self.studio
        original = material(s.origin, self.box, s.tube)
        self.do("fork")
        source = s.state()["ledger"]
        lifted = self.do("skim", points=self.skim)
        self.assertGreater(lifted["knife"], .001)
        self.assertAlmostEqual(lifted["knife"], lifted["tracer"], places=6)
        self.assertAlmostEqual(lifted["knife"], source["wet"]-lifted["ledger"]["wet"], places=6)
        self.assertEqual(material(s.origin, self.box, s.tube), original)
        self.assertNotEqual(material(s.live, self.box, s.tube), original)
        self.do("save")
        name = s.saved
        charge = s.live.filaments(s.knife, tube=s.tube)
        deposited = self.do("lay", points=self.lay)
        patch = s.probe((59, 46))
        self.assertGreater(patch["wet"], 0)
        self.assertEqual(s.probe((59, 46), original=True)["wet"], 0)
        self.assertEqual(source["supplied"], deposited["ledger"]["supplied"])
        self.assertGreater(deposited["last"]["volume"], lifted["knife"]*.6)
        self.assertAlmostEqual(lifted["knife"]-deposited["knife"], deposited["last"]["volume"], places=6)
        self.assertAlmostEqual(source["wet"], deposited["ledger"]["wet"]+deposited["knife"], places=6)
        after = s.live.field()
        self.do("reopen")
        self.assertEqual(s.live.filaments(s.knife, tube=s.tube), charge)
        self.do("lay", points=self.lay)
        self.assertEqual(s.live.field(), after)
        with Impasto.load(name) as cold:
            cold.lay(*self.lay, brush=s.knife)
            self.assertEqual(cold.field(), after)
            self.assertEqual(cold.stats(), s.live.stats())
        self.do("save")
        self.assertNotEqual(name, s.saved)
        assert s.saved is not None
        path = s.saved.with_suffix(".json.gz")
        path.write_bytes(gzip.compress(s.saved.read_bytes()))
        with load(path) as cold:
            self.assertEqual(cold.field(), after)
        self.do("paint", width=6, points=[[55, 43], [64, 48]], color="#983133")
        red = s.live.field()
        self.assertNotEqual(red, after)
        self.do("undo")
        self.assertEqual(s.live.field(), after)
        self.do("reopen")
        self.assertEqual(s.live.field(), after)
        self.do("paint", width=6, points=[[55, 43], [64, 48]], color="#983133")
        self.assertEqual(s.live.field(), red)

    def test_repeat_a_custom_transfer_of_a_new_mark(self):
        s = self.studio
        self.do("paint", points=[[55, 39], [63, 39]], color="#a47643", width=6)
        before = s.live.field()
        self.do("bookmark", skim=[[59, 30], [59, 49]], lay=[[42, 29], [39, 37]],
                pressure=.97, width=12, clearance_um=0)
        self.do("repeat")
        self.assertEqual(s.live.field(), before)

        def transfer():
            assert s.route is not None
            self.do("skim", points=s.route["skim"], width=12)
            self.assertGreater(s.on_knife, 0)
            self.do("lay", points=s.route["lay"], pressure=s.route["lay_pressure"], width=12)
            self.do("save")
        transfer()
        after = s.live.field()
        self.assertNotEqual(before, after)
        self.do("before")
        self.assertEqual(s.live.field(), before)
        self.do("reopen")
        self.assertEqual(s.live.field(), after)
        self.do("repeat")
        transfer()
        self.assertEqual(s.live.field(), after)
        self.do("reset_route")
        self.assertIsNone(s.route)

    def test_echo_forks_one_saved_heel_and_exports_each_alternative(self):
        from experiments.voice.viewer import echo_path

        s = self.studio
        spec = dict(centre=[20, 15], spacing_um=500, length_um=52, ms=21)
        s.echo_spec, s.scene["lay"] = spec, [[60, 40], [59, 49]]
        self.do("skim", points=self.skim)
        self.do("lay", points=s.scene["lay"])
        self.do("save", arm_echo=True)
        start = self.do("reopen")
        self.assertEqual(start["echo"]["position"], "bare")
        self.assertGreater(start["knife"], 0)
        source = s.live.field()
        supplied = s.ledger["supplied"]
        results = []
        for side in ("in", "out", "in"):
            state = self.do("echo", position=side)
            self.assertEqual(state["echo"]["initial"], start["knife"])
            self.assertEqual(state["last"]["volume"], start["echo"]["prediction"][side])
            self.assertLess(state["knife"], start["knife"])
            self.assertEqual(state["ledger"]["supplied"], supplied)
            with Impasto.load(s.directory/state["echo"]["source"]) as cold:
                path = echo_path(spec, cold.scale*cold.pitch_um, side)
                cold.lay(*path, brush=s.knife, ms=21)
                self.assertEqual(s.live.field(), cold.field())
                self.assertEqual(s.live.filaments(s.knife), cold.filaments(s.knife))
                self.assertEqual(json.dumps(s.live.journal()), json.dumps(cold.journal()))
            with Impasto.load(s.saved) as export:
                self.assertEqual(export.field(), s.live.field())
            results.append(s.live.field())
        self.assertNotEqual(results[0], results[1])
        self.assertEqual(results[0], results[2])
        self.do("echo", position="bare")
        self.assertEqual(s.live.field(), source)
        self.assertEqual(s.on_knife, start["knife"])
        self.do("lay", points=self.lay)
        with self.assertRaisesRegex(ValueError, "transfer"):
            self.do("echo", position="out")

    def test_pinned_residue_does_not_offer_empty_touches(self):
        s = self.studio
        s.scene["lay"] = self.lay
        s.echo_spec = dict(centre=[20, 15], spacing_um=500, length_um=52, ms=21)
        self.do("skim", points=self.skim)
        self.do("lay", points=self.lay)
        self.assertGreater(s.on_knife, 0)
        self.assertIsNone(self.do("save", arm_echo=True)["echo"])

    def test_trace_direct_colour_without_inventing_a_tube(self):
        panel = self.studio.origin.fork()
        panel.dry()
        panel.wipe("spark")
        panel.stroke((16, 16), (25, 15), color="#d2130c", brush="spark", pressure=.7, body=180)
        self.assertFalse(any(panel.surface("red")))
        self.assertFalse(any(panel.surface("white")))
        scene = dict(blade="thread", blade_width=17, tube="paint", skim=self.skim, lay=self.lay)
        s = Studio(panel, scene, self.studio.directory)
        self.addCleanup(s.close)
        _, _, trace = unpack(material(panel, self.box, s.tube), self.box)
        self.assertGreater(trace.max(), 10)
        point = s.probe((20, 16))
        self.assertAlmostEqual(point["wet"], point["tracer"])
        cut = s.command(dict(version=0, op="skim", points=self.skim))
        self.assertGreater(cut["tracer"], 0)
        self.assertAlmostEqual(cut["tracer"], cut["knife"])
        laid = s.command(dict(version=1, op="lay", points=self.lay))
        self.assertAlmostEqual(cut["tracer"], laid["tracer"]+laid["last"]["volume"])

    def test_named_spring_uses_independent_profiles_through_restart(self):
        scene = dict(blade="point", blade_width=17, head="spring",
                     skim=self.skim, lay=self.lay, clearance_um=[4, 1, 0, 3],
                     skim_pressure=[.7, 1, .9], skim_lean=[-.2, .3],
                     lay_pressure=[.94, 1, .87], lay_lean=[-.61, .45])
        for installed in (True, False):
            panel = self.studio.origin.fork()
            if installed:
                panel.brush("point", 17, "spring")
            s = Studio(panel, scene, self.studio.directory)
            self.addCleanup(s.close)
            with panel.fork() as ref:
                if not installed:
                    ref.brush("point", 17, "spring")
                for name in ("skim", "lay"):
                    opts = dict(pressure=s.scene[name+"_pressure"], lean=s.scene[name+"_lean"])
                    if name == "skim":
                        opts["clearance_um"] = s.scene["clearance_um"]
                    state = s.command(dict(op=name, version=s.version, points=s.scene[name], frames=8, **opts))
                    self.assertGreater(state["last"]["volume"], 0)
                    getattr(ref, name)(*s.scene[name], brush="point", **opts)
                    s.command(dict(op="save", version=s.version))
                    s.command(dict(op="reopen", version=s.version))
                    self.assertEqual(ref.field(), s.live.field())
                    self.assertEqual(ref.filaments("point"), s.live.filaments("point"))

    def test_continue_from_verified_prefix_with_new_tools(self):
        s = self.studio
        original = s.directory/"original.wet"
        s.origin.checkpoint(original)
        self.do("skim", points=self.skim, width=11)
        self.do("save")
        with load(s.saved, base=original) as q:
            # Persistence encodes coordinate tuples as JSON arrays.
            self.assertEqual(json.dumps(q.journal()), json.dumps(s.live.journal()))
            self.assertEqual(q.field(), s.live.field())
            self.assertEqual(q.filaments(s.knife), s.live.filaments(s.knife))
        other = s.directory/"another.wet"
        with s.origin.fork() as p:
            p.dry()
            p.checkpoint(other)
        with self.assertRaisesRegex(ValueError, "prefix"):
            load(s.saved, base=other)

    def test_export_custom_scene_from_dirty_fork(self):
        s = self.studio
        self.do("skim", points=self.skim, width=11)
        charge = s.on_knife
        self.assertGreater(charge, 0)
        self.do("paint", points=[[55, 39], [63, 39]], color="#a47643", width=6)
        self.do("bookmark", skim=[[59, 30], [59, 49]], lay=[[42, 29], [39, 37]],
                pressure=.94, skim_pressure=.89, width=11, clearance_um=3)
        self.assertEqual(charge, s.on_knife)
        self.do("repeat")
        self.do("wipe")
        assert s.route is not None
        self.do("skim", points=s.route["skim"], width=11, clearance_um=3, pressure=.89)
        self.do("lay", points=s.route["lay"], width=11, pressure=.94)
        self.do("save")
        with zipfile.ZipFile(io.BytesIO(s.route_archive())) as archive:
            scene = json.loads(archive.read(s.route_file.name))
            start = json.loads(archive.read(scene["journal"]))
        self.assertTrue(scene["custom"])
        self.assertIsNone(scene["first_clearance_um"])
        # Replay entirely from the download, including the initial charge
        # and the wipe on the fork. No access to the old session.
        with Impasto.replay(start) as cold:
            brush = scene["blade"]
            self.assertEqual(cold.stats()["brushes"][brush], 0)
            cold.skim(*scene["skim"], brush=brush, clearance_um=scene["clearance_um"],
                      pressure=scene["skim_pressure"])
            cold.lay(*scene["lay"], brush=brush, pressure=scene["lay_pressure"])
            self.assertEqual(cold.field(), s.live.field())
            self.assertEqual(cold.journal(), s.live.journal())
            self.assertEqual(cold.filaments(brush), s.live.filaments(brush))

    def test_live_sweep_exposes_real_cells_not_extra_gestures(self):
        s = self.studio
        with s.origin.fork() as reference:
            reference.brush("voice / knife 17.0000", 17, "blade")
            for op, points in [("skim", self.skim), ("lay", self.lay)]:
                result = self.do(op, points=points, frames=16)
                getattr(reference, op)(*points, brush="voice / knife 17.0000")
                self.assertEqual(reference.field(), s.live.field())
                self.assertEqual(reference.journal(), s.live.journal())
                observations = result["observations"]
                self.assertEqual(len(observations), 16)
                self.assertEqual([x["index"] for x in observations], list(range(1, 17)))
                self.assertGreater(len({x.get("data") for x in observations}), 3)
                self.assertGreater(len({sum(a for a, _ in x["load"]) for x in observations}), 3)
                end = observations[-1]
                self.assertEqual(base64.b64decode(end["data"]), material(s.live, end["rect"], s.tube))

    def test_checkpoint_continues_on_a_loaded_blade(self):
        s = self.studio
        self.do("skim", points=self.skim)
        path = s.directory / "on-edge.wet"
        s.live.checkpoint(path)
        p = Studio(load(path), s.scene, s.directory)
        try:
            self.assertEqual(p.on_knife, s.on_knife)
            p.command(dict(op="lay", points=self.lay, version=0))
            self.do("lay", points=self.lay)
            self.assertEqual(s.live.field(), p.live.field())
        finally:
            p.close()

    def test_face_to_face_transfer_invalidates_both_sheets(self):
        s = self.studio
        self.do("paint", points=[[49, 42], [62, 44]], color="#a47643", width=6)
        before = s.live.field()
        supplied = s.ledger["supplied"]
        with self.assertRaises(ValueError):
            self.do("fold", rect=[8, 5, 24, 20], at=[15, 8])
        state = self.do("fold", rect=[8, 5, 24, 20], at=[44, 34], axis="x", pressure=.62, peel=25)
        self.assertGreater(state["last"]["to_source"], 0)
        self.assertGreater(state["last"]["to_target"], 0)
        self.assertEqual(state["ledger"]["supplied"], supplied)
        self.assertEqual(state["patches"], [(24, 15, 72, 60), (132, 102, 72, 60)])
        after = s.live.field()
        self.assertNotEqual(before, after)
        self.do("save")
        self.do("undo")
        self.assertEqual(s.live.field(), before)
        self.assertEqual(self.do("reopen")["last"], state["last"])
        self.assertEqual(s.live.field(), after)

    def test_only_dirty_rectangles_are_needed(self):
        s = self.studio
        planes = unpack(material(s.origin, self.box, s.tube), self.box)
        cached = [plane.copy() for plane in planes]
        actions = [
            ("skim", {"points": self.skim}),
            ("save", {}),
            ("lay", {"points": self.lay}),
            ("skim", {"points": self.lay[::-1]}),
            ("lay", {"points": [[23, 21], [15, 12]]}),
            ("paint", {"points": [[21, 13], [57, 46]], "width": 5, "color": "#7d6852"}),
            ("paint", {"points": [[60, 44], [23, 14]], "width": 5}),
            ("fold", {"rect": [7, 6, 25, 20], "at": [40, 32]}),
            ("undo", {}),
            ("reopen", {}),
            ("fork", {}),
        ]
        for op, kwargs in actions:
            state = self.do(op, **kwargs)
            for box in state["patches"]:
                i, j, w, h = box
                patch = unpack(material(s.live, box, s.tube), box)
                for layer, part in zip(cached, patch, strict=True):
                    layer[j:j+h, i:i+w] = part
            exact = unpack(material(s.live, self.box, s.tube), self.box)
            for layer, ref in zip(cached, exact, strict=True):
                np.testing.assert_array_equal(layer, ref, err_msg=f"stale display after {op}")

    def test_http_stale_edit_and_invalid_rectangle(self):
        with server(None, ("127.0.0.1", 0)) as live:
            task = Thread(target=live.serve_forever, kwargs={"poll_interval": .05})
            task.start()
            c = HTTPConnection("127.0.0.1", live.server_port, timeout=3)
            try:
                def request(url, status, data=None):
                    headers = {"Content-Type":"application/json", "X-Voice":"edit"}
                    c.request("POST" if data else "GET", url, data, headers)
                    reply = c.getresponse()
                    self.assertEqual(reply.status, status)
                    return reply.read()
                live.opening = dict(label="Replaying the journal", count=2, total=3)
                self.assertEqual(json.loads(request("/api/state", 200))["opening"], live.opening)
                request("/api/material?version=0&rect=7,8,17,10", 503)
                request("/api/edit", 503, json.dumps({"version":0, "op":"fork"}))
                from experiments.voice.viewer.field import Field, store
                source = self.studio.directory/"journal.json"
                self.studio.origin.save(source)
                path = source.with_suffix(".field")
                scene = dict(blade_width=17)
                store(self.studio.origin, scene, path)
                live.field = Field(path, scene, source)
                self.assertEqual(json.loads(request("/api/state", 200))["replay"], live.opening)
                rect = ",".join(str(x) for x in self.box)
                self.assertEqual(request("/api/material?version=0&field=1&rect="+rect, 200),
                                 material(self.studio.origin, self.box, "white"))
                request("/api/material?version=0&field=1&rect=7,8,17,10", 400)
                request("/api/edit", 503, json.dumps({"version":0, "op":"fork"}))
                live.field.verify(self.studio)
                live.studio = self.studio
                self.assertEqual(json.loads(request("/api/state", 200))["version"], 0)
                self.assertTrue(json.loads(request("/api/state", 200))["verified"])
                self.assertEqual(len(request("/api/material?version=0&rect=7,8,17,10", 200)), 9*170)
                request("/api/material?version=0&rect=7,-8,17,10", 400)
                gesture = json.dumps({"version":0, "op":"skim", "points":self.skim})
                request("/api/edit", 200, gesture)
                request("/api/edit", 400, gesture)
                request("/api/material?version=0&rect=7,8,17,10", 409)
                request("/api/edit", 400, json.dumps({"version":1, "op":"lay", "points":[[1,2],[3,999]]}))
                self.assertEqual(self.studio.live.revision, self.studio.origin.revision+1)
                request("/api/transfer.zip", 404)
                self.do("bookmark", skim=self.skim, lay=self.lay, pressure=1, width=17, clearance_um=0)
                bundle = request("/api/transfer.zip", 200)
                self.assertEqual(bundle, self.studio.route_archive())
            finally:
                c.close()
                live.shutdown()
                task.join()


def unpack(blob, rect):
    _, _, w, h = rect
    n = w*h
    return (np.frombuffer(blob, "<f4", n).reshape(h, w),
            np.frombuffer(blob, "u1", 4*n, 4*n).reshape(h, w, 4),
            np.frombuffer(blob, "u1", n, 8*n).reshape(h, w))


@unittest.skipUnless(os.environ.get("BRISTLE_FILM"), "opt-in ffmpeg/Pillow take")
class FilmTest(unittest.TestCase):
    def test_take_repeats_from_its_own_material_history(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            scene = dict(journal="first.json", blade_width=18, first_clearance_um=10,
                         skim=[[21, 9], [21, 29]],
                         lay=[[51, 71], [55, 79]], capture=dict(width=240, fps=2, samples=1))
            (root/"scene.json").write_text(json.dumps(scene))
            with Impasto(80, 100, pitch_um=80, scale=2, brushes={"round": 6}) as p:
                p.stroke((13, 19), (61, 14), color="#5d3c28", pressure=.8, brush="round")
                p.dry()
                p.stroke((18, 20), (23, 19), color={"white": 1}, pressure=.7, brush="round")
                p.save(root/"first.json")

            def film(source, out):
                subprocess.run([sys.executable, "-m", "experiments.voice.viewer.film",
                                "--scene", str(source/"scene.json"), "--out", str(out),
                                "--fast-restart", "--stills"], check=True, stdout=subprocess.PIPE)

            first, second = root/"a", root/"b"
            film(root, first)
            film(first, second)
            for name in ("frames.csv", "mass.csv", "original.json.gz", "crest.json.gz",
                         "charged.json.gz", "transferred.json.gz"):
                self.assertEqual((first/name).read_bytes(), (second/name).read_bytes())
            plates = first/"plates"
            self.assertEqual(next(plates.glob("*-exposed.png")).read_bytes(),
                             next(plates.glob("*-restored.png")).read_bytes())
            self.assertEqual(len(list(plates.glob("*-skim.png"))), 2)
            with (first/"mass.csv").open(newline="") as f:
                start, crest, charged, laid = csv.DictReader(f)
            self.assertEqual(start["supplied_nL"], laid["supplied_nL"])
            self.assertGreater(float(crest["tracer_on_knife_nL"]), 0)
            self.assertGreater(float(charged["tracer_on_knife_nL"]), float(crest["tracer_on_knife_nL"]))
            self.assertLess(float(charged["tracer_on_panel_nL"]), 1e-6)
            self.assertGreater(float(laid["tracer_on_panel_nL"]), 0)
            with (first/"frames.csv").open(newline="") as f:
                count = sum(1 for _ in csv.DictReader(f))
            probe = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=nb_frames",
                                             "-of", "json", str(first/"take.mp4")])
            self.assertEqual(int(json.loads(probe)["streams"][0]["nb_frames"]), count)


@unittest.skipUnless(os.environ.get("BRISTLE_WEBGL"), "opt-in Playwright/Chromium test")
class ViewerInteraction(unittest.TestCase):
    def test_light_is_live_while_material_is_opening(self):
        from playwright.sync_api import sync_playwright
        from experiments.voice.viewer.field import Field, store

        scene = dict(title="Still wet", blade_width=12, skim=[[20, 6], [20, 24]], lay=[[59, 38], [58, 47]],
                     echo=dict(centre=[20, 15], spacing_um=500, length_um=52, ms=21))
        with TemporaryDirectory() as out, study() as panel, sync_playwright() as pw:
            studio = Studio(panel, scene, out)
            self.addCleanup(studio.close)
            source, cache = Path(out)/"study.json", Path(out)/"study.field"
            panel.save(source)
            store(panel, scene, cache)
            with server(None, ("127.0.0.1", 0)) as live:
                live.field = Field(cache, scene, source)
                task = Thread(target=live.serve_forever, kwargs={"poll_interval": .05})
                task.start()
                try:
                    browser = pw.chromium.launch(executable_path=shutil.which("chromium"),
                                                 args=["--enable-unsafe-swiftshader"])
                    page = browser.new_page(viewport={"width": 760, "height": 600})
                    page.goto(f"http://127.0.0.1:{live.server_port}/?tempo=8")
                    page.wait_for_selector("body.replaying")
                    page.wait_for_selector('#panel[aria-busy="false"]')
                    first = page.locator("#panel").screenshot()
                    self.assertFalse(page.locator("#tools").is_visible())
                    page.locator("#graze").click()
                    page.wait_for_function("document.getElementById('elevation').value==='9'")
                    page.wait_for_selector('#panel[aria-busy="false"]')
                    self.assertNotEqual(page.locator("#panel").screenshot(), first)
                    page.locator("#play").click()
                    self.assertIn("Cancel", page.locator("#play").inner_text())
                    self.assertIs(studio.live, panel)
                    live.field.verify(studio)
                    live.studio = studio
                    page.wait_for_selector("#stop", state="visible")
                    page.wait_for_selector("#stop", state="hidden", timeout=120_000)
                    self.assertEqual(studio.live.revision, panel.revision+2)
                    self.assertIsNotNone(studio.saved)
                    self.assertTrue(page.locator("#echo").is_visible())
                    page.locator('[data-echo="out"]').click()
                    page.wait_for_selector("body.busy", state="detached")
                    self.assertEqual(studio.live.revision, panel.revision+3)
                    with page.expect_download() as export:
                        page.locator("#echo-export").click()
                    assert studio.saved is not None
                    self.assertEqual(export.value.path().read_bytes(), studio.saved.read_bytes())
                    self.assertIn("white", page.locator("#remaining").inner_text())
                    page.locator('[data-echo="bare"]').click()
                    page.wait_for_selector("body.busy", state="detached")
                    self.assertEqual(studio.live.revision, panel.revision+2)
                    self.assertFalse(page.locator("#error").text_content())
                    browser.close()
                finally:
                    live.shutdown()
                    task.join()

    def test_custom_mark_interrupted_load_and_reciprocal_print(self):
        from playwright.sync_api import sync_playwright
        from experiments.voice.viewer.verify import play, session

        scene = dict(title="Wet study", blade_width=12, skim=[[20, 6], [20, 24]],
                     lay=[[59, 38], [56, 51]],
                     print=dict(rect=[8, 5, 24, 20], at=[44, 34], axis="x", pressure=.55),
                     reveal=dict(start=[56, 34], end=[56, 54], focus=[56, 44], clearance_um=5))
        with TemporaryDirectory() as out, study() as panel, sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"),
                                         args=["--enable-unsafe-swiftshader"])
            with session(browser, panel, scene, Path(out)) as (page, url, studio):
                page.set_viewport_size({"width": 930, "height": 660})
                page.goto(url + "?tempo=8")
                page.wait_for_selector("#opening", state="hidden")

                # A ridge entirely outside this crop disappeared on the
                # fork. Only its old shadow should reach the viewing window.
                self.assertEqual(page.evaluate("""async () => {
                    const {section}=await import('./section.js');
                    const surface={
                        args:{panel:[180,40],ceiling:1},
                        comparisons:new Map([[1,1]]), original:false,
                        cell:(x,y,old)=>old && x<40 ? 20 : 1,
                    };
                    const camera={cx:80,cy:20,pixel:1,w:50,h:20};
                    return [0,180].map(azimuth=>{
                        const q=section(surface,camera,{azimuth,elevation:10});
                        return [q.change,q.exposed/q.length,q.shaded];
                    });
                }"""), [[0, 0, 0], [0, 1, 0]])

                def click(selector):
                    page.locator(selector).click()
                    page.wait_for_selector("body.busy", state="detached")

                def gesture(start, end):
                    box = page.locator("#panel").bounding_box()
                    k = min(box["width"]/80, box["height"]/61)*.96

                    def project(x, y):
                        return (box["x"]+box["width"]/2+(x-40)*k,
                                box["y"]+box["height"]/2+(y-30.5)*k)
                    page.mouse.move(*project(*start))
                    page.mouse.down()
                    page.mouse.move(*project(*end), steps=4)
                    page.mouse.up()
                    page.wait_for_selector("body.busy", state="detached")

                # Add a wet mark away from the scene's designated source.
                click('[data-tool="paint"]')
                gesture((49, 38), (64, 41))
                before = studio.live.field()
                click("#choose")
                gesture((55, 29), (55, 50))
                gesture((40, 45), (43, 33))
                self.assertEqual(studio.live.field(), before)
                with page.expect_download() as transfer:
                    page.locator("#export").click()
                with zipfile.ZipFile(transfer.value.path()) as archive:
                    self.assertEqual(archive.read(studio.route_file.name), studio.route_file.read_bytes())
                play(page)
                once = studio.live.field()
                self.assertNotEqual(once, before)
                play(page)
                self.assertEqual(studio.live.field(), once)
                click("#reset-route")
                click("#fork")

                click('[data-tool="skim"]')
                gesture((20, 6), (20, 24))
                self.assertGreater(studio.on_knife, 0)
                click("#save")
                gesture((59, 37), (56, 51))
                deposition = studio.live.field()
                click("#reopen")
                click('[data-tool="lay"]')
                gesture((59, 37), (56, 51))
                self.assertEqual(studio.live.field(), deposition)
                click("#undo")
                click("#wipe")
                self.assertIsNone(studio.knife)

                click("#fork")
                click('[data-tool="fold"]')
                gesture((8, 5), (32, 25))
                gesture((56, 44), (56, 44))
                self.assertGreater(studio.last_move["to_target"], 0)
                click("#impression")
                self.assertGreater(studio.last_move["to_target"], 0)
                self.assertEqual(studio.live.revision, panel.revision+1)
                proof = studio.live.field()
                play(page, "#reveal")
                self.assertGreater(studio.on_knife, 0)
                click("#undo")
                self.assertEqual(studio.live.field(), proof)
                self.assertTrue(page.locator("#reveal").is_visible())
                self.assertFalse(page.locator("#error").text_content())
            browser.close()
