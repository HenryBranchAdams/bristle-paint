"""Check an experimental moving sheet on a wet stripe and two clean prints."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import connected_sheet as candidate
import engine
from coat_pulses import FINE
from group_release_replay import profile
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from material_grid import regrid
from prepared_ground import geometry

CASES = ('prepared', 'smooth', 'fine-movement', 'fine-pitch')
STORES = ('tip', 'belly', 'skin', 'pocket')


@contextmanager
def kernel(finer_motion):
    """Compile a scratch copy with only the requested experimental hooks."""
    with TemporaryDirectory(prefix='bristle-wet-kernel-') as folder:
        temp = Path(folder)
        trial = temp / 'bristle.cpp'
        source = engine.SOURCE.read_text()
        for old, new in [*candidate.HOOKS, *(FINE if finer_motion else [])]:
            if source.count(old) != 1:
                raise ValueError(f'expected a unique C++ hook {old!r}')
            source = source.replace(old, new)
        trial.write_text(source + '\n' + candidate.ABI)
        for header in engine.SOURCE.parent.glob('*.hpp'):
            (temp / header.name).symlink_to(header)
        with patch.object(engine, 'SOURCE', trial), patch.object(engine, 'ROOT', temp), patch.object(engine, '_BINDING', None):
            engine.compile_native(temp / 'bin' / engine.native_name())
            lib = engine.binding()
            candidate.configure(lib)
            yield lib


def sha(data):
    return hashlib.sha256(data).hexdigest()


def plane(brush, field):
    return np.asarray(brush.surface(field)).reshape(brush.height, brush.width)


def rgb(brush):
    width, height, pixels = brush.pixels()
    return np.frombuffer(pixels, np.uint8).reshape(height, width, 3)


def prefix(brush):
    paint = plane(brush, 'amount')
    thickness = paint * brush.config['canvas']['ground_map']['paint_unit_um']
    stores = brush.brush_inventory('flat')['stores']
    return dict(
        sha256=dict(rgb=sha(brush.pixels()[2]), paint=sha(paint.tobytes()),
                    tagged=sha(plane(brush, 'tracer').tobytes()), mobile=sha(plane(brush, 'mobile').tobytes()),
                    hairs=sha(np.asarray(brush.hair_states('flat')).tobytes())),
        stripe=dict(native_volume=float(paint.sum(dtype=float) / brush.pixels_per_unit**2),
                    sites_ge_5_um=int((thickness >= 5).sum()), peak_um=float(thickness.max())),
        initial_brush={store: [stores[store]['native_volume'], stores[store]['native_donor_volume']] for store in STORES},
    )


def stroke(brush, action, clean=False):
    prior = plane(brush, 'amount') if clean else None
    blocks = []
    brush.apply(action, transfer_sink=lambda block: blocks.append(bytes(block)))
    tape = np.frombuffer(b''.join(blocks), EVENT)
    if clean:
        assert not prior[tape['y'], tape['x']].any(), 'receiver contacted older paint'
    stats = brush.stats()
    total, tagged = stats['last_stroke'], stats['tracer']
    deposited = tape['kind'] > 0
    np.testing.assert_allclose(
        [tape['volume'][deposited].sum(), tape['donor'][deposited].sum(), tape['donor'][~deposited].sum()],
        [total['deposited'], tagged['last_deposited'], tagged['last_picked_up']], atol=.002, rtol=0,
    )
    canvas_tag = plane(brush, 'tracer').sum(dtype=float) / brush.pixels_per_unit**2
    donor_error = float(tagged['supplied'] - tagged['wiped'] - sum(tagged['on_brushes'].values()) - canvas_tag)
    assert max(abs(stats['balance_error']), abs(donor_error)) < .005
    sheet = tape['kind'] == 3
    return dict(
        paint=total['deposited'], picked_up=total['picked_up'],
        tag=tagged['last_deposited'], tag_pickup=tagged['last_picked_up'],
        sheet=float(tape['volume'][sheet].sum()), sheet_tag=float(tape['donor'][sheet].sum()),
        pressure=total['displaced_volume'], pressure_tag=total['displaced_donor'],
        brush_tag=tagged['on_brushes'].get('flat'), canvas_tag=float(canvas_tag),
        balances=[stats['balance_error'], donor_error], rgb_sha256=sha(brush.pixels()[2]),
    )


def tail(brush, crossing):
    start = int(crossing['points'][-3][1])
    um = brush.config['canvas']['ground_map']['paint_unit_um']
    wet = plane(brush, 'amount')[:, start:] * um
    _, xs = np.nonzero(wet >= 1)
    return dict(start_x=start, last_x_ge_1_um=int(xs.max()) + start if xs.size else None,
                sites_ge_5_um=int((wet >= 5).sum()))


def trial(doc, select, donor_active, crossing_active):
    load, stripe, wipe, red, crossing = doc['actions'][:5]
    with engine.Engine(doc) as brush:
        select(brush, donor_active)
        brush.apply(load)
        donor = stroke(brush, stripe)
        brush.apply(wipe)
        brush.apply(red)
        initial = prefix(brush)
        stripe_rgb = rgb(brush)
        select(brush, crossing_active)
        transfer = stroke(brush, crossing)
        transfer['tail'] = tail(brush, crossing)
        transfer_rgb = rgb(brush)
        prints = [stroke(brush, action, clean=True) for action in receiver_actions(doc)]
        return dict(donor=donor, initial=initial, crossing=transfer, prints=prints), (stripe_rgb, transfer_rgb, rgb(brush))


def pixel_delta(previous, current):
    d = np.abs(previous.astype('int16') - current.astype('int16'))
    return dict(changed=int(np.any(d, axis=2).sum()), max_code=int(d.max()), mean_code=float(d.mean()))


def control(doc, select, include_full):
    stock, base = trial(doc, select, False, False)
    match, same_prefix = trial(doc, select, False, True)
    assert stock['initial'] == match.pop('initial'), 'pre-crossing state changed'
    assert stock['donor'] == match.pop('donor'), 'donor stroke differs'
    images = {'Stock': base, 'Same stripe': same_prefix}
    match['final_rgb_vs_stock'] = pixel_delta(base[-1], same_prefix[-1])
    result = dict(stock=stock, matched_prefix=match, matched_prefix_verified=True)
    if include_full:
        full, from_load = trial(doc, select, True, True)
        full['prefix_rgb_vs_stock'] = pixel_delta(base[0], from_load[0])
        full['crossing_rgb_vs_matched'] = pixel_delta(same_prefix[1], from_load[1])
        full['final_rgb_vs_matched'] = pixel_delta(same_prefix[-1], from_load[-1])
        result['from_first_load'] = full
        images['From first load'] = from_load
    return result, images


def plate(path, images):
    height, width, _ = next(iter(images.values()))[-1].shape
    board = Image.new('RGB', (width * len(images), height + 20), '#faf7f1')
    draw = ImageDraw.Draw(board)
    for column, (label, sequence) in enumerate(images.items()):
        draw.text((width * column + 4, 3), label, fill='black')
        board.paste(Image.fromarray(sequence[-1]), (width * column, 20))
    board.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', type=int, default=8, help='connected-sheet trial bit mask')
    parser.add_argument('--case', nargs='+', choices=CASES, default=CASES)
    parser.add_argument('--matched-only', action='store_true', help='omit the distinct candidate donor-stripe arm')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    source = (ROOT / 'studies/artist-flat.json').read_bytes()
    doc = json.loads(source)
    doc.pop('leveling', None)
    profile(doc)
    rows = {}
    for finer in (False, True):
        cases = [case for case in args.case if (case == 'fine-movement') == finer]
        if not cases:
            continue
        with kernel(finer) as lib:
            def select(brush, active):
                lib.bp_trial_connected_sheet(brush.handle, args.mode if active else 0, 0)
            for case in cases:
                fixture = doc
                if case == 'smooth':
                    fixture = geometry(doc, 'smooth', large=True)
                elif case == 'fine-pitch':
                    fixture = regrid(doc, 8)
                result, images = control(fixture, select, not args.matched_only)
                rows[case] = result
                plate(args.output / f'{case}.png', images)
                print(case, 'done', flush=True)
    report = dict(engine=engine.ENGINE_ID, native=engine.NATIVE_ID, study_sha256=sha(source),
                  candidate_sha256=sha(Path(candidate.__file__).read_bytes()), candidate_mode=args.mode, cases=rows)
    (args.output / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
