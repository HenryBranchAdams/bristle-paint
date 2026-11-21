"""Summarize preregistered film, geometry and native-resolution comparisons."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from smudges import CUTS


def read(path):
    return json.loads(path.read_text())


def paired_cases(work, baseline, candidate):
    a, b = [read(work / folder / 'results.json')['results'] for folder in (baseline, candidate)]
    assert [v['mark'] for v in a] == [v['mark'] for v in b]
    for old, new in zip(a, b):
        assert old['reference'] == new['reference']
        assert (work/baseline/old['mark']/'gesture.json').read_bytes() == (work/candidate/old['mark']/'gesture.json').read_bytes()
    return list(zip(a,b))


def compare(pairs, value):
    values = [(value(old), value(new)) for old,new in pairs]
    values = [(a,b) for a,b in values if a is not None and b is not None]
    old,new = np.array(values).T
    return dict(v4=float(np.median(old)), candidate=float(np.median(new)),
                improved=int((new<old).sum()), compared=len(old))


def texture_error(mark):
    return abs(mark['simulation']['near']['trans_change'] - mark['reference']['near']['trans_change'])


def geometry_error(mark, metric, cutoff):
    def value(side):
        m = mark[side]
        return m['reach'][cutoff] if metric == 'reach' else m['near']['occupied_width'][cutoff]
    return abs(value('simulation') - value('reference'))


def film_scores(pairs):
    result = {key: compare(pairs, lambda r: r['film_errors'][key]) for key in ('near','mid')}
    result['texture'] = compare(pairs,texture_error)
    result['geometry'] = {
        metric: {cut: compare(pairs, lambda r: geometry_error(r,metric,cut)) for cut in map(str,CUTS)}
        for metric in ('width','reach')}
    result['registration'] = {key: compare(pairs,lambda r: r['registration_offsets_bw'][key]['near'])
                              for key in ('-0.04','0.04')}
    return result


def scale_scores(work):
    root = work / 'material-scale'
    result = {}
    for mode, scales in [('v4',(2,4)), ('new',(2,4)), ('new-pixel',(4,)), ('new-full',(2,4))]:
        by_scale = {}
        for scale in scales:
            marks = []
            for i in range(12):
                base = 'new' if mode == 'new-pixel' else mode
                if mode == 'new-full':
                    original = 'new-held' if 2 <= i <= 9 else 'final-dev'
                    folders = [work/original, work/'full-density'/f'new-{scale}']
                else:
                    folders = [root/f'{base}-1', root/f'{mode}-{scale}']
                dirs = [folder/f'smudge{i}' for folder in folders]
                with np.load(dirs[0]/'profiles.npz') as a, np.load(dirs[1]/'profiles.npz') as b:
                    assert np.array_equal(a['distance'],b['distance'])
                    near = (a['distance'] >= .125) & (a['distance'] <= 1)
                    delta = float(np.nanmean(abs(a['simulation'][near] - b['simulation'][near])))
                ledgers = [read(d/'result.json')['ledger'] for d in dirs]
                hairs = [[tool['hairs'] for tool in ledger['brushes'].values()] for ledger in ledgers]
                supplied = [ledger['supplied'] for ledger in ledgers]
                if mode in ('new','new-full'):
                    assert hairs[0] == hairs[1] and supplied[0] == supplied[1]
                marks.append(dict(mark=i, near_profile_change=delta, hairs=hairs, supplied=supplied))
            by_scale[scale] = dict(median=float(np.median([m['near_profile_change'] for m in marks])),
                                   maximum=max(m['near_profile_change'] for m in marks), marks=marks)
        result[mode] = by_scale
    return result


def main(work, out):
    dev = paired_cases(work,'v4-dev','final-dev')
    test = paired_cases(work,'v4-held','new-held')
    early = paired_cases(work,'v4-early-lift','new-early-lift')
    assert {r['mark'] for r,_ in test} == {f'smudge{i}' for i in range(2,10)}
    assert {r['mark'] for r,_ in dev} == {'smudge0','smudge1','smudge10','smudge11'}
    records = []
    for cohort,pairs in [('development',dev),('held-out',test),('held-out earlier lift',early)]:
        for a,b in pairs:
            record = dict(cohort=cohort,mark=a['mark'],v4_near_profile_error=a['film_errors']['near'],
                          new_near_profile_error=b['film_errors']['near'])
            for label,data in [('oil',a['reference']),('v4',a['simulation']),('new',b['simulation'])]:
                record[label+'_mean_center_signal'] = data['near']['mean_signal']
                record[label+'_transverse_change'] = data['near']['trans_change']
                for cut in map(str,CUTS):
                    record[label+'_occupied_width_'+cut] = data['near']['occupied_width'][cut]
                    record[label+'_reach_'+cut] = data['reach'][cut]
            records.append(record)
    out.mkdir(parents=True,exist_ok=True)
    with (out/'per-mark.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
    landings = {}
    for tag in ('v4','new'):
        landings[tag] = {}
        for scale in (1,2,4):
            data = read(work/'landings'/f'{tag}-{scale}'/'result.json')
            assert all(data[k] for k in ('aged_equals_absent','wiped_lands_clean','air_lands_clean','crop_exact'))
            landings[tag][scale] = [r['thresholds']['4']['area'] for r in data['landings']]
    result = dict(development=film_scores(dev), held_out=film_scores(test),
        earlier_lift=film_scores(early), resolution=scale_scores(work), clean_landings=landings,
        native_kernels={'v4':read(work/'v4-held/results.json')['kernel'],
                        'candidate':read(work/'new-held/results.json')['kernel']})
    (out/'scores.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('work',type=Path)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    main(args.work,args.out)
