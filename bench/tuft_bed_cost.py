"""Time repeated short, overlapping strokes on the same prepared panel at two pitches."""
import argparse
import copy
import json
from pathlib import Path
from time import perf_counter

from support_handoff import OUT, ROOT, Engine, NATIVE_ID, digest, motion, save, with_firm_bed


def run(source, scale, firm):
    doc = copy.deepcopy(with_firm_bed(source) if firm else source)
    doc.pop("leveling")
    canvas = doc["canvas"]
    for key in ("width", "height", "pixels_per_unit"):
        canvas[key] *= scale
    doc["brushes"]["flat"] *= scale
    action = motion(0, 150)
    for point in action["points"]:
        point[1] *= scale
        point[2] *= scale
    with Engine(doc) as brush:
        brush.apply(doc["actions"][0])
        brush.apply(action)
        start = perf_counter()
        for _ in range(20):
            brush.apply(action)
        elapsed = perf_counter()-start
        stats = brush.stats()
        assert abs(stats["balance_error"]) < .001
        return dict(seconds=elapsed, material_sha256=digest(brush.surface("amount")))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study",type=Path,default=ROOT/"studies/artist-oil.json")
    parser.add_argument("--output",type=Path,default=OUT/"cost.json")
    args=parser.parse_args()
    doc=json.loads(args.study.read_text())
    results = []
    for scale in (1, 2):
        for modes in ((False,True),(True,False),(False,True)):
            for firm in modes:
                result = run(doc, scale, firm)
                results.append(dict(scale=scale, firm=firm, **result))
    for row in results:
        assert len({r["material_sha256"] for r in results
                    if r["scale"]==row["scale"] and r["firm"]==row["firm"]}) == 1
    save(args.output, dict(kernel=NATIVE_ID, strokes_timed=20, rows=results))
