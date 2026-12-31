from bristle_paint import Impasto
from pathlib import Path
from time import perf_counter
import resource
import numpy as np
import sys, json, os

path = Path("work/impasto/trial")
path.mkdir(parents=True, exist_ok=True)
name = sys.argv[1]
j = json.loads((path / (os.getenv("J", "m66") + "-journal.json")).read_bytes())
k = tuple(map(int, sys.argv[2:]))
scale, x, y, n, m = k[:5]
at = k[5] if len(k) > 5 else None
pilot = int(os.getenv("PILOT", "1"))
halo = int(os.getenv("HALO", "1200"))
t = perf_counter()


def report(s, *args):
    print(
        round(perf_counter() - t, 2),
        s,
        *args,
        "resident(MiB)",
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 2**20,
        flush=True,
    )


class Timed(Impasto):
    def stroke(self, *points, **kw):
        if self.revision // 300 != getattr(self, "bucket", -1):
            self.bucket = self.revision // 300
            report(self.revision, kw["brush"])
        start = perf_counter()
        super().stroke(*points, **kw)
        d = perf_counter() - start
        if d > 0.5:
            report(self.revision, kw["brush"], round(d, 2))

    def dry(self):
        super().dry()
        report("dry", self.revision)


report("begin", k)
with Timed.refine(j, (x, y, n, m), scale=scale, at=at, pilot_scale=pilot, halo_um=halo) as p:
    report("final", p.pitch_um, p.width, p.height)
    z = np.asarray(p.surface("elevation")) * p.pitch_um
    print("elevation um", np.round(np.percentile(z, [0, 1, 10, 50, 90, 99, 100]), 2))
    p.render(path / (name + ".png"), samples=5, elevation=28, azimuth=216, gloss=0.59, fill=0.50, radius=14)
    if os.getenv("ARCHIVE", "1") == "1":
        p.save(path / (name + ".plate"))
    report("saved")
