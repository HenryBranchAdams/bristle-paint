"""Cross two overlapping windows, restart with a dirty tuft and loaded blade, come back."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import resource
import tempfile
import time

from bristle_paint import Impasto
from .easel import archive

ROOT = Path(__file__).parent
PORTRAIT = ROOT/"gallery"/"Before-the-Second-Syllable.json.gz"
FIRST, SECOND = "ferrule", "steel"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cargo(p, tool, tube):
    return 1000 * sum(sum(t[3:7]) for t in p.filaments(tool,tube=tube))


def run(src, out, x=513, y=838, save=True):
    out.mkdir(parents=True,exist_ok=True)
    t0 = time.perf_counter()
    log = {}

    def stamp(name):
        print(name, round(time.perf_counter()-t0,2),
              resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024, flush=True)

    def fingerprints(p, mode):
        before = p.stats()
        box = (x-55,y-41,111,80)
        side = p.window((x+2.125,y-10.25,23.75,21.5))
        local = p.window(box)
        record = {name: digest(local.surface(name)) for name in
                  ("free_surface_um","wet_um","structure","blue","white","top_um")}
        record.update(field=digest(p.field()), journal=digest(json.dumps(p.journal(),sort_keys=True).encode()))
        record.update(tuft=digest(repr(p.filaments(FIRST)).encode()),
                      blue_nl=cargo(p,FIRST,"blue"), white_nl=cargo(p,FIRST,"white"),
                      steel_nl=cargo(p,SECOND,"white"), balance_nl=1000*before["balance_error"])
        assert side.field() == p.field(side.cells)
        for az in [194,14]:
            light = dict(size=(298,241),azimuth=az,elevation=6,fill=.42,gloss=.53,radius=2,samples=3)
            record[f"lamp{az}"] = digest(side.pixels(**light)[2])
        assert p.stats() == before
        assert record["lamp194"] != record["lamp14"]
        stamp(mode)
        return record

    def go(p, windows):
        # The actual film's original gesture. Finish the deposit before the new brush arrives.
        p.skim((362,342),(362,363),brush=SECOND)
        p.lay((513,838),(517,844),brush=SECOND)
        p.brush(FIRST,10.5,"filbert")
        p.stroke((x-44,y+7),(x-25,y+6),brush=FIRST,body=83,color={"blue":1},
                 amount=.33,pressure=.73,ms=70)
        target = p.window((x-18,y-16,29,31)) if windows else p
        target.stroke(*([(-8,22),(16,14),(51,13)] if windows
                        else [(x-26,y+6),(x-2,y-2),(x+33,y-3)]),
                      brush=FIRST,pressure=(.43,.84,.61),scoop=.64,shear=1.7,ms=105)
        assert cargo(p,FIRST,"blue") > 0
        target.skim(*([(36,15),(4,19)] if windows else [(x+18,y-1),(x-14,y+3)]),
                    brush=SECOND,clearance_um=4,pressure=.76)
        assert p.stats()["brushes"][SECOND]>0

    def back(p, windows, lay=True):
        target = p.window((x-6,y-10,32,33)) if windows else p
        if lay:
            target.lay(*([(-7,26),(22,25)] if windows else [(x-13,y+16),(x+16,y+15)]),
                       brush=SECOND,lean=.29,pressure=.74)
        target.stroke(*([(42,24),(12,26),(-34,16)] if windows
                       else [(x+36,y+14),(x+6,y+16),(x-40,y+6)]),
                      brush=FIRST,pressure=(.46,.81,.46),scoop=.84,turn=(23,-35),ms=143)

    # Checkpoint, uninterrupted and no-deposit paths run at the same material pitch.
    j=json.loads(gzip.decompress(PORTRAIT.read_bytes()))
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path = Path(tmp)/"charged.wet"
        opening = Impasto.restore(src) if src.suffix==".wet" else Impasto.replay(
            json.loads(gzip.decompress(src.read_bytes())))
        with opening as root:
            journal = json.loads(json.dumps(root.journal()))
            assert journal["actions"] == j["actions"] and journal["setup"]["scale"] == 4
            stamp("open")
            start = digest(root.field())
            supplied = root.stats()["supplied"]
            with root.fork() as control:
                go(control,False)
                log["on_tool_nl"] = {t: cargo(control,FIRST,t) for t in ("white","blue")}
                with control.fork() as omission:
                    back(omission,False,False)
                    log["if_omitted_nl"] = {t: cargo(omission,FIRST,t) for t in ("white","blue")}
                back(control,False)
                expected = fingerprints(control,"whole")
                first_tool = control.filaments(FIRST,tube="white")
                if save:
                    archive(control,out/"return.json.gz")
            with root.fork() as cross:
                go(cross,True)
                cross.checkpoint(path,compress=False)
                log["checkpoint_bytes"]=path.stat().st_size
                back(cross,True)
                assert fingerprints(cross,"windows")==expected
            assert digest(root.field()) == start
            assert root.stats()["supplied"] == supplied
        with Impasto.restore(path) as q:
            stamp("restart")
            back(q,True)
            assert q.filaments(FIRST,tube="white") == first_tool
            actual = fingerprints(q,"continued")
            if actual!=expected:
                raise AssertionError({k:(actual[k],expected[k]) for k in actual if actual[k]!=expected[k]})
            assert abs(actual["balance_nl"]) < .001*supplied
            assert any(abs(log["if_omitted_nl"][k]-actual[k+"_nl"])>1.e-5 for k in ("white","blue"))
            log.update(verified=actual, pitch_um=q.pitch_um, at=[x,y], supplied_ul=q.stats()["supplied"],
                       source=journal["format"], seconds=time.perf_counter()-t0,
                       peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
    (out/"continuity.json").write_text(json.dumps(log,indent=2)+"\n")
    print(log, flush=True)
    return log


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--journal",type=Path,default=PORTRAIT)
    cli.add_argument("--out",type=Path,default=Path("work/voice/continuity"))
    cli.add_argument("--at",type=int,nargs=2,default=[513,838])
    a = cli.parse_args()
    run(a.journal,a.out,*a.at)
