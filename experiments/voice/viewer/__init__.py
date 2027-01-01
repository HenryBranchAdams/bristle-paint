"""A local, single-painting studio. All physical edits happen in Impasto."""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import re
import secrets
import time
import warnings
import zipfile

import numpy as np

from bristle_paint import Impasto, pigments

HERE = Path(__file__).parent
MAX_CELLS = 1_500_000
KNIFE = "voice / knife"
BRUSH = "voice / brush"
DAY = dict(azimuth=230, elevation=55, radius=20, gloss=.28, fill=.62, exposure=0)
RAKE = dict(azimuth=203, elevation=9, radius=3, gloss=.54, fill=.5, exposure=0)


def _continue(panel, journal):
    # A new brush may have been installed after the checkpoint. Restore
    # only absent heads; resume checks every existing head and action.
    for name, head in journal["setup"]["brushes"].items():
        if name not in panel.brushes:
            panel.brush(name, *head)
    panel.resume(journal)


def load(path, scale=None, *, cache_dir=None, progress=None, base=None):
    """Read one whole panel. Only reuse a cache of this exact journal."""
    def status(label, completed=None, total=None):
        if progress:
            progress(label, completed, total)

    if Path(path).suffix == ".wet":
        if scale is not None or base is not None:
            raise ValueError("Use a journal to change scale or continue from an earlier checkpoint")
        status("Opening the wet panel")
        return Impasto.restore(path)
    data = Path(path).read_bytes()
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    journal = json.loads(data)
    if base is not None:
        if scale is not None:
            raise ValueError("A starting checkpoint fixes the material scale")
        status("Verifying the starting panel")
        p = Impasto.restore(base)
        try:
            _continue(p, journal)
        except BaseException:
            p.close()
            raise
        return p
    cache = None
    if cache_dir:
        key = hashlib.sha256(data).hexdigest()
        cache = Path(cache_dir) / f"{key}.{scale or 'original'}.wet"
        if cache.exists():
            status("Verifying the wet cache")
            try:
                p = Impasto.restore(cache)
            except (ValueError, RuntimeError, OSError) as exc:
                warnings.warn(f"Cannot use {cache} ({exc}). Replaying the journal", stacklevel=2)
            else:
                expected = journal
                if scale is not None:
                    expected = dict(journal, setup=dict(journal["setup"], scale=scale))
                if p.journal() == expected:
                    return p
                p.close()
                warnings.warn(f"Ignoring mismatched cache {cache}. Replaying the journal", stacklevel=2)
            cache = None  # Leave pre-existing files alone.

    status("Preparing the panel")
    options = {}
    if progress:
        total = len(journal["actions"])
        options["observe"] = lambda n: status("Replaying the journal", n, total)
    panel = Impasto.replay(journal, scale=scale, **options)
    if cache is not None:
        try:
            status("Saving the wet cache")
            cache.parent.mkdir(exist_ok=True, parents=True)
            panel.checkpoint(cache)
        except (ValueError, OSError) as exc:
            warnings.warn(f"Cannot save the optional wet cache ({exc})", stacklevel=2)
    return panel


def _box(panel, rect):
    x, y, w, h = rect
    if (min(x, y) < 0 or min(w, h) < 1 or x+w > panel.width or y+h > panel.height
            or w*h > MAX_CELLS):
        raise ValueError("Invalid material region")
    return x, y, w, h


def plane_name(tracer):
    # Direct RGB mixtures have no named pigment tube. Their total wet
    # volume can still be read exactly, including the steel and buried oil.
    return "wet_um" if tracer == "paint" else tracer


def material(panel, rect, tube):
    """Little-endian float height in cell units, RGBA8 and R8 tracer.

    Quantization is confined to the display cache. RGB is square-root
    encoded linear albedo. A is the GGX alpha, not opacity. Tracer
    encodes sqrt(wet tube thickness / 300 µm), clipped at 300 µm.
    """
    box = _box(panel, rect)
    fields = np.asarray(panel.field(crop=box, lateral=0)).reshape(-1, 5)
    z = np.asarray(fields[:, 4] / panel.pitch_um, dtype="<f4")
    rgba = np.clip(fields[:, :4], 0, 1)
    np.sqrt(rgba[:, :3], out=rgba[:, :3])
    rgba = (rgba * 255 + .5).astype("u1")
    tube_um = np.asarray(panel.surface(plane_name(tube), crop=box))
    trace = (np.sqrt(np.clip(tube_um / 300, 0, 1)) * 255 + .5).astype("u1")
    return b"".join((z.tobytes(), rgba.tobytes(), trace.tobytes()))


