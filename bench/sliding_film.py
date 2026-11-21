"""Isolate tangential film transport under a flat following native bristle trajectories."""
import json

import numpy as np
from rework_trials import Engine, NATIVE_ID, OUT, save
from engine import HAIR_FIELDS


def face_travel(shape, centres, radii, motion, axis):
    """Mean upper-wall travel over each internal face segment, in grid cells."""
    h, w = shape if axis == 0 else shape[::-1]
    normal, along = centres[:, axis], centres[:, 1-axis]
    extent = int(np.ceil(radii.max())) + 1
    offsets = np.arange(-extent, extent+1)
    faces = np.floor(normal).astype(int)[:, None, None] + offsets[None, :, None]
    rows = np.floor(along).astype(int)[:, None, None] + offsets[None, None, :]
    span = np.sqrt(np.maximum(0., radii[:, None, None]**2 - (faces - normal[:, None, None])**2))
    mid = along[:, None, None]
    # Exact length of each circular contact disk intersecting the grid face.
    fraction = np.maximum(0., np.minimum(rows+1, mid+span) - np.maximum(rows, mid-span))
    valid = (faces > 0) & (faces < w) & (rows >= 0) & (rows < h) & (fraction > 0)
    index = (rows*(w-1) + faces-1)[valid]
    weights = np.bincount(index, weights=fraction[valid], minlength=h*(w-1))
    drive = np.bincount(index, weights=(fraction*motion[:, axis, None, None])[valid], minlength=h*(w-1))
    # At overlapping disks average the local wall velocity. The effective
    # covered length of a face cannot exceed the length of the face itself.
    field = (drive/np.maximum(1., weights)).reshape(h, w-1)
    return field if axis == 0 else field.T


def advect(wet, east, south):
    """One conservative upwind step with zero flux at the canvas boundary."""
    x = east * np.where(east > 0, wet[:, :-1], wet[:, 1:])
    y = south * np.where(south > 0, wet[:-1], wet[1:])
    wet[:, :-1] -= x
    wet[:, 1:] += x
    wet[:-1] -= y
    wet[1:] += y


def slide(initial, frames):
    wet = initial.copy()
    steps = 0
    for prev, curr in zip(frames, frames[1:]):
        pressed = np.isin(prev[:, 2], (1, 3)) & np.isin(curr[:, 2], (1, 3))
        if not pressed.any():
            continue
        start = prev[pressed, :2]
        delta = curr[pressed, :2] - start
        radius = curr[pressed, 3]
        travel = np.abs(delta).max()
        if travel == 0:
            continue
        # Each face speed is bounded by the largest hair speed. A wall step
        # under 0.4 cell leaves positive inventory even if four faces drain.
        pieces = int(np.ceil(travel/.4))
        move = delta/pieces
        for k in range(pieces):
            centres = start + (k+.5)*move
            x, y = (face_travel(wet.shape, centres, radius, move, axis) for axis in (0, 1))
            # One wall moving, one stationary, uniform viscosity and no slip
            # gives a linear velocity profile and half the upper-wall flux.
            advect(wet, .5*x, .5*y)
        steps += pieces
    assert wet.min() >= -1e-12 and abs(wet.sum()-initial.sum()) < 2e-12*max(initial.sum(), 1.)
    return wet, steps


def checks():
    y, x = np.mgrid[:20, :36]
    start = np.exp(-((x-18)**2+(y-10)**2)/12)
    start[:, :4] = start[:, -4:] = 0
    # The whole test film lies underneath one broad translating upper wall.
    a = np.array([[18., 10., 1., 100.]])
    b = a.copy()
    b[:, 0] += .3
    forward, _ = slide(start, [a, b])
    reverse, _ = slide(start, [b, a])
    centroid = lambda field: (field*x).sum()/field.sum()
    fwd, rev = centroid(forward)-centroid(start), centroid(reverse)-centroid(start)
    assert abs(fwd-.15) < 1e-12 and abs(rev+.15) < 1e-12
    assert np.array_equal(slide(start, [a, a])[0], start)
    airborne = b.copy()
    airborne[:, 2] = 0
    assert np.array_equal(slide(start, [a, airborne])[0], start)
    assert np.all(slide(start*0, [a, b])[0] == 0)
    return dict(upper_wall_travel=.3, expected_mean_travel=.15, forward=fwd, reverse=rev)


