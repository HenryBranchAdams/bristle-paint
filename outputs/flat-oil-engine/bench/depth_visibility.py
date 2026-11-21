"""Test whether a single visibility threshold on frozen donor depth can explain a scanned wipe."""
import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import zipfile

import numpy as np
from PIL import Image

from native_transfer import FlowEngine, smudges
from native_strokes import NATIVE_ID


@dataclass
class Swipe:
    name: int
    depth: np.ndarray
    rendered: np.ndarray
    observed: np.ndarray

    def __post_init__(self):
        self.positive = np.sort(self.depth[self.observed])
        self.negative = np.sort(self.depth[~self.observed])
        if not self.positive.size or not self.negative.size:
            raise ValueError(f"swipe {self.name} lacks one class on the common bare support")

    def loss(self, cutoffs):
        misses = np.searchsorted(self.positive, cutoffs) / self.positive.size
        false_alarms = 1 - np.searchsorted(self.negative, cutoffs) / self.negative.size
        return (misses + false_alarms) / 2

    def compare(self, prediction):
        fp = int(np.count_nonzero(prediction & ~self.observed))
        fn = int(np.count_nonzero(~prediction & self.observed))
        return dict(false_visible=fp, missed_visible=fn,
                    predicted_visible_fraction=float(prediction.mean()),
                    balanced_error=float((fp / self.negative.size + fn / self.positive.size) / 2))


def best_cutoff(swipes):
    # Compare every boundary available to a monotone response, weighting each scan equally.
    values = np.unique(np.concatenate([s.depth for s in swipes]))
    cutoffs = np.r_[np.nextafter(0., 1.), values[values > 0], np.nextafter(values[-1], np.inf)]
    losses = np.mean([s.loss(cutoffs) for s in swipes], axis=0)
    return float(cutoffs[np.argmin(losses)])


def acquire(index, archive, tmp, published, save_grid=None):
    args = SimpleNamespace(geometry=1., scale=1, calibrated=True, color="#2638af",
                           release_widths=0, out=tmp)
    record = smudges.case(index, archive, args, FlowEngine)
    near = record["simulation"]["near"]["occupied_width"]["0.12"]
    if not np.isclose(near, published[str(index)]["flow"]["width_at_12pct"], rtol=0, atol=1e-12):
        raise ValueError(f"swipe {index} differs from the saved replay")
    case = tmp / f"smudge{index}"
    with np.load(case / "profiles.npz") as data:
        distance, scan, native = (data[key] for key in ("distance", "reference", "simulation"))
    doc = json.loads((case / "gesture.json").read_text())
    doc["actions"][0]["tracer"] = 1
    width, height = record["crop_wh"]
    rect = [24, 24, width, height]
    stem = smudges.FOLDER + f"smudge{index}"
    mask = np.asarray(smudges.read_image(archive, stem + "_backmask.png", "L").resize(
        (width, height), Image.Resampling.NEAREST)) < 128
    shape = smudges.path_geometry(smudges.read_ribs(archive, stem)[-1], (width, height))
    along, xy, donor, _ = smudges.grid(shape, mask)
    np.testing.assert_array_equal(distance, along)
    with FlowEngine(doc) as e:
        for action in doc["actions"][:2]:
            e.apply(action)
        def sample_depth():
            amounts = np.asarray(e.surface("tracer", rect)).reshape(height, width)
            return smudges.sample(amounts, xy)
        before = sample_depth()
        e.apply(doc["actions"][2])
        after = sample_depth()
    near = (along >= .125) & (along <= 1.)
    registered = (~donor & np.isfinite(scan) & np.isfinite(native) & np.isfinite(after)
                  & (before <= 1e-6) & near[:, None])
    if save_grid is not None:
        np.savez_compressed(save_grid, distance_bw=along[near], across_bw=smudges.ACROSS,
                            valid=registered[near], depth=after[near], observed=scan[near], native=native[near])
    return Swipe(index, after[registered], native[registered] >= .12, scan[registered] >= .12)


def exact_checks():
    perfect = Swipe(0, np.array([0, .2, .3, .4]), np.array([False, False, True, True]),
                    np.array([False, False, True, True]))
    ambiguous = Swipe(1, np.array([0., .2, .2, .3]), perfect.rendered, perfect.observed)
    for swipe, expected in ((perfect, 0.), (ambiguous, .25)):
        threshold = best_cutoff([swipe])
        assert np.isclose(swipe.loss(threshold), expected)
        assert np.isclose(swipe.compare(swipe.depth >= threshold)["balanced_error"], expected)


def run(out):
    exact_checks()
    if hashlib.sha256(smudges.ARCHIVE.read_bytes()).hexdigest() != smudges.EXPECTED_ARCHIVE:
        raise ValueError("unexpected physical scan archive")
    published = json.loads((out / "scanned-smudges.json").read_text())
    with zipfile.ZipFile(smudges.ARCHIVE) as archive, TemporaryDirectory() as tmp:
        swipes = [acquire(i, archive, Path(tmp), published, out / "weak-swipe-samples.npz" if i == 8 else None)
                  for i in range(12)]
    cases = {}
    for s in swipes:
        held = best_cutoff([other for other in swipes if other is not s])
        best = best_cutoff([s])
        cases[str(s.name)] = dict(samples=int(s.depth.size),
            observed_visible=int(s.positive.size), observed_clear=int(s.negative.size),
            measured_visible_fraction=float(s.observed.mean()), current_renderer=s.compare(s.rendered),
            threshold_from_other_eleven=held, other_eleven=s.compare(s.depth >= held),
            best_threshold_on_this_scan=best, best_on_this_scan=s.compare(s.depth >= best))
    methods = ("current_renderer", "other_eleven", "best_on_this_scan")
    result = dict(kernel=NATIVE_ID, reference_contrast=.12, before_native_max_depth=1e-6,
                  sample_distance_brush_widths=[.125, 1.], rule="visible if local donor depth >= threshold",
                  loss="Mean of the false-visible rate on clear samples and missed-visible rate on visible samples",
                  comparison="All twelve marks previously used for engine evaluation. Each other-eleven cutoff omits the scored mark.",
                  mean_balanced_error={m:float(np.mean([c[m]["balanced_error"] for c in cases.values()]))
                                       for m in methods}, cases=cases)
    (out / "depth-visibility.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    run(parser.parse_args().evidence)
