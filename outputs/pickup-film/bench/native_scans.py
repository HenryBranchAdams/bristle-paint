"""Check 1x-to-4x drift at the original scanner dimensions wherever the canvas fits."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import zipfile

import numpy as np

from smudges import FOLDER, case, read_image


def main(engine, archive_path, root):
    sys.path.insert(0,str(engine.resolve()))
    from engine import Engine, NATIVE_ID
    root.mkdir(parents=True,exist_ok=True)
    marks, excluded = [], []
    with zipfile.ZipFile(archive_path) as archive:
        for idx in range(12):
            size = read_image(archive,FOLDER+f'smudge{idx}.png','RGB').size
            native = [(n + 2*24)*4 for n in size]
            if max(native)>4096 or native[0]*native[1]>8388608:
                excluded.append(idx)
                continue
            results, fields = [], []
            for scale in (1,4):
                out = root/f'new-{scale}'
                args = SimpleNamespace(out=out,scale=scale,calibrated=True,color='#2638af',
                                       geometry=max(1.,max(size)/650),release_widths=0)
                results.append(case(idx,archive,args,Engine))
                assert tuple(results[-1]['crop_wh']) == size
                with np.load(out/f'smudge{idx}'/'profiles.npz') as profiles:
                    d = profiles['distance']
                    fields.append(profiles['simulation'][(d>=.125)&(d<=1.)])
            assert results[0]['ledger']['supplied'] == results[1]['ledger']['supplied']
            assert results[0]['ledger']['brushes']['1']['hairs'] == results[1]['ledger']['brushes']['1']['hairs']
            delta=float(np.nanmean(abs(fields[0]-fields[1])))
            marks.append(dict(mark=idx, scan_size=size, full_canvas_4x=native, near_profile_change=delta))
    assert marks
    report=dict(kernel=NATIVE_ID,marks=marks,excluded_at_4x_canvas_limit=excluded,
                median=float(np.median([m['near_profile_change'] for m in marks])))
    (root/'summary.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('engine',type=Path)
    p.add_argument('archive',type=Path)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    main(args.engine,args.archive,args.out)