def _check(value, low, high):
    if not isinstance(value, (float, int)) or not low <= value <= high:
        raise ValueError(f"Expected a number between {low:g} and {high:g}")
    return value


def _tool(base, width):
    return f"{base} {width:.4f}"


def _control(values, low, high):
    if isinstance(values, (list, tuple)):
        if not 2 <= len(values) <= 8192:
            raise ValueError("A spring profile needs two to 8192 samples")
        return [_check(v, low, high) for v in values]
    return _check(values, low, high)


def echo_path(spec, step_um, position):
    """Two short wrist motions measured from a common centre."""
    x, y = spec["centre"]
    x += {"in": -1, "out": 1}[position]*spec["spacing_um"]/(2*step_um)
    half = spec["length_um"]/(2*step_um)
    return (x-half, y), (x+half, y)


class Studio:
    """Keep an immutable source, one working fork and durable full journals.

    The rectangles are invalidations for the renderer, never simulation
    boundaries. A saved branch can also be opened cold with Impasto.load().
    """

    def __init__(self, original, scene, directory):
        self.origin = self.live = original
        self.directory = Path(directory)
        self.scene = self._scene(scene)
        journal = original.journal()
        rack = journal["setup"]
        self.initial_op = journal["actions"][-1]["op"] if journal["actions"] else None
        self.last_op = self.initial_op
        historical = rack["palette"] == "revigo"
        self.tube = scene.get("tube", "lead" if historical else "white")
        if "tube" in scene:
            tubes = pigments.TUBES if historical else ("red", "yellow", "blue", "umber", "white")
            if self.tube != "paint" and self.tube not in tubes:
                raise ValueError("Choose a tracer tube from this painting's palette or all paint")
            self.scene["tube"] = self.tube
        self.named = scene.get("blade", "steel")
        blade = rack["brushes"].get(self.named)
        edges = ("blade", "spring")
        self.named_width = blade[0] if blade and blade[1] in edges else None
        if not blade and "blade" in scene:
            self.named_width = self.scene["blade_width"]
        self.head = scene.get("head", blade[1] if self.named_width and blade else "blade")
        if self.head not in edges or ("head" in scene and blade and self.head != blade[1]):
            raise ValueError("Choose a matching blade or spring head")
        if self.head != "blade":
            self.scene["head"] = self.head
        for key in ("skim_lean", "lay_lean"):
            if key in scene:
                self.scene[key] = _control(scene[key], -1, 1)
        self.saved = None
        self.echo_spec = scene.get("echo")
        self.echo_source = None
        self.route = None
        self.version = 0
        self.changed = []
        self.last_move = None
        self._read_ledger()

    def _scene(self, s: dict) -> dict:
        p = self.origin
        w, h = p.width / p.scale, p.height / p.scale
        length = min(w, h) * .016
        if any(not (0 <= x <= w and 0 <= y <= h)
               for op in ("skim", "lay") for x, y in s.get(op, [])):
            # A journal override can have quite different dimensions.
            # Centre a first cut on its thickest wet cell.
            best, cx, cy = 0., w/2, h/2
            rows = max(1, MAX_CELLS // p.width)
            for y in range(0, p.height, rows):
                box = 0, y, p.width, min(rows, p.height-y)
                wet = np.asarray(p.surface("wet_um", crop=box))
                i = int(wet.argmax())
                if wet[i] > best:
                    best = wet[i]
                    cx, cy = ((i % p.width)+.5)/p.scale, (y+i//p.width+.5)/p.scale
            s = {"title": "Wet study", "labels": ["Source", "Landing"],
                 "skim": [[cx, max(0, cy-length)], [cx, min(h, cy+length)]]}
        return dict(
            title=s.get("title", "Voice"),
            lamp={**DAY, **s.get("lamp", {})}, tilt=s.get("tilt", 52),
            day_samples=s.get("day_samples", 9),
            rake={**RAKE, **s.get("rake", {})},
            blade_width=s.get("blade_width", max(.1, length)),
            skim=s.get("skim", [[w*.44-length, h*.36], [w*.44+length, h*.36]]),
            lay=s.get("lay", [[w*.68-length, h*.82], [w*.68+length, h*.82]]),
            clearance_um=s.get("clearance_um", 0),
            first_clearance_um=s.get("first_clearance_um"),
            skim_pressure=s.get("skim_pressure", 1),
            lay_pressure=s.get("lay_pressure", 1),
            labels=s.get("labels", ["Source", "Landing"] if s.get("print") else ["Eye", "Cuff"]),
            print=s.get("print"), reveal=s.get("reveal"), transfer="skim" in s or not s.get("print"),
            custom=bool(s.get("custom")),
        )

    def close(self):
        if self.live is not self.origin:
            self.live.close()
        self.origin.close()

    def _edge_load(self, name):
        def lane(tube):
            return [sum(t[3:7]) for t in self.live.filaments(name, tube=tube)]
        total = lane(None)
        return list(zip(total, total if self.tube == "paint" else lane(self.tube), strict=True))

    def _observe(self, name, observations):
        # Collect actual intermediate optical fields as the *single* edge
        # gesture advances. Bound only the response, never the gesture.
        remaining = 720_000

        def sample(index):
            nonlocal remaining
            if remaining < 0:
                return
            box = self.live.dirty_rect()
            if box:
                remaining -= box[2]*box[3]
                if remaining < 0:
                    observations.clear()
                    return
            snaps = dict(index=index, rect=box, load=self._edge_load(name))
            if box:
                snaps["data"] = base64.b64encode(material(self.live, box, self.tube)).decode("ascii")
            observations.append(snaps)
        return sample

    def _read_ledger(self):
        self.ledger = self.live.stats()
        self.knife = next((name for name, amount in self.ledger["brushes"].items()
                           if (name.startswith(KNIFE + " ") or
                               (name == self.named and self.named_width)) and amount > 1e-12), None)
        self.on_knife = self.ledger["brushes"].get(self.knife, 0)
        self.load = self._edge_load(self.knife) if self.knife else []
        self.tracer = sum(t[1] for t in self.load)

    def state(self, patches=()):
        p = self.live
        echo = None
        if self.echo_source:
            echo = dict(position=self.echo_position, spacing_um=self.echo_spec["spacing_um"],
                        source=self.echo_source[0].name, initial=self.echo_source[3],
                        prediction=self.echo_yields)
        return dict(
            scene=self.scene, route=self.route, echo=echo, width=p.width, height=p.height,
            scale=p.scale, pitch=p.pitch_um,
            version=self.version, revision=p.revision, source=self.origin.revision, printed=self.last_op == "fold",
            fork=p is not self.origin, saved=self.saved.name if self.saved else None,
            ledger={k: v for k, v in self.ledger.items() if k != "brushes"},
            knife=self.on_knife, load=self.load, tracer=self.tracer, tube=self.tube, last=self.last_move,
            locked_width=(self.named_width if self.knife == self.named else
                          float(self.knife.split()[-1]) if self.knife else None),
            changed=[rect for group in self.changed for rect in group], edits=len(self.changed),
            patches=patches, max_cells=MAX_CELLS,
        )

    def _point(self, xy):
        x, y = xy
        p = self.live
        return _check(x, 0, p.width / p.scale), _check(y, 0, p.height / p.scale)

    def probe(self, xy, original=False):
        p = self.origin if original else self.live
        x, y = self._point(xy)
        sample, = p.probe((x, y))
        i, j = min(int(x*p.scale), p.width-1), min(int(y*p.scale), p.height-1)
        return dict(color=sample.color, height=sample.height_um, wet=sample.wet_um,
                    tracer=p.surface(plane_name(self.tube), crop=(i, j, 1, 1))[0])

    def _save(self) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        name = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4) + ".json"
        path = self.directory / name
        self.live.save(path)
        self.saved = path
        self.saved_rects = self.changed.copy()
        self.saved_last = self.last_move
        return path

    def _replace(self, panel, changed):
        old = self.live
        self.live = panel
        if old is not self.origin:
            old.close()
        patches = [*self.changed, *changed]
        self.changed = changed.copy()
        self.last_move = None
        return list(dict.fromkeys(rect for group in patches for rect in group))

    def _restore(self, journal, changed):
        # Only reuse the verified unchanged prefix. The brush rack and
        # every edit are reconstructed from the journal on a new fork.
        p = self.origin.fork()
        try:
            _continue(p, journal)
        except BaseException:
            p.close()
            raise
        self.last_op = journal["actions"][-1]["op"] if journal["actions"] else None
        return self._replace(p, changed)

    def _arm_echo(self):
        if not (self.saved and self.echo_spec and self.on_knife and self.tracer and self.last_op == "lay" and
                self.last_move and not self.route):
            return
        if [list(self.last_move[k]) for k in ("start", "end")] != self.scene["lay"]:
            return
        step = self.live.scale*self.live.pitch_um
        self.echo_yields = {}
        for side in ("in", "out"):
            path = echo_path(self.echo_spec, step, side)
            for point in path:
                if not (0 <= point[0] <= self.live.width/self.live.scale and
                        0 <= point[1] <= self.live.height/self.live.scale):
                    return
            # A nonzero residual may be pinned to the tool. Offer the
            # comparison only when both gestures can actually transfer oil.
            with self.live.fork() as trial:
                volume = trial.lay(*path, brush=self.knife, ms=self.echo_spec["ms"])
            if volume <= 1e-12:
                return
            self.echo_yields[side] = volume
        self.echo_source = self.saved, self.saved_rects, self.saved_last, self.on_knife
        self.echo_position = "bare"

    def _echo(self, position):
        # Each alternative starts from the exact saved cuff. No stored eye
        # image, supplemental charge, or retained copy of a touched panel.
        if not self.echo_source or position not in ("bare", "in", "out"):
            raise ValueError("Complete the transfer first")
        path, changed, last, charge = self.echo_source
        patches = self._restore(json.loads(path.read_bytes()), changed)
        self._read_ledger()
        if self.on_knife != charge:
            raise ValueError("The saved charge changed")
        if position == "bare":
            self.saved, self.saved_rects, self.saved_last = path, changed, last
            self.last_move = last
        else:
            p = self.live
            a, b = echo_path(self.echo_spec, p.scale*p.pitch_um, position)
            volume = p.lay(a, b, brush=self.knife, ms=self.echo_spec["ms"])
            rect = p.dirty_rect()
            self.changed.append((rect,) if rect else ())
            if rect:
                patches.append(rect)
            self.last_op = "lay"
            self.last_move = dict(op="lay", start=a, end=b, volume=volume)
            self._save()
        self.echo_position = position
        return patches

    def _edit(self, op, req, observations):
        p = self.live
        if op == "wipe":
            if not self.knife:
                raise ValueError("The knife is already clean")
            p.wipe(self.knife)
            self.changed.append(())
            self.last_move = None
            return []
        if op == "fold":
            # The native contact solve confines all flow to these two
            # disjoint boxes. The intervening panel needs no upload.
            x, y, w, h = req["rect"]
            u, v = req["at"]
            report = p.fold((x, y, w, h), at=(u, v), axis=req.get("axis", "y"),
                            pressure=req.get("pressure", .48), gap_um=req.get("gap_um"),
                            ms=req.get("ms", 350), peel=req.get("peel", 0))
            patches = []
            if p.dirty_rect():
                patches = [tuple(k*p.scale for k in (a, b, w, h)) for a, b in ((x, y), (u, v))]
            self.changed.append(tuple(patches))
            self.last_move = dict(op=op, **report)
            return patches
        points = [self._point(q) for q in req["points"]]
        if not 2 <= len(points) <= (512 if op == "paint" else 2):
            raise ValueError("Invalid path")
        width = _check(req.get("width", self.scene["blade_width"]), .1, 256)
        width = round(width, 4)
        if op == "paint":
            pressure = _check(req.get("pressure", 1), .01, 1)
            color = req.get("color")
            if color is not None and not re.fullmatch("#[A-Fa-f0-9]{6}", color):
                raise ValueError("Choose a brush colour")
            name = _tool(BRUSH, width)
            if name not in p.brushes:
                p.brush(name, width, "filbert")
            p.stroke(*points, brush=name, color=color, body=105,
                     pressure=(.35*pressure, pressure, .78*pressure, .12*pressure))
            self.last_move = None
        else:
            name = self.named if width == self.named_width else _tool(KNIFE, width)
            if self.knife and name != self.knife:
                raise ValueError("Lay down the charge or wipe the blade before changing its width")
            if op == "lay" and not self.knife:
                raise ValueError("Skim some wet paint first")
            if math.dist(*points) < 1e-6:
                raise ValueError("Draw a path for the blade")
            if name not in p.brushes:
                p.brush(name, width, self.head if name == self.named else "blade")
            n = int(_check(req.get("frames", 0), 0, 32))
            progress = dict(frames=n, observe=self._observe(name, observations)) if n else {}
            pressure = _control(req.get("pressure", 1), 0, 1)
            lean = _control(req.get("lean", 0), -1, 1)
            if op == "skim":
                gap = _control(req.get("clearance_um", 0), 0, 1000)
                volume = p.skim(*points, brush=name, pressure=pressure, clearance_um=gap, lean=lean, **progress)
            else:
                volume = p.lay(*points, brush=name, pressure=pressure, lean=lean, **progress)
            self.last_move = dict(op=op, volume=volume, start=points[0], end=points[-1])
        rect = p.dirty_rect()
        self.changed.append((rect,) if rect else ())
        return [rect] if rect else []

    def _bookmark(self, req):
        route = {}
        for key in ("skim", "lay"):
            a, b = map(self._point, req[key])
            if math.dist(a, b) < 1e-6:
                raise ValueError("Draw a path for the blade")
            route[key] = [a, b]
        width = route["blade_width"] = round(_check(req["width"], .1, 256), 4)
        route["clearance_um"] = _check(req["clearance_um"], 0, 1000)
        route["skim_pressure"] = _check(req.get("skim_pressure", 1), .01, 1)
        route["lay_pressure"] = _check(req["pressure"], .01, 1)
        route["skim_lean"] = route["lay_lean"] = 0
        # Pin the actual wet state where the two gestures were chosen.
        # A newly painted mark need not exist in the original portrait.
        path = self._save()
        self.route_start = path
        if self.knife:
            # The tour starts by wiping an already charged tool, keeping
            # the bookmark itself intact for Before and further painting.
            self.route_start = path.with_suffix(".clean.json")
            with self.live.fork() as start:
                start.wipe(self.knife)
                start.save(self.route_start)
        name = self.named if width == self.named_width else _tool(KNIFE, width)
        scene = {**self.scene, **route, "journal": self.route_start.name, "custom": True,
                 "blade": name, "first_clearance_um": None, "labels": ["Source", "Landing"],
                 "print": None, "reveal": None, "transfer": True}
        if name != self.named:
            scene.pop("head", None)
        self.route_file = path.with_suffix(".scene.json")
        self.route_file.write_text(json.dumps(scene, indent=2)+"\n")
        self.route = route
        self.bookmark = (path, self.saved_rects)

    def route_archive(self):
        """Bundle the portable starting state with its two measured gestures."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(self.route_start, self.route_start.name)
            archive.write(self.route_file, self.route_file.name)
        return buf.getvalue()

    def command(self, req):
        if req["version"] != self.version:
            raise ValueError("The painting changed in another tab. Reload to see it")
        op = req["op"]
        patches, observations = [], []
        if op == "save":
            self._save()
            if req.get("arm_echo"):
                self._arm_echo()
        elif op == "echo":
            patches = self._echo(req["position"])
        elif op == "reopen":
            if self.saved is None:
                raise ValueError("Save your fork first")
            patches = self._restore(json.loads(self.saved.read_bytes()), self.saved_rects)
            self.last_move = self.saved_last
        elif op == "bookmark":
            self._bookmark(req)
        elif op == "reset_route":
            self.route = None
        elif op in ("repeat", "before"):
            if not self.route:
                raise ValueError("Choose two gestures first")
            if op == "repeat" and self.changed:
                self._save()
            path, rects = self.bookmark
            patches = self._restore(json.loads(path.read_bytes()), rects)
        elif op == "undo":
            if not self.changed:
                raise ValueError("No edits on this fork")
            j = self.live.journal()
            j["actions"].pop()
            patches = self._restore(j, self.changed[:-1])
        elif op == "fork":
            if self.changed:
                self._save()
            patches = self._replace(self.origin.fork(), [])
            self.last_op = self.initial_op
        elif op in ("skim", "lay", "paint", "wipe", "fold"):
            if self.live is self.origin:
                self.live = self.origin.fork()
            patches = self._edit(op, req, observations)
            self.last_op = op
        else:
            raise ValueError("Unknown action")
        if op not in ("echo", "save", "reopen"):
            self.echo_source = None
        self.version += 1
        if op != "save":
            self._read_ledger()
        return dict(self.state(patches), observations=observations)


def serve(panel, *, scene=None, out="work/voice/sittings", host="127.0.0.1", port=8723):
    """Run the viewer directly on a freshly painted panel, without replay.

    All gestures use a fork. The caller still owns the source after Ctrl+C.
    """
    from .http import server

    if scene is None:
        scene = json.loads((HERE / "scene.json").read_text())
    studio = Studio(panel, scene, out)
    try:
        with server(studio, (host, port)) as httpd:
            print(f"{panel.width} × {panel.height} at {panel.pitch_um:g} µm"
                  f"\nJournals go to {out}\nhttp://{host}:{httpd.server_port}/", flush=True)
            httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if studio.live is not panel:
            studio.live.close()
