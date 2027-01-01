"""Find the kingfisher's eye under the colours of the pool, using the saved strokes."""

import argparse
import gzip
import json
from pathlib import Path
import resource
import time

import numpy as np
from bristle_paint import Impasto
from .easel import LIGHT, RAKE, BACK, archive

GALLERY = Path(__file__).parent / "gallery"
TITLE = "The-Water-Before"
JOURNAL = GALLERY / (TITLE + ".json.gz")
EYE = (472, 368)
WATER = (472, 711)


def count(p, name):
    rows = np.asarray(p.surface(name)).reshape(2, -1)
    return (rows.sum(axis=1, dtype=np.float64) * (p.pitch_um**2 / 1e6)).tolist()


def knife(p, name):
    return 1000 * sum(sum(t[3:7]) for t in p.filaments(name, tube="white"))


def detail(p, out, tag, point):
    x, y = point
    # The generous margin belongs to the same panel and casts its own shadows.
    a = (x-140, y-124, 280, 248)
    b = (112, 103, 56, 42)
    with p.plate(tuple(v*p.scale for v in a)) as plate:
        for lamp, suffix in [(LIGHT, ""), (RAKE, "-west"), (BACK, "-east")]:
            plate.render(out / (tag+suffix+".png"), crop=tuple(v*p.scale for v in b),
                         size=(560,420), **lamp)


def recover(out):
    out.mkdir(exist_ok=True, parents=True)
    start = time.perf_counter()
    j = json.loads(gzip.decompress(JOURNAL.read_bytes()))
    actions = j["actions"]
    records = {}

    def prior(p, n, label):
        if p.revision < n:
            p.resume(dict(j, actions=actions[:n]))
        assert p.revision == n
        stats = p.stats()
        records[label] = dict(n=n, white_nl=count(p,"white"), blue_nl=count(p,"blue"),
                              broad_nl=knife(p,"k17"), lancet_nl=knife(p,"k5"),
                              balance_nl=1000*stats["balance_error"])
        print(label, records[label], flush=True)

    with Impasto.replay(j, at=452) as p:
        prior(p,452,"start")
        detail(p,out,"01-eye",EYE)
        prior(p,453,"impression")
        detail(p,out,"02-eye",EYE)
        detail(p,out,"03-print",WATER)
        prior(p,795,"before")
        detail(p,out,"04-dark",EYE)
        detail(p,out,"05-buried",WATER)
        prior(p,796,"exposed")
        archive(p,out/"Exposed.json.gz")
        detail(p,out,"06-exposed",WATER)
        prior(p,797,"taken")
        detail(p,out,"07-cut",WATER)
        prior(p,798,"laid")
        detail(p,out,"08-returned",EYE)
        assert records["impression"]["blue_nl"][0] > 12
        assert records["impression"]["white_nl"][1] > 8.4
        assert records["laid"]["white_nl"][0] - records["before"]["white_nl"][0] > .46
        for name in ("before","exposed","taken","laid"):
            v = records[name]
            total = sum(v["white_nl"]) + v["broad_nl"] + v["lancet_nl"]
            ref = sum(records["before"]["white_nl"])
            assert abs(total-ref) < 1.e-5, (total,ref)
        prior(p,len(actions),"final")
        detail(p,out,"09-final",EYE)
        with p.plate() as plate:
            plate.render(out/(TITLE+".png"),size=(1400,1800),**LIGHT)
        if (out/(TITLE+".png")).read_bytes() != (GALLERY/(TITLE+".png")).read_bytes():
            raise ValueError("Finished replay differs from the archived exposure")
    data = dict(records, elapsed_s=time.perf_counter()-start,
                peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
    (out/"ledger.json").write_text(json.dumps(data,indent=2)+"\n")
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=Path("work/voice/recovery"))
    recover(cli.parse_args().out)
