"""Independent finite-volume reference for a mobile Bingham film on a fixed bed.

The capillary coefficient is one. Length, film depth, yield threshold and time
are nondimensional. Film and passive tracer are cell averages. Closed sides
have a reflected free surface and zero outward flux. A dry contact line is pinned.
"""
import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np


def face_fluxes(film, bed, dx, threshold, periodic):
    surface = film + bed
    boundary = "wrap" if periodic else "edge"
    z = np.pad(surface, 1, mode=boundary)
    pressure = (4 * surface - z[1:-1, :-2] - z[1:-1, 2:] - z[:-2, 1:-1] - z[2:, 1:-1]) / dx**2
    p = np.pad(pressure, 1, mode=boundary)
    drive_x = (p[1:-1, :-2] - p[1:-1, 2:]) / (2 * dx)
    drive_y = (p[:-2, 1:-1] - p[2:, 1:-1]) / (2 * dx)

    def face(axis, normal, transverse):
        neighbor = np.roll(film, -1, axis)
        height = (film + neighbor) / 2
        tangent = (transverse + np.roll(transverse, -1, axis)) / 2
        stress = height * np.hypot(normal, tangent)
        ratio = np.zeros_like(film)
        if threshold:
            np.divide(threshold, stress, out=ratio, where=stress > 0)
            np.minimum(ratio, 1, out=ratio)
        flux = height**3 * normal * (1 - ratio)**2 * (1 + ratio / 2)
        flux[(film == 0) | (neighbor == 0)] = 0
        return flux, stress

    east, stress_e = face(1, (pressure - p[1:-1, 2:]) / dx, drive_y)
    south, stress_s = face(0, (pressure - p[2:, 1:-1]) / dx, drive_x)
    if not periodic:
        east[:, -1] = 0
        south[-1, :] = 0
    return east, south, max(float(stress_e.max()), float(stress_s.max()))


def divergence(east, south):
    # The same signed flux enters one cell and leaves its neighbor.
    return (east - np.roll(east, 1, 1)) + (south - np.roll(south, 1, 0))


def evolve(initial, duration, *, bed=0.0, dx=1.0, threshold=0.0, tracer=None,
           periodic=False, courant=.022):
    film = np.array(initial, dtype=np.float64, copy=True)
    if film.ndim != 2 or not np.all(np.isfinite(film)) or film.min() < 0:
        raise ValueError("film must be a finite nonnegative 2D field")
    if not all(math.isfinite(v) for v in (dx, duration, threshold, courant)):
        raise ValueError("solver settings must be finite")
    if not (dx > 0 and duration >= 0 and threshold >= 0 and 0 < courant < 1/32):
        raise ValueError("invalid grid spacing, duration, yield threshold or stability factor")
    if np.shape(bed) not in ((), film.shape) or not np.all(np.isfinite(bed)):
        raise ValueError("bed must be finite and scalar or the same shape as the film")
    ink = None if tracer is None else np.array(tracer, dtype=np.float64, copy=True)
    if ink is not None and (ink.shape != film.shape or not np.all(np.isfinite(ink))
                            or (ink < 0).any() or (ink > film).any()):
        raise ValueError("tracer amount must be between zero and mobile depth in each cell")
    elapsed, steps = 0.0, 0
    while elapsed < duration and film.max() > 0:
        east, south, _ = face_fluxes(film, bed, dx, threshold, periodic)
        if not np.any(east) and not np.any(south):
            break
        dt = min(duration - elapsed, courant * dx**4 / film.max()**3)
        outgoing = (np.maximum(east, 0) + np.maximum(south, 0)
                    + np.maximum(-np.roll(east, 1, 1), 0) + np.maximum(-np.roll(south, 1, 0), 0))
        donors = outgoing > 0
        dt = min(dt, .95 * dx * np.min(film[donors] / outgoing[donors]))
        if ink is not None:
            concentration = np.divide(ink, film, out=np.zeros_like(film), where=film > 0)
            ink_e = east * np.where(east >= 0, concentration, np.roll(concentration, -1, 1))
            ink_s = south * np.where(south >= 0, concentration, np.roll(concentration, -1, 0))
            ink -= (dt / dx) * divergence(ink_e, ink_s)
        film -= (dt / dx) * divergence(east, south)
        elapsed += dt
        steps += 1
    return film, ink, steps


