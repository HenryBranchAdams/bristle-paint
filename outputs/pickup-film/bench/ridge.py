"""Compare candidate and baseline ridge profiles against film on the same rows."""
import argparse
from itertools import groupby
import json
from pathlib import Path
import sys

import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument('engine', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('fixtures', type=Path)
args = parser.parse_args()
fixtures = args.fixtures.resolve()
sys.path[:0] = [str(args.engine.resolve()), str(fixtures/'analysis')]
from engine import Engine, png
from measure_edge import edge_reading
from measure_lift import checked_sources

checked_sources(fixtures/'evidence')

args.output.mkdir(parents=True, exist_ok=True)
report = {}
for name, study in [('rolling', 'wet-crossing-canvas'), ('quick', 'quick-crossing-canvas')]:
    quick = name == 'quick'
    doc = json.loads((fixtures/'studies'/(study+'.json')).read_text())
    crop = args.output/(name+'.png')
    with Engine(doc) as e:
        for action in doc['actions']:
            e.apply(action)
        crop.write_bytes(png(e.pixels()))
    by_cutoff = {}
    for cutoff in [.12, .15, .20]:
        profiles = {}
        for label, case in [('v4', 'after'), ('candidate', 'after'), ('real', 'filmed_oil'), ('bizarro', 'bizarro')]:
            data = edge_reading(fixtures/'evidence', case, crop if label=='candidate' else None,
                                quick=quick, cutoff=cutoff)
            profiles[label] = {r['scan_index']: r['difference_pp'] for r in data['profiles']}
        shared = sorted(profiles['v4'].keys() & profiles['candidate'].keys() & profiles['real'].keys())
        summary = {}
        for label, positions in profiles.items():
            rows = shared if label != 'bizarro' else sorted(positions)
            hits = [i for i in rows if positions[i] >= 10]
            runs = [len(list(g)) for _, g in groupby(enumerate(hits), key=lambda item: item[1]-item[0])]
            summary[label] = dict(eligible=len(positions), compared=len(rows), lip_rows=len(hits),
                                  longest_run=max(runs, default=0), median_pp=float(np.median(
                                      [positions[i] for i in rows])) if rows else None, sections=positions)
        by_cutoff[cutoff] = summary
    report[name] = by_cutoff
(args.output/'ridge.json').write_text(json.dumps(report, indent=2))
