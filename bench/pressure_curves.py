"""Compare pressure-front treatment on two previously studied RealBrush curls."""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from realbrush_curves import GROUND, MARKS, ROOT, pair, prepare, save, view
from relief_displacement import kernel
from footprint_front import ABI, HOOKS, activate, bind


def run(path, out, candidate):
    out.mkdir(parents=True, exist_ok=True)
    base = json.loads((ROOT / 'studies/artist-flat.json').read_text())
    with np.load(GROUND) as data:
        relief = prepare(data['plain_relief_um'])
    panels, results = [], []
    with ZipFile(path) as archive, kernel(ABI, HOOKS) as lib:
        bind(lib)
        for mark in MARKS:
            print(mark,flush=True)
            stock, originals = pair(archive, *mark, base, relief, lambda brush: activate(brush, lib, 'Stock'))
            trial, variants = pair(archive, *mark, base, relief,
                                   lambda brush: activate(brush, lib, candidate))
            for mode in ('fixed','follow'):
                assert stock['results'][mode]['paint']['initial_hair_sha256'] == trial['results'][mode]['paint']['initial_hair_sha256']
            results.append(dict(stock=stock, trial=trial))
            panels.append((stock,dict(scan=originals['scan'],fixed=originals['follow'],follow=variants['follow'])))
    view(out, panels, labels=(('scan','Real oil'),('fixed','Current engine'),('follow','Delayed pressure relay')))
    save(out/'pressure-curves.json',dict(results=results, candidate=candidate, experiment='Both ferrule poses on previously studied scans.'))


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--mode', default='Pressure-only 4um, stock dry interior')
    args=parser.parse_args()
    run(args.archive,args.output,args.mode)