def native_pass(scale, sample_ms, aged=False):
    doc = json.loads((OUT/f"joined/{scale}x/crossing.json").read_text())
    doc.pop("leveling")
    load, donor, wipe, _, crossing, *_ = doc["actions"]
    size = 75*scale
    rect = [0, 0, size, size]
    with Engine(doc) as brush:
        for action in (load, donor, wipe):
            brush.apply(action)
        if aged:
            brush.apply(dict(op="wait", seconds=13*doc["open_seconds"]))
        def plane(field):
            return np.asarray(brush.surface(field, rect), dtype=float).reshape(size, size)
        initial = plane("mobile_tracer")
        total = plane("tracer")
        conversion = brush.volume_unit_mm3*brush.charge["donor_density_mg_per_mm3"]*1000/scale**2
        trace = []
        times = []
        cols = [HAIR_FIELDS.index(k) for k in ("x_px", "y_px", "contact", "radius_px")]
        def record(ms):
            states = np.asarray(brush.hair_states("flat")).reshape(-1, len(HAIR_FIELDS))
            trace.append(states[:, cols].astype(float))
            times.append(ms)
        brush.apply(crossing, observer=record, interval_ms=sample_ms)
        native_after = plane("tracer")
    return doc, crossing, initial, total, trace, times, conversion, native_after


def trial(scale, sample_ms, aged=False):
    doc, crossing, initial, total, trace, times, conversion, native_after = native_pass(scale, sample_ms, aged)
    size = len(total)
    # Bound material stays in place. This impulse test separately transports
    # the mobile blue present at crossing entry. Pickup and release have their
    # own native observation and do not also act on the isolated blue field.
    wet, steps = slide(initial, trace)
    signed = wet - initial
    y, x = np.mgrid[:size, :size]+.5
    first, last = crossing["points"][0], crossing["points"][-1]
    pitch = doc["canvas"]["ground_map"]["mm_per_unit"]/scale
    width = doc["brushes"]["flat"]
    along = (x >= first[1]) & (x < last[1])
    lateral = (y-last[2])/width
    bands = dict(ahead=(x>=last[1]) & (abs(lateral)<=.5),
                 side_negative=along & (lateral>-.5) & (lateral<-.3),
                 side_positive=along & (lateral>.3) & (lateral<.5))
    centre = (x*total).sum()/total.sum()
    def contact(hairs):
        return hairs[np.isin(hairs[:, 2], (1,3))]
    at = min((i for i, f in enumerate(trace) if len(contact(f))),
             key=lambda i: abs(contact(trace[i])[:, 0].mean()-centre))
    under = contact(trace[at])
    lead = (under[:, 0]+under[:, 3]).max()
    ymin, ymax = (under[:, 1]-under[:, 3]).min(), (under[:, 1]+under[:, 3]).max()
    ahead = (x >= lead) & (x < lead+1/pitch) & (y>=ymin) & (y<=ymax)
    mid, _ = slide(initial, trace[:at+1])
    result = dict(scale=scale, sample_ms=sample_ms, max_observed_interval_ms=float(np.diff(times).max()),
        set_undercoat=aged, frames=len(times), steps=steps, starting_donor_ug=total.sum()*conversion,
        mobile_donor_ug=initial.sum()*conversion, relocated_ug=np.maximum(signed, 0).sum()*conversion,
        mass_error_ug=signed.sum()*conversion, centroid_shift_mm_xy=[
            float((signed*v).sum()/total.sum()*pitch) for v in (x, y)],
        native_net_change_ug=(native_after-total).sum()*conversion,
        region_net_ug={k:signed[m].sum()*conversion for k,m in bands.items()},
        crossing_centre=dict(ms=times[at], leading_tip_mm=lead*pitch, initial_blue_ahead_ug=total[ahead].sum()*conversion,
             blue_change_first_mm_ahead_ug=(mid-initial)[ahead].sum()*conversion,
             gap_to_canvas_side_mm=[ymin*pitch, (size-ymax)*pitch]))
    return result, signed.reshape(75,scale,75,scale).sum(axis=(1,3))*conversion


