"""Time the same complete 2x wet study with both displacement models on one host."""
import argparse
import json
import platform
import resource
import statistics
import subprocess
import sys
import time
from pressure_rim import OUT
from rework_trials import Engine, NATIVE_ID, save


def worker(mode):
    doc=json.loads((OUT/mode/"enabled.json").read_text())
    start=time.perf_counter()
    with Engine(doc) as brush:
        for a in doc["actions"]: brush.apply(a)
        brush.pixels()
    peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(seconds=time.perf_counter()-start,peak_rss_mib=peak/(2**20 if sys.platform=="darwin" else 1024))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker",choices=("rays","pressure"))
    arg=parser.parse_args()
    if arg.worker:
        print(json.dumps(worker(arg.worker)))
    else:
        rows={"rays":[],"pressure":[]}
        for i in range(3):
            for mode in (list(rows) if i%2==0 else reversed(rows)):
                stdout=subprocess.check_output([sys.executable,__file__,"--worker",mode],text=True)
                rows[mode].append(json.loads(stdout))
        save(OUT/"cost.json",dict(kernel=NATIVE_ID,platform=platform.platform(),rows=rows,
            medians={k:{f:statistics.median(r[f] for r in v) for f in v[0]} for k,v in rows.items()}))
