"""Intervene in a temporary copy of bfc7371. No change to installed replay code.

Run from the checkout. The original eight-seed means and the same means
after each isolated intervention are printed in percentage points.
"""

import argparse
import csv
import ctypes
import io
from pathlib import Path
from statistics import mean
import subprocess
import sys
import tempfile
from zipfile import ZipFile

BASE = "bfc7371d26cc78973cdba32bb98eda5a050fda50"
SEEDS = (8741, 2971, 57, 389, 993, 223, 438, 807)
CUTS = {
    0: "original",
    1: "8 um contact, lift and hops",
    2: "8 um tuft sampling",
    3: "contact plus tuft",
    4: "8 um offsets in the lag law",
    7: "contact, tuft and lag",
    8: "midpoint bead fullness",
    16: "exponential roll",
    24: "midpoint plus exponential roll",
    32: "suppress shove",
    64: "no post-pull relaxation",
}


def instrument(src):
    def amend(file, *replacements):
        path = src / ("impasto" + file)
        body = path.read_text()
        for before, after in replacements:
            if before not in body:
                raise ValueError(f"Expected {BASE} source at {before!r}")
            body = body.replace(before, after)
        path.write_text(body)

    amend(".cpp", ("namespace impasto {", """static int mode = 0;
static constexpr float step = 8, strand = 1.67f * 8;
extern "C" void set_cut(int i){ mode = i; }
namespace impasto {"""))
    with (src/"impasto.cpp").open("a") as dst:
        dst.write("""
extern "C" void where(Panel *p, double *q) {
    Brush &b = p->brushes[0];
    for (auto &a : b.tips) {
        q[0] += a.core.h() * 100 / p->supplied;
        q[1] += a.bead.h() * 100 / p->supplied;
        q[2] += a.foot.h() * 100 / p->supplied;
    }
    q[3] = b.columns;
}
""")
    amend("_contact.inc",
          ("speed = length * b.pitch",
           "if (mode&1) count=std::max(1, int(std::ceil(reach*b.pitch/(.935f*step))));\n"
           "        speed = length * b.pitch"),
          ("lift = end ?", "lift = end && (mode&1) ? int(std::ceil(release*b.pitch/(.70f*step))) : end ?"),
          ("1.012f)))", "(1.012f * (mode&1?step/pitch:1)))))"),
          ("(.12f * b.width + 1)", "(.12f * b.width + (mode&4?step/pitch:1))"),
          ("(lag + 1)", "(lag + (mode&4?step/pitch:1))"),
          ("float coreFlow = feed * throat * a.bead.h() / pocket;",
           "float coreFlow = feed * throat * a.bead.h() / pocket;\n"
           "        if(mode&8)coreFlow -= .5f*feed*throat*(a.bead.h() / pocket-swelling);"),
          ("float shove = (scumble", "float shove = (mode&32)? 0.f : (scumble"),
          ("finish_pull(b, duration, steps);", "finish_pull(b, duration, (mode&64) ? 0 : steps);"))
    amend("_brush.hpp",
          ("columns = std::clamp", "if(mode&2)resolution=strand/pitch;\n        columns = std::clamp"))
    amend("_roll.inc", ("fraction *= wet", "if(mode&16) fraction = 1-std::exp(-fraction);\n            fraction *= wet"))


def once(impasto, lib, seed, scale):
    with impasto(56, 42, pitch_um=120, paper="#374559",
                 brushes={"flat": 11, "cross": (8, "filbert")},
                 seed=seed, scale=scale, tooth=0, grind_um=0, steps=5) as p:
        p.stroke((8, 13), (47, 26), color="#9c241a", brush="flat",
                 pressure=.68, body=180, ms=130)
        first = p.stats()
        q = (ctypes.c_double * 4)()
        lib.where(p._handle, q)
        p.stroke((39, 8), (19, 36), color="#fff1b8", brush="cross",
                 pressure=.66, body=113, ms=122)
        last = p.stats()
        return (100*last["wet"]/last["supplied"], 100*first["wet"]/first["supplied"],
                100*last["picked_up"]/last["supplied"], last["supplied"], *q)


def sweep(out, modes, scales):
    # A clean Python process runs in the temporary directory, so both
    # the public API and the compiler see the original sources.
    from bristle_paint import Impasto, _impasto
    if Path(_impasto.__file__).resolve().parent.parent != Path.cwd().resolve():
        raise RuntimeError("The original module was shadowed")
    lib = _impasto._native(False)
    lib.set_cut.argtypes, lib.set_cut.restype = [ctypes.c_int], None
    lib.where.argtypes, lib.where.restype = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_double)], None
    with out.open("w", newline="") as dst:
        writer = csv.writer(dst)
        writer.writerow(("mode","experiment","pitch_um","wet_pct","first_pct","picked_pct","supplied_ul",
                         "first_core_pct","first_bead_pct","first_foot_pct","columns"))
        for mode in modes:
            lib.set_cut(mode)
            for scale in scales or ((1, 2, 4, 8, 15) if mode in (0,3,7) else (1,4,15)):
                rows = [once(Impasto,lib,seed,scale) for seed in SEEDS]
                stat = tuple(map(mean,zip(*rows)))
                if not 20 < stat[0] < 70:
                    raise ValueError(f"Unphysical ablation result {stat} for {mode} at scale {scale}")
                writer.writerow((mode,CUTS[mode],120/scale,*stat))
                print(f"{CUTS[mode]:30}  {120/scale:g} um   {stat[0]:.8f}%",flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--modes",nargs="+",type=int,choices=list(CUTS),default=list(CUTS))
    cli.add_argument("--scales",nargs="+",type=int)
    cli.add_argument("--out",type=Path,default=Path("work/voice/bench/ablation.csv"))
    a = cli.parse_args()
    a.out.parent.mkdir(parents=True,exist_ok=True)
    root = Path(__file__).resolve().parents[2]
    data = subprocess.check_output(["git","archive","--format=zip",BASE,"bristle_paint"],cwd=root)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        with ZipFile(io.BytesIO(data)) as z:
            z.extractall(folder)
        instrument(folder/"bristle_paint"/"src")
        (folder/"ablation.py").write_bytes(Path(__file__).read_bytes())
        command = ("from pathlib import Path;from ablation import sweep;"
                   f"sweep(Path({str(a.out.resolve())!r}),{a.modes!r},{a.scales!r})")
        subprocess.run([sys.executable,"-c",command],cwd=tmp,check=True)


if __name__=="__main__":
    main()