def fixed_inputs():
    _, _, full, _, frames, _, unit, _ = native_pass(4, 4)
    maps = {}
    for scale in (1, 2, 4):
        block = 4//scale
        n = 75*scale
        initial = full.reshape(n,block,n,block).mean(axis=(1,3))
        path = [f*np.array([1/block,1/block,1,1/block]) for f in frames]
        moved, _ = slide(initial, path)
        maps[scale] = (moved-initial).reshape(75,scale,75,scale).sum(axis=(1,3))*unit*block**2
    return dict(relocated_ug={s:np.maximum(v,0).sum() for s,v in maps.items()},
                relative_l1_1x_to_4x=abs(maps[1]-maps[4]).sum()/abs(maps[1]).sum())


def squeeze(scale, rim_mm=.6):
    # Uniform prescribed gap between a circular tool and a stationary ground.
    # Continuity inside the disk sets q_r = -r * dh/dt / 2. Outside, a
    # specified receiving annulus brakes the issuing flow down to zero.
    pitch = .2/scale
    side = 75*scale
    y,x = (np.mgrid[:side,:side]+.5-side/2)*pitch
    radius = 2.5
    height, final = .060, .040
    start = np.full(x.shape,height)
    wet = start.copy()
    def speed_face(r, axis):
        return axis*np.clip((radius+rim_mm-r)/rim_mm, 0, 1)/2
    xx = x[:, :-1]+pitch/2
    yy = y[:-1]+pitch/2
    east = speed_face(np.hypot(xx,y[:, :-1]),xx)
    south = speed_face(np.hypot(x[:-1],yy),yy)
    steps = int(np.ceil((height-final)/final*radius/(.24*pitch)))
    drop = (height-final)/steps
    for i in range(steps):
        gap = height-i*drop
        advect(wet,east*(drop/gap/pitch),south*(drop/gap/pitch))
    # Integrate the fractional disk area in boundary cells. The interior
    # solution is uniform and the analytical target uses the continuous disk.
    fraction = np.zeros_like(wet)
    for dx in ((np.arange(8)+.5)/8-.5)*pitch:
        for dy in ((np.arange(8)+.5)/8-.5)*pitch:
            fraction += np.hypot(x+dx,y+dy)<radius
    fraction /= 64
    exact = np.pi*radius**2*(height-final)
    expelled = ((start-wet)*fraction).sum()*pitch**2
    outside = ((wet-start)*(1-fraction)).sum()*pitch**2
    assert abs(expelled-outside)<1e-12 and abs(wet[side//2, side//2]-final)<1e-12
    return dict(scale=scale, initial_gap_um=height*1000, final_gap_um=final*1000, radius_mm=radius,
        receiving_annulus_mm=rim_mm, expected_mm3=exact, expelled_mm3=expelled, outside_gain_mm3=outside,
        relative_error=expelled/exact-1, central_height_um=wet[side//2,side//2]*1000,
        peak_height_um=wet.max()*1000), wet


def run():
    rows = []
    fields = {}
    for scale in (1, 2, 4):
        row, fields[scale] = trial(scale, 4)
        rows.append(row)
    slow, coarse_time = trial(2, 16)
    set_control, stationary = trial(2, 4, True)
    assert np.all(stationary == 0)
    squeezing = [squeeze(s)[0] for s in (1,2,4)]
    assert abs(squeezing[-1]["relative_error"]) < abs(squeezing[0]["relative_error"])
    def spatial(a,b):
        return float(abs(a-b).sum()/max(abs(a).sum(), 1e-12))
    save(OUT/"sliding-film.json", dict(kernel=NATIVE_ID, couette=checks(), trials=rows,
         fixed_native_input=fixed_inputs(), prescribed_squeeze=squeezing,
         alternative_annuli=[squeeze(4, width)[0] for width in (.3,1.2)],
         time_control=slow, set_control=set_control, signed_map_relative_l1_1x_to_4x=spatial(fields[1],fields[4]),
         signed_map_relative_l1_4ms_to_16ms=spatial(fields[2],coarse_time),
         method="Isolated sliding impulse on the native blue-only wet stripe and measured-in-simulation tip trajectories. Brush pickup, deposition, pressure-driven flow, open-time aging during this short impulse and resting ridge flow are excluded from the transport step. The coupon has closed boundaries."))
    np.savez_compressed(OUT/"sliding-film-fields.npz", **{f"change_{s}x_ug_per_cell":v for s,v in fields.items()})


if __name__ == "__main__":
    run()
