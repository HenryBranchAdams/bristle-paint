"""Move a catchlight through a blue stone and a cuff on one unwiped edge."""
from __future__ import annotations

from argparse import ArgumentParser
import gzip
import hashlib
import json
from math import radians, sin, cos
from pathlib import Path

from bristle_paint import Impasto
from experiments.voice.rival.arc import LAMP
from experiments.voice.rival.hand import OUT
from experiments.voice.rival.pilot import PROOFS

SOURCE = Path(__file__).with_name('The-Other-Earring.json.gz')
BLADE = 'catchlight'
EYE = (441,303)
STONE = (218,462)
CUFF = (382,645)


def traverse(x,y,angle,length):
    a = radians(angle)
    dx,dy = cos(a)*length/2, sin(a)*length/2
    return (x-dx,y-dy), (x+dx,y+dy)


def watch(p):
    fields = {k: hashlib.sha256(p.surface(k)).hexdigest()
              for k in ('free_surface_um', 'wet_um', 'dry_um')}
    stats = p.stats()
    return dict(
        fields=fields, revision=p.revision, wet_ul=stats['wet'],
        residual_ul=stats['balance_error'], steel_nl=1000*stats['brushes'].get(BLADE,0),
        paint=[dict(colour=m.color, wet_um=m.wet_um, relief_um=m.height_um)
               for m in p.probe(EYE, STONE, CUFF)],
    )


def planing(p):
    # Travel uphill. Three contiguous legs follow the slope of the pupil.
    lifted = 0
    for start,end,level in ((448,443,470),(443,441,565),(441,435,605)):
        lifted += p.skim((start,303.5),(end,303.5), brush=BLADE, clearance_um=level, ms=9)
    return lifted*1000


def facet(p):
    return 1000*p.lay(*traverse(218.5,462.5,28,5.5), brush=BLADE, pressure=.96, lean=-.18)


def cufflink(p):
    return 1000*p.lay((378,641),(398,657), brush=BLADE, pressure=.84, lean=.78)


def trace(p,landing):
    if landing == 'jewel':
        path = traverse(218.5,462.5,28,7.2)
        level = 470
    elif landing == 'cuff':
        path = traverse(382.5,644.5,37,9)
        level = 530
    else:
        raise ValueError(landing)
    return 1000*p.skim(*path,brush=BLADE,clearance_um=level)


def save(p,directory,name,*,all_lamps=False):
    print(name, p.revision, 'blade (nL)', 1000*p.stats()['brushes'].get(BLADE,0), flush=True)
    data = json.dumps(p.journal(),separators=(',',':'),allow_nan=False).encode()
    (directory/(name+'.json.gz')).write_bytes(gzip.compress(data,mtime=0))
    with p.plate() as relief:
        for suffix,lamp in PROOFS if all_lamps else PROOFS[:1]:
            relief.render(directory/(name+suffix+'.png'), **(lamp if suffix else LAMP))


def first_half(source,directory):
    before = watch(source)
    control = {}
    with source.fork() as p:
        p.brush(BLADE, 11.25, 'blade')
        # Would either return path touch paint before the two deposits?
        for landing in ('jewel','cuff'):
            with p.trial():
                control[landing] = trace(p,landing)
        lifted = planing(p)
        cut = watch(p)
        on_stone = facet(p)
        loaded = watch(p)
        p.checkpoint(directory/'Between.wet')
        save(p,directory,'Facet')
    if watch(source) != before:
        raise RuntimeError('the fork disturbed the original')
    return dict(before=before, control_nl=control, cut=cut, loaded=loaded,
                lifted_nl=lifted, stone_nl=on_stone)


def second_half(p,directory,log):
    if watch(p) != log['loaded']:
        raise RuntimeError('the panel or edge changed on reopening')
    log['cuff_nl'] = cufflink(p)
    log['withdrawn'] = watch(p)
    remaining = log['withdrawn']['steel_nl']
    missing = log['lifted_nl'] - log['stone_nl'] - log['cuff_nl'] - remaining
    if abs(missing) > .001:
        raise RuntimeError(f'unaccounted paint on the edge {missing} nL')
    save(p,directory,'Withdrawn',all_lamps=True)


def recover(p,directory,log,landing='jewel'):
    """Take a trace back on the still stained blade, seven pitches to the left."""
    log['landing'] = landing
    log['recut_nl'] = trace(p,landing)
    log['returned_nl'] = 1000*p.lay(*traverse(434,303,-68,3),brush=BLADE,pressure=.80,lean=.25)
    log['new_light'] = p.probe((434,303))[0].color
    log['returned'] = watch(p)
    used = log['withdrawn']['steel_nl'] + log['recut_nl'] - log['returned']['steel_nl']
    if abs(used - log['returned_nl']) > .001:
        raise RuntimeError('the last transfer did not balance')
    save(p,directory,'Returned',all_lamps=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=OUT/'exchange')
    parser.add_argument('--return-from',choices=('jewel','cuff'),default='jewel')
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    with Impasto.replay(json.loads(gzip.decompress(SOURCE.read_bytes()))) as original:
        log = first_half(original,args.out)
    with Impasto.restore(args.out/'Between.wet') as p:
        second_half(p,args.out,log)
        recover(p,args.out,log,args.return_from)
    (args.out/'exchange.json').write_text(json.dumps(log,indent=2)+'\n')
    for k,v in log.items():
        if k.endswith('_nl'):
            print(k, v)


if __name__ == '__main__':
    main()
