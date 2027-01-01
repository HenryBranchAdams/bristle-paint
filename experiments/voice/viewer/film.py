"""One unbroken native exposure sequence from a wet panel to a silent MP4.

Requires ffmpeg, NumPy and Pillow. Only the small instrument strip is
typeset. Every scanline inside the painting is written from Plate.pixels.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from bristle_paint import Impasto
from bristle_paint.engine import png
from . import HERE, Studio, load, plane_name


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    width: float
    light: dict
    tilt: float = 0

    def towards(self, b, t):
        # A fixed point on the panel moves at constant bearing while the
        # optical field contracts exponentially. Zero velocity at both ends.
        t = t*t*t*(10+t*(-15+6*t))
        width = self.width*(b.width/self.width)**t
        u = t if self.width == b.width else (width-self.width)/(b.width-self.width)
        light = {k: v+(b.light[k]-v)*t for k, v in self.light.items()}
        return Pose(self.x+u*(b.x-self.x), self.y+u*(b.y-self.y), width, light,
                    self.tilt+t*(b.tilt-self.tilt))


class Take:
    def __init__(self, panel, scene, out, width, fps, samples, writer, fast_restart=False, stills=False):
        self.p = panel
        self.scene = scene
        self.out = out
        self.width = width
        self.height = width*5//4
        self.fps = fps
        self.samples = samples
        self.frame = 0
        self.writer = writer
        self.fast_restart = fast_restart
        self.stills = stills
        if stills:
            (out/"plates").mkdir()
        self.start = time.monotonic()
        self.steel = scene.get("blade", "steel")
        default = "lead" if panel.journal()["setup"]["palette"] == "revigo" else "white"
        self.tube = scene.get("tube", default)
        head = scene.get("head", "blade")
        if self.steel not in panel.brushes:
            panel.brush(self.steel, scene["blade_width"], head)
        elif panel.journal()["setup"]["brushes"][self.steel] != [scene["blade_width"], head]:
            raise ValueError("Scene width or head does not match the named blade")
        if panel.stats()["brushes"][self.steel] > 1e-10:
            raise ValueError("Start with a clean blade")
        self.baseline = panel.stats()
        self.peak = 1e-9
        self.camera = Pose(panel.width/2, panel.height/2, panel.width, scene["lamp"])
        self.top = width//36
        self.foot = width//12-self.top
        self.margin = bytes(width*self.top*3)
        self.dark = bytes(width*self.foot*3)
        try:
            self.font = ImageFont.truetype("DejaVuSans.ttf", max(8, round(width*.021)))
        except OSError:
            self.font = ImageFont.load_default()
        self.readout = self.dark
        self.held = 0
        self.tracer = 0
        self.ledger = []
        self.masses = []

    def progress(self, *event):
        print(f"{time.monotonic()-self.start:6.1f}s  {self.frame/self.fps:5.2f}s on film", *event, flush=True)

    def expose(self):
        q = self.camera
        w, h = min(q.width, self.p.width), min(q.width*1.25, self.p.height)
        x = min(self.p.width-w, max(0, q.x-w/2))
        y = min(self.p.height-h, max(0, q.y-h/2))
        aa = 2 if w > 1.45*self.width else 1
        options = dict(q.light, tilt=q.tilt, bearing=90, samples=self.samples, aa=aa)
        self.last_exposure = x+w/2, y+h/2, w, h, aa
        return self.p.pixels(lateral=0, crop=(x, y, w, h), size=(self.width, self.height), **options)[2]

    def record(self, event, rgb, repeat=1, *, proof=False):
        q, light = self.camera, self.camera.light
        cx, cy, width, height, aa = self.last_exposure
        if self.stills and proof:
            # The same RGB buffer that goes to the encoder below, before
            # colour conversion and without the instrument margins.
            filename = f"{self.frame:05d}-{event.split()[0].lower()}.png"
            (self.out/"plates"/filename).write_bytes(png((self.width, self.height, rgb)))
        for _ in range(repeat):
            self.writer.write(self.margin)
            self.writer.write(rgb)
            self.writer.write(self.readout)
            self.ledger.append((self.frame, event, self.p.revision, cx, cy, width, q.tilt,
                                light["azimuth"], light["elevation"], self.held, self.tracer,
                                height, light["radius"], light["fill"], light["gloss"],
                                light["exposure"], self.samples, aa, self.frame/self.fps))
            self.frame += 1

    def hold(self, seconds, event, label=None):
        self.status(label)
        self.record(event, self.expose(), max(1, round(seconds*self.fps)), proof=True)

    def move(self, seconds, event, pose, label=None):
        self.status(label)
        a = self.camera
        count = max(2, round(seconds*self.fps))
        for j in range(1, count+1):
            self.camera = pose if j == count else a.towards(pose, j/count)
            self.record(event, self.expose(), proof=j == count and event in ("Approach", "Rake", "Tilt"))
        self.progress(event)

    def status(self, label):
        # A separate display below the image. The graph is the inventory
        # along the actual blade edge. Cream denotes the selected tube.
        self.readout = self.dark
        if not label:
            return

        def contents(tube=None):
            return [sum(q[3:7])*1000 for q in self.p.filaments(self.steel, tube=tube)]

        charge = contents()
        dye = charge if self.tube == "paint" else contents(self.tube)
        self.held, self.tracer = sum(charge), sum(dye)
        self.peak = max(self.peak, max(charge))
        w, h = self.width, self.foot
        strip = Image.new("RGB", (w, h))
        ink = ImageDraw.Draw(strip)
        cream, amber = "#F3ECDD", "#C28558"
        ink.text((w*.03, h*.5), label, font=self.font, anchor="lm", fill=cream)
        ink.text((w*.97, h*.5), f"{self.held:.3f} nL on blade", font=self.font, anchor="rm", fill=cream)
        left, band = w*.37, w*.26
        if self.held > 1e-7:
            for i, (v, pigment) in enumerate(zip(charge, dye, strict=True)):
                x = round(left + i*band/len(charge))
                r = max(x, round(left+(i+1)*band/len(charge))-2)
                for color, value in [(amber, v), (cream, pigment)]:
                    if value > 0:
                        ink.rectangle((x, h*(.77-.58*value/self.peak), r, h*.77), fill=color)
            ink.line((left, .79*h, left+band, .79*h), fill="#6e665c")
        self.readout = strip.tobytes()

    def gesture(self, name, label, *, clearance=None):
        frames = max(2, round((1.72 if name == "skim" else 1.24)*self.fps))

        def observe(index):
            # Freeze the actual intermediate state, including the current
            # blade contents, at a strip boundary of the one native sweep.
            self.status(label)
            self.record(f"{name} {index}/{frames}", self.expose(), proof=index == (frames+1)//2)

        options = dict(brush=self.steel, pressure=self.scene[name+"_pressure"],
                       lean=self.scene.get(name+"_lean", 0),
                       frames=frames, observe=observe)
        if name == "skim":
            options["clearance_um"] = self.scene["clearance_um"] if clearance is None else clearance
        gesture = self.p.skim if name == "skim" else self.p.lay
        transfer = gesture(*self.scene[name], **options)
        if transfer <= 0 or self.p.stats()["supplied"] != self.baseline["supplied"]:
            raise AssertionError("Empty transfer or unexpected new supply")
        self.progress(name, f"{1000*transfer:.6f} nL moved, {self.held:.6f} nL on steel")

    def archive(self, name):
        journal = json.dumps(self.p.journal(), separators=(",", ":"), allow_nan=False).encode()
        (self.out/(name+".json.gz")).write_bytes(gzip.compress(journal, mtime=0))

    def reopen(self, name):
        # Close every active material and optical object. Load all layers
        # and the dirty tool from disk and require an identical exposure.
        before, charge = self.expose(), self.p.filaments(self.steel)
        self.archive(name)
        with tempfile.TemporaryDirectory(dir=self.out) as work:
            path = Path(work)/"wet"
            self.p.checkpoint(path, compress=not self.fast_restart)
            self.p.close()
            self.p = Impasto.restore(path)
        if self.p.filaments(self.steel) != charge or before != self.expose():
            raise AssertionError("Restart changed the blade or the image")
        self.progress("Reopened", name)

    def inventory(self, event):
        q = self.p.stats()
        trace = np.sum(self.p.surface(plane_name(self.tube)), dtype=np.float64)*self.p.pitch_um**2*1e-6
        self.status(event)
        totals = {key+"_nL": q[key]*1000 for key in (
            "supplied", "wet", "dry", "held", "wiped", "missed", "balance_error")}
        self.masses.append(dict(event=event, revision=self.p.revision, **totals,
                                knife_nL=self.held, tracer=self.tube,
                                tracer_on_panel_nL=trace, tracer_on_knife_nL=self.tracer))
        print(f"{event:12s} {q['supplied']:.9f} µL supplied, {1000*q['wet']:.7f} nL wet,"
              f" {1000*q['balance_error']:+.6g} nL balance error,"
              f" {trace:.7f}/{self.tracer:.7f} nL wet {self.tube} on panel/blade", flush=True)

    def run(self):
        a = self.scene
        room = self.camera
        rake = a["rake"]
        reverse = dict(rake, azimuth=rake["azimuth"]+180)
        day = dict(a["lamp"], azimuth=a["lamp"]["azimuth"]+360)

        def close(op, lamp, tilt=0):
            x, y = np.mean(a[op], axis=0)*self.p.scale
            return Pose(x, y, max(64, 1.92*a["blade_width"]*self.p.scale), lamp, tilt)

        self.archive("original")
        capture = dict(width=self.width, fps=self.fps, samples=self.samples)
        scene = dict(a, journal="original.json.gz", capture=capture)
        (self.out/"scene.json").write_text(json.dumps(scene, indent=2)+"\n")
        self.inventory("Original")
        self.hold(2.6, "Room")
        self.move(5.2, "Approach", close("skim", a["lamp"]))
        self.move(2.3, "Rake", close("skim", rake))
        self.move(2.1, "Tilt", close("skim", rake, a["tilt"]))
        high = a.get("first_clearance_um")
        if high is not None:
            if high <= np.max(a["clearance_um"]):
                raise ValueError("First clearance must exceed the final clearance")
            self.move(1.25, "Level", close("skim", rake))
            self.hold(.92, "Clean", "Clean steel")
            self.gesture("skim", f"Above {high:g} µm", clearance=high)
            self.inventory("Crest")
            self.archive("crest")
            self.hold(1.65, "Crest", f"{self.tracer:.3f} nL {self.tube}")
        self.move(3.2, "Window", close("skim", reverse))
        if high is None:
            self.hold(.92, "Clean", "Clean steel")
            self.gesture("skim", "Skimming")
        else:
            self.hold(1.1, "Lower", "Same blade")
            self.gesture("skim", f"Down to {np.min(a['clearance_um']):g} µm")
        self.inventory("Lifted")
        self.hold(1.85, "Exposed", f"{self.tracer:.3f} nL {self.tube}")
        self.reopen("charged")
        self.hold(1.25, "Restored", "Saved and reopened")
        eye = close("skim", day)
        self.move(1.85, "Eye", Pose(eye.x, eye.y, 146*self.p.scale, day))
        self.hold(1.65, "Without")
        self.move(3.1, "Withdraw", Pose(room.x, room.y, room.width, day))
        self.hold(2.4, "Across", "Carried")
        self.move(3.5, "Cuff", close("lay", dict(rake, azimuth=rake["azimuth"]+360)))
        self.hold(.8, "Loaded", "Same blade")
        carried = self.tracer
        self.gesture("lay", "Laying down")
        self.inventory("Transferred")
        self.hold(1.85, "Rest", f"{carried-self.tracer:.3f} nL {self.tube} laid")
        self.reopen("transferred")
        self.move(3.1, "Shadow", close("lay", reverse))
        self.hold(1.9, "Ridge")
        self.move(3.9, "Return", room)
        self.hold(4.6, "Gaze")
        with (self.out/"frames.csv").open("w", newline="") as log:
            writer = csv.writer(log)
            writer.writerow(("frame", "event", "revision", "x", "y", "width", "tilt", "azimuth", "elevation",
                             "knife_nL", self.tube+"_on_knife_nL", "height", "radius", "fill", "gloss", "exposure",
                             "samples", "aa", "seconds"))
            writer.writerows(self.ledger)
        with (self.out/"mass.csv").open("w", newline="") as log:
            writer = csv.DictWriter(log, fieldnames=self.masses[0].keys())
            writer.writeheader()
            writer.writerows(self.masses)
        self.progress("Complete")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scene", type=Path, default=HERE/"scene.json")
    cli.add_argument("--journal", type=Path)
    cli.add_argument("--base", type=Path, help="Verified .wet prefix of the scene journal")
    cli.add_argument("--out", type=Path, default=Path("work/voice/take"))
    cli.add_argument("--width", type=int, help="Film width, normally 768")
    cli.add_argument("--fps", type=int, help="Frames per second, normally 24")
    cli.add_argument("--samples", type=int, help="Light samples, normally 5")
    cli.add_argument("--fast-restart", action="store_true",
                     help="Write temporary restart files without compression on roomy scratch disks")
    cli.add_argument("--stills", action="store_true", help="Keep lossless camera frames at the holds and gestures")
    args = cli.parse_args()
    scene = json.loads(args.scene.read_text())
    capture = scene.get("capture", {})
    if args.width is None:
        args.width = capture.get("width", 768)
    if args.fps is None:
        args.fps = capture.get("fps", 24)
    if args.samples is None:
        args.samples = capture.get("samples", scene.get("day_samples", 5))
    if args.width%24 or args.width < 240 or args.fps < 1 or args.samples < 1:
        cli.error("Width must be a multiple of 24 and at least 240. Use positive FPS and samples.")
    if not shutil.which("ffmpeg"):
        cli.error("ffmpeg required")
    if args.out.exists():
        cli.error("Choose a new output directory with --out")
    print("Opening the panel", flush=True)
    panel = load(args.journal or args.scene.parent/scene["journal"], base=args.base)
    if panel.width*5 != panel.height*4:
        cli.error("The portrait take expects a 4 to 5 painting")
    args.out.mkdir(parents=True)
    scene = {**scene, **Studio(panel, scene, args.out).scene}
    live = panel.fork()
    panel.close()
    cmd = ["ffmpeg", "-loglevel", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{args.width}x{args.width*4//3}", "-r", str(args.fps), "-i", "-",
           "-vf", "scale=in_range=full:out_range=limited:out_color_matrix=bt709,format=yuv420p",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-c:v", "libx264", "-threads", "2", "-crf", "16", "-preset", "veryfast",
           "-movflags", "+faststart", str(args.out/"take.mp4")]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        assert encoder.stdin is not None
        take = Take(live, scene, args.out, args.width, args.fps, args.samples, encoder.stdin,
                    fast_restart=args.fast_restart, stills=args.stills)
        try:
            take.run()
        finally:
            take.p.close()
            encoder.stdin.close()
    if encoder.returncode:
        raise SystemExit(encoder.returncode)


if __name__ == "__main__":
    main()