def mode_test(cells, wave, yield_fraction=0):
    y, x = np.indices((cells, cells), dtype=float) + .5
    dx = 2 * np.pi / cells
    mode = np.cos(dx * (wave[0] * x + wave[1] * y))
    film = 1 + .003 * mode
    # Both the continuum domain and the physical wavelength stay fixed under refinement.
    wavenumber = math.hypot(*wave)
    duration = 1 / wavenumber**4
    peak = face_fluxes(film, 0, dx, 0, True)[2]
    final, _, steps = evolve(film, duration, dx=dx, threshold=yield_fraction * peak, periodic=True)
    amplitude = np.sum((final - 1) * mode) / np.sum((film - 1) * mode)
    return dict(cells=cells, dx=dx, wave=wave, wavenumber=wavenumber, solver_time=duration,
                initial_yield_fraction=yield_fraction, steps=steps,
                remaining_amplitude=float(amplitude), analytical_newtonian=math.exp(-1),
                unchanged=bool(np.array_equal(film, final)),
                relative_volume_error=float(abs(final.sum() / film.sum() - 1)))


def controls():
    waves = ((5, 0), (0, 5), (3, 4))
    modes = [mode_test(n, wave) for n in (40, 80) for wave in waves]
    exact = math.exp(-1)
    for coarse, fine in zip(modes[:3], modes[3:]):
        assert abs(fine["remaining_amplitude"] - exact) < abs(coarse["remaining_amplitude"] - exact)
        assert abs(fine["remaining_amplitude"] - exact) < .012
    assert abs(modes[3]["remaining_amplitude"] - modes[4]["remaining_amplitude"]) < 1e-10
    assert all(r["relative_volume_error"] < 1e-12 for r in modes)
    yielding = mode_test(80, (5, 0), .5)
    arrested = mode_test(40, (3, 4), 1.1)
    assert abs(yielding["remaining_amplitude"] - .87275) < .015 and arrested["unchanged"]

    y, x = np.indices((25, 37), dtype=float)
    film = .35 + .8 * np.exp(-((x - 8)**2 / 35 + (y - 16)**2 / 7))
    film[:, 29:] = 0
    bed = .2 + .18 * np.cos(x * .7 + y * .23)
    tracer = film * np.where((x.astype(int) % 6) < 2, .9, .05)
    def advance(amount, dye, duration, courant=.022):
        return evolve(amount, duration, tracer=dye, bed=bed, threshold=.0003, courant=courant)[:2]
    result, ink = advance(film, tracer, .75)
    half, ink_half = advance(film, tracer, .375)
    split, ink_split = advance(half, ink_half, .375)
    fine, _ = advance(film, tracer, .75, .011)
    finest, _ = advance(film, tracer, .75, .0055)
    flat = np.ones((8, 11))
    frozen, same_dye, _ = evolve(flat, 1, tracer=flat * .3)
    closed = dict(volume_error=float(abs(result.sum() / film.sum() - 1)),
                  tracer_error=float(abs(ink.sum() / tracer.sum() - 1)),
                  min_film=float(result.min()), min_tracer=float(ink.min()),
                  max_tracer_excess=float(np.maximum(ink - result, 0).max()),
                  tracer_redistribution=float(np.abs(ink - tracer).sum()),
                  new_wet_cells=int(np.count_nonzero(result[film == 0])),
                  max_split_wait_difference=float(np.max(abs(split - result))),
                  max_split_tracer_difference=float(np.max(abs(ink_split - ink))),
                  coarse_to_fine=float(np.max(abs(result - fine))),
                  fine_to_finer=float(np.max(abs(fine - finest))),
                  flat_stationary=bool(np.array_equal(frozen, flat) and np.array_equal(same_dye, flat * .3)))
    assert closed["volume_error"] < 1e-12 and closed["tracer_error"] < 1e-12
    assert closed["min_film"] >= 0 and closed["min_tracer"] >= 0 and closed["max_tracer_excess"] < 1e-12
    assert closed["tracer_redistribution"] > 0 and closed["new_wet_cells"] == 0 and closed["flat_stationary"]
    assert closed["fine_to_finer"] < closed["coarse_to_fine"]
    assert max(closed["max_split_wait_difference"], closed["max_split_tracer_difference"]) < 1e-5
    return dict(newtonian_modes=modes, partial_yield=yielding, arrested=arrested, closed_film=closed)


