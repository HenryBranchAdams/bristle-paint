"""Fit a finite-layer optical depth on blue development marks, then freeze the palette for red lifts."""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image

from lift_photometry import DESIGN, DEST, LINEAR, archive, engine, fitted, locations, make_original, Pair, PAD, save, smudges
from hiding_power import coefficients, slab, srgb


def native(doc, size, scale, donor_only=False):
    w, h = size
    rect = [v * scale for v in (PAD, PAD, w, h)]
    with engine.Engine(doc) as brush:
        if not donor_only:
            brush.record_layers(rect)
        bare = np.frombuffer(brush.pixels(rect)[2], dtype=np.uint8).reshape(h * scale, w * scale, 3)
        for action in doc["actions"][:2] if donor_only else doc["actions"]:
            brush.apply(action)
        full = np.asarray(brush.surface("amount")).reshape(brush.height, brush.width)
        y, x = np.indices((rect[3], rect[2]))
        y += rect[1]
        x += rect[0]
        depth = full[y, x]
        relief = -np.expm1(-np.minimum(8., .62 * full))
        relief[.62 * full >= 8.] = 1
        shade = .031 * (relief[(y+scale).clip(0, brush.height-1), (x+scale).clip(0, brush.width-1)] -
                        relief[(y-scale).clip(0, brush.height-1), (x-scale).clip(0, brush.width-1)])
        shade[depth <= 0] = 0.
        baseline = smudges.raster(brush, [PAD, PAD, w, h], scale)
        layers = None if donor_only else brush.layers(rect)
    return depth, bare, shade, baseline, layers


def camera(reflectance, shade, size):
    codes = np.rint(255 * np.clip(srgb(reflectance) + shade[..., None], 0, 1)).astype(np.uint8)
    return np.asarray(Image.fromarray(codes).resize(size, Image.Resampling.BOX))


def develop(archive_path=None):
    if archive_path:
        smudges.ARCHIVE = archive_path
    fit = fitted()
    cases = []
    with archive() as source:
        for i in fit["training_ids"]:
            pair = Pair(source, i, fit["source_widths"])
            doc = dict(make_original(pair.size, pair.paths, fit, 2), wet_exchange="film_split")
            depth, bare, shade, baseline, _ = native(doc, pair.size, 2, donor_only=True)
            # Exclude any interpolation footprint containing a red mask pixel.
            # Use a geometric region, independent of the simulated/observed intensity at each point.
            t, xy = locations(pair.paths[0], np.linspace(-.65, .65, 51))
            valid = smudges.sample(pair.front.astype(float), xy) == 0
            valid &= (t[:, None] > .05) & (t[:, None] < t[-1] - .05)
            photo = np.asarray(pair.photo, float)
            observed = smudges.sample(photo[:, :, 0], xy) / 255.
            valid &= np.isfinite(observed)
            if not valid.any():
                raise ValueError(f"no isolated blue pixels on development mark {i}")
            # Cross-track bristle phases are unknown. Match a transverse mean per station,
            # requiring at least half the registered band to be clear of the second stroke.
            valid &= (valid.sum(axis=1) >= valid.shape[1] / 2)[:, None]
            stations = valid.any(axis=1)
            def profile(field, xy=xy, valid=valid, stations=stations):
                sampled = smudges.sample(field, xy)
                return (np.where(valid, sampled, 0.).sum(axis=1)[stations] / valid.sum(axis=1)[stations])
            cases.append((i, depth, bare, shade, pair.size, profile, profile(photo[:, :, 0] / 255.),
                          profile(baseline[:, :, 0] / 255.)))
    # Blue absorbs strongly in the red channel. Its hue and thick limit were fixed on the earlier split.
    opaque = LINEAR[fit["palette_srgb"][0][0]]
    def losses(rate):
        k, s = coefficients(opaque, rate)
        errors = []
        for _, depth, bare, shade, size, profile, observed, _ in cases:
            linear = slab(depth, k, s, LINEAR[bare[:, :, 0]])
            codes = np.rint(255 * np.clip(srgb(linear) + shade, 0, 1)).astype("u1")
            image = np.asarray(Image.fromarray(codes).resize(size, Image.Resampling.BOX))
            errors.append(float(((profile(image / 255.) - observed) ** 2).mean()))
        return errors
    # Area averages remove individual hair registration as a fitting target. All eight marks vote equally.
    grid = np.geomspace(.03125, 256., 19)
    losses_by_rate = {float(r): losses(r) for r in grid}
    best = int(np.argmin([np.mean(losses_by_rate[r]) for r in grid]))
    refine = np.geomspace(grid[max(0, best-1)], grid[min(len(grid)-1, best+1)], 13)
    for r in refine:
        if r not in losses_by_rate:
            losses_by_rate[float(r)] = losses(r)
    kappa = min(losses_by_rate, key=lambda r: np.mean(losses_by_rate[r]))
    palette = dict(format="bristle-finite-paint/1", basis="linear-sRGB", coefficient_unit="per native paint depth unit",
                   native_pair=["donor", "receiver"], spectrum_to_linear_srgb=np.eye(3).tolist(),
                   backings={"white":[1.,1.,1.], "black":[0.,0.,0.]}, paints={})
    for key, rgb in zip(palette["native_pair"], fit["palette_srgb"]):
        k, s = coefficients(LINEAR[rgb], kappa)
        palette["paints"][key] = dict(absorption=k.tolist(), scattering=s.tolist(), load_color="#" + bytes(rgb).hex())
    save(DEST / "blue-fit-palette.json", palette)
    save(DEST / "blue-development.json", dict(design=DESIGN["gesture_fit"], training_ids=fit["training_ids"],
        rate_per_depth=kappa, boundaries=[float(grid[0]), float(grid[-1])],
        native_mean_station_rmse=float(np.mean([np.mean((a[-1]-a[-2])**2) for a in cases])**.5),
        selected_mean_station_rmse=float(np.mean(losses_by_rate[kappa])**.5),
        mean_squared_error_by_mark={str(r):v for r,v in sorted(losses_by_rate.items())},
        red_channel="Unmixed blue on white, red channel. Opaque RGB and motions fixed. The fit has no physical thickness scale."))
    print("Frozen blue development fit", kappa, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    develop(parser.parse_args().archive)
