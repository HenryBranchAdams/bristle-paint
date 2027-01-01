"""How much of the glint reaches the wave? Reopen one action before the press."""
import gzip
import hashlib
import json
from pathlib import Path

from bristle_paint import Impasto
from experiments.voice.rival.hand import OUT
from experiments.voice.rival.wave import EYE, RIPPLE


def read(suffix=''):
    path = Path(__file__).with_name('Once-Over-Water'+suffix+'.json.gz')
    return json.loads(gzip.decompress(path.read_bytes()))


def threshold(p, at, pressure):
    """Predict first touch from topography alone, before evolving either film.

    Compare three estimates. First try the tallest pair over wet paint.
    Next exclude locations propped apart by adjacent dry ridges. Finally
    exclude films below the solver's minimum gap. These are tests of the
    model in impasto_press.hpp, not calibrated physical measurements.
    """
    w, h = EYE[2:]
    eye = p.surface(crop=EYE)
    wet = p.surface('wet_um', crop=EYE)
    sea = p.surface(crop=(*at, w, h))
    pairs = [eye[i]+sea[(h-1-i//w)*w+i%w] for i in range(w*h)]
    solids = [z-m for z, m in zip(pairs, wet)]
    fall = p.pitch_um * (.19 + .40*pressure)
    limits = [0., 0., 0.]
    # Brute force the supporting height at the wet sites. The native code
    # instead propagates this bound via four sweeps of the contact patch.
    for i, m in enumerate(wet):
        if m <= 0:
            continue
        limits[0] = max(limits[0], pairs[i])
        support = max(z - fall*(abs(i%w-j%w)+abs(i//w-j//w))
                      for j, z in enumerate(solids))
        if support < pairs[i]:
            limits[1] = max(limits[1], pairs[i])
            if m > .5:
                limits[2] = max(limits[2], pairs[i])
    return limits


def inventory(p, crop):
    return sum(p.surface('wet_um', crop=crop))*p.pitch_um**2/1e6


def touch(p, pressure, dx=0, dy=0, spacer=None):
    at = (RIPPLE[0]+dx, RIPPLE[1]+dy)
    limits = threshold(p, at, pressure) if spacer is not None else None
    before = inventory(p, EYE)
    with p.fork() as q:
        v = q.fold(EYE, at=at, axis='y', pressure=pressure, gap_um=spacer, ms=87, peel=11)
        eye = inventory(q, EYE)
        wave = inventory(q, (*at, *EYE[2:]))
        if abs(before-eye-wave) > 1e-5 or abs(wave-v['to_target']*1000) > 1e-5:
            raise RuntimeError('the glint does not balance in nL')
        if limits and (limits[-1] > spacer) != (wave > 0):
            raise RuntimeError(f'contact prediction failed at {at}')
        if spacer is None and pressure == .75:
            if json.loads(json.dumps(q.journal())) != read():
                raise RuntimeError('the final action changed')
        return dict(at=at, pressure=pressure, spacer_um=spacer, gap_um=v['gap_um'],
                    peak_supported_reachable_um=limits, contact_mm2=v['contact_mm2'],
                    initial_nl=before, eye_nl=eye, wave_nl=wave)


def measure(p):
    if abs(p.stats()['wet']*1000 - inventory(p, EYE)) > 1e-5:
        raise RuntimeError('there is wet paint outside the glint')
    original = hashlib.sha256(p.surface()).digest()
    data = dict(pressure=[touch(p, x) for x in (.18, .32, .52, .75, .95)],
                tall=[touch(p, .75, 9, j, 1050) for j in range(-6, 1)],
                offset=[touch(p, .75, i, 0, 1000) for i in range(10)])
    if hashlib.sha256(p.surface()).digest() != original:
        raise RuntimeError('fork disturbed the source')
    return data


def main():
    with Impasto.replay(read('-before')) as p:
        result = measure(p)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/'Waterline.json').write_text(json.dumps(result, indent=2)+'\n')
    for label, rows in result.items():
        print(label, 'nL', *(round(row['wave_nl'], 6) for row in rows))


if __name__ == '__main__':
    main()
