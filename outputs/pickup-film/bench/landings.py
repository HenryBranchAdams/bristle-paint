"""Replay a dirty flat into clean ROIs after one crossing, with physical and negative controls."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

from smudges import HERE, raster, scale_doc

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--engine',type=Path,required=True)
parser.add_argument('--out',type=Path,required=True)
parser.add_argument('--scale',type=int,choices=(1,2,4),default=1)
parser.add_argument('--calibrated',action='store_true')
args=parser.parse_args()
sys.path.insert(0,str(args.engine.resolve()))
from engine import Engine, NATIVE_ID, png

fixture=json.loads((HERE.parent/'studies/two-clean-landings.json').read_text())
args.out.mkdir(parents=True,exist_ok=True)

def variant(kind):
    d=deepcopy(fixture)
    for a in d['actions']:
        if a.get('brush')=='bed' and a['op']=='load' and kind=='red':
            a['color']='#d43125'
        if a['op']=='wait' and kind=='aged':
            a['seconds']=240
        if a.get('brush')=='bed' and a['op']=='stroke' and kind=='absent':
            for p in a['points']:
                p[1]-=300
    if kind=='wipe':
        d['actions'].insert(-2,dict(op='wipe',brush='flat',fraction=1))
    if kind=='air':
        for a in d['actions'][-2:]:
            for p in a['points']:
                p[3]=0
    return scale_doc(d,args.scale,args.calibrated)

def simulate(doc):
    crop=[0,0,fixture['canvas']['width'],fixture['canvas']['height']]
    ledger=[]
    with Engine(doc) as e:
        blank=raster(e,crop,args.scale)
        for a in doc['actions']:
            e.apply(a)
            if a['op']=='stroke':
                stat=e.stats()
                flow=stat['last_stroke']
                accounted=(flow.get('pickup_film_deposited',0)+flow['lift_film_deposited']
                           +flow['release_bead_deposited'])
                assert 0 <= accounted <= flow['deposited'] + .015
                assert abs(e.canvas_amount()-stat['on_paper']) < max(.015,stat['supplied']*1e-6)
                assert abs(stat['balance_error']) < max(.015,stat['supplied']*1e-6)
                ledger.append(dict(tool=a['brush'], flow=flow, brush=stat['brushes']['flat'],
                    balance=stat['balance_error'],supplied=stat['supplied'],on_canvas=stat['on_paper']))
        pic=raster(e,crop,args.scale)
        # A crop can start between reference-unit boundaries at a higher density.
        w,h,raw=e.pixels()
        region=np.frombuffer(raw,np.uint8).reshape(h,w,3)[41:77,17:88]
        assert e.pixels([17,41,71,36])[2]==np.ascontiguousarray(region).tobytes()
        native_patch=e.pixels([214*args.scale,32*args.scale,190*args.scale,52*args.scale])
    return blank,pic,ledger,native_patch

outputs={}
for case in ('yellow','red','aged','absent','wipe','air'):
    blank,picture,ledger,patch=simulate(variant(case))
    outputs[case]=(picture,ledger)
    if case in ('yellow','aged'):
        Image.fromarray(picture.astype('uint8')).save(args.out/(case+'.png'))
    if case=='yellow':
        (args.out/'landing-native.png').write_bytes(png(patch))
dye=abs(outputs['yellow'][0]-outputs['red'][0]).max(axis=2)
rows=[]
for y in (58,156):
    box=np.s_[y-25:y+26,214:406]
    assert np.array_equal(outputs['aged'][0][box],outputs['absent'][0][box])
    for kind in ('air','wipe'):
        assert np.array_equal(outputs[kind][0][box],blank[box])
    region=dye[box]
    thresholds={}
    for cut in (2,4,8):
        mask=region>=cut
        cols=np.flatnonzero(mask.any(axis=0))
        thresholds[str(cut)]=dict(area=int(mask.sum()),reach_bw=float(np.percentile(cols,95)/36) if len(cols) else 0)
    rows.append(dict(mean_rgb_delta=float(region.mean()),thresholds=thresholds))
# When the bed alone is dyed, both later clean landings reveal its color.
assert all(m['thresholds']['4']['area']>0 for m in rows)
np.save(args.out/'donor-difference.npy',dye.astype('uint8'))
result=dict(kernel=NATIVE_ID,scale=args.scale,calibrated=args.calibrated,landings=rows,
            ledgers={name:v[1] for name,v in outputs.items()},
            aged_equals_absent=True,wiped_lands_clean=True,air_lands_clean=True,crop_exact=True)
(args.out/'result.json').write_text(json.dumps(result,indent=2))
