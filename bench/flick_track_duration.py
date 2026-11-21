"""Track individual tips supplying successive sections of the registered fourth flick."""
import hashlib
import json

import numpy as np

from flick_sections import OUT, ROWS
from engine import HAIR_FIELDS
from flick_surface import DONOR
from live_squeeze import EVENT
from prepared_ground import geometry
from pressed_flank import REGISTERED, path
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, baseline, save


STRIPS = (*ROWS, 120, 135, 150)


def contributions(events, crossings):
    tip = events[events["kind"] == 1]
    sections = []
    shares = []
    for y in STRIPS:
        strip = tip[np.abs(tip["y"] - y) <= 1]
        volume = np.bincount(strip["first_hair"], weights=strip["volume"], minlength=crossings.shape[1])
        total = volume.sum()
        share = volume / total if total else np.zeros(hairs)
        shares.append(share)
        sections.append(dict(y=y, volume=float(total), per_hair=volume.tolist(),
                             effective_hairs=float(1 / (share @ share)) if total else 0.))
    overlap = []
    for i, a in enumerate(shares):
        for j, b in enumerate(shares[i+1:], i+1):
            if a.any() and b.any():
                common = np.minimum(a, b)
                pair = dict(y0=sections[i]["y"], y1=sections[j]["y"], common_share=float(common.sum()))
                dx = crossings[j] - crossings[i]
                matched = np.isfinite(dx) & (common > 0)
                if matched.any():
                    weight = common[matched]
                    mean = np.average(dx[matched], weights=weight)
                    pair.update(matched_hairs=int(matched.sum()), matched_share=float(weight.sum()),
                                mean_travel_x_px=float(mean),
                                relative_travel_rms_px=float(np.average((dx[matched]-mean)**2, weights=weight)**.5))
                overlap.append(pair)
    return dict(sections=sections, overlap=overlap)


def main():
    mark = json.loads((REGISTERED / "comparison.json").read_text())["marks"][3]
    rows = []
    for support in ("smooth", "prepared"):
        doc = geometry(baseline(), support, True)
        doc["canvas"]["paper"] = mark["paper"]
        doc["brushes"]["flat"] = 50
        doc["wet_rework"]["contact_boundary"] = "lift_off"
        del doc["leveling"]
        stroke, _, _ = path(doc, mark, "late")
        for law in ("earlier", "exterior_fraction"):
            if law == "exterior_fraction":
                doc["wet_tip_shape"] = law
            for case in ("loaded", "light", "wet", "set"):
                with Engine(doc) as brush:
                    if case in ("wet", "set"):
                        for action in (doc["actions"][0], DONOR, doc["actions"][2]):
                            brush.apply(action)
                        if case == "set":
                            brush.apply(dict(op="wait", seconds=13 * doc["open_seconds"]))
                    height = surface(brush, "free_surface_um")
                    bed = hashlib.sha256(height.tobytes()).hexdigest()
                    if case == "wet":
                        fresh = height
                    if case == "set":
                        np.testing.assert_allclose(height, fresh, rtol=0, atol=.001)
                    brush.apply(dict(doc["actions"][3], amount=.2 if case == "light" else .86,
                                     color="#dfc2b3", tracer=int(case in ("loaded", "light"))))
                    chunks = []
                    previous = None
                    hairs = len(brush.hair_states("flat")) // len(HAIR_FIELDS)
                    crossings = np.full((len(STRIPS), hairs), np.nan)

                    def observe(ms):
                        nonlocal previous
                        states = np.asarray(brush.hair_states("flat")).reshape(hairs, len(HAIR_FIELDS))
                        current = states[:, 2:5].copy()  # x, y and contact
                        if previous is not None:
                            touching = (previous[:, 2] == 1) & (current[:, 2] == 1)
                            for k, y in enumerate(STRIPS):
                                at = y + .5
                                hit = (previous[:, 1] < at) & (at <= current[:, 1]) & touching & np.isnan(crossings[k])
                                fraction = (at - previous[hit, 1]) / (current[hit, 1] - previous[hit, 1])
                                crossings[k, hit] = previous[hit, 0] + fraction * (current[hit, 0] - previous[hit, 0])
                        previous = current

                    brush.apply(stroke, transfer_sink=lambda b: chunks.append(bytes(b)),
                                observer=observe, interval_ms=.1)
                    events = np.frombuffer(b"".join(chunks), dtype=EVENT)
                    deposited = events[events["kind"] != 0]
                    np.testing.assert_allclose(deposited["volume"].sum(),
                                               brush.stats()["last_stroke"]["deposited"], atol=.003)
                    rows.append(dict(support=support, law=law, case=case, bed=bed,
                                     ledger_error=check_ledger(brush)[1],
                                     **contributions(events, crossings)))
    save(OUT / "tip-duration.json", dict(kernel=NATIVE_ID, strip_height_px=3, rows=rows))


if __name__ == "__main__":
    main()