def stroke_sections():
    from coupons import Engine, NATIVE_ID, plane, read_study
    study = read_study("straight-and-crossing")
    records, summaries = [], {}
    for name, through in (("straight", 2), ("crossing", 4)):
        with Engine(study) as engine:
            for action in study["actions"][:through]:
                engine.apply(action)
            original = plane(engine, "amount").astype(float)
            mobile = np.minimum(original, plane(engine, "mobile").astype(float))
        # A sealed window contains the measured section with a margin on every side.
        ys, xs = slice(60, 215), slice(55, 210)
        full = original[ys, xs]
        wet = mobile[ys, xs]
        bed = full - wet
        final, _, steps = evolve(wet, .24, bed=bed, threshold=.025)
        after = bed + final
        station = 110 - xs.start
        for j in range(full.shape[0]):
            records.append((name, 110, ys.start+j, full[j, station], after[j, station]))
        summaries[name] = dict(crop_xywh=[xs.start, ys.start, full.shape[1], full.shape[0]],
                               steps=steps, maximum_depth_change=float(abs(after-full).max()),
                               initial_peak=float(full.max()), final_peak=float(after.max()),
                               relative_volume_error=float(abs(after.sum()/full.sum()-1)),
                               section_maximum_change=float(abs(after[:, station]-full[:, station]).max()))
        assert summaries[name]["relative_volume_error"] < 1e-12
        assert summaries[name]["section_maximum_change"] > 0
    return records, dict(release_kernel=NATIVE_ID, solver_time=.24, yield_threshold=.025,
                         motion="Offline evolution of the frozen release field on a sealed window",
                         aging="Immobile bed held fixed for this diagnostic", strokes=summaries)


def draw_sections(rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.55), sharex=True, sharey=True)
    fig.subplots_adjust(left=.085, right=.98, bottom=.23, top=.73, wspace=.12)
    fig.text(.04, .91, "How two deposited ridges respond to rest", size=20, weight="bold")
    fig.text(.04, .83, "The same native paint deposits before and after an offline leveling step", size=11)
    for ax, name, title in zip(axes, ("straight", "crossing"), ("Straight pull", "Wiped brush through a wet stripe")):
        selected = [row for row in rows if row[0] == name]
        y, release, evolved = zip(*(row[2:] for row in selected))
        ax.plot(y, release, color="#817c78", lw=1.3, label="At brush release")
        ax.plot(y, evolved, color="#1b6486", lw=1.7, ls="--", label="After leveling")
        ax.set_title(title, loc="left", size=11)
        ax.set_xlabel("Canvas row at x = 110 px")
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=.2)
    axes[0].set_ylabel("Local paint per area (engine units)")
    axes[0].legend(frameon=False, fontsize=9, loc="upper right")
    fig.text(.04, .045, "Sealed 155 × 155 pixel windows. The elapsed interval is 0.24 model units. Physical relaxation time is uncalibrated.", size=9)
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    tests = controls()
    rows, frozen = stroke_sections()
    with (out / "ridge-2d-sections.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("stroke", "x_px", "y_px", "release_amount_per_area", "evolved_amount_per_area"))
        writer.writerows(rows)
    (out / "ridge-2d.json").write_text(json.dumps(dict(controls=tests, release_fields=frozen),
                                                  indent=2, allow_nan=False) + "\n")
    draw_sections(rows, out / "ridge-2d-sections.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
