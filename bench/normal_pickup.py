"""Separate donor pickup during approach, a stationary hold and pressure release."""
import hashlib
import json

import numpy as np

from live_squeeze import EVENT
from prepared_ground import geometry
from swept_transfer import OUT
from rework_trials import ROOT, Engine, NATIVE_ID, save


def measure(source, slide, hold, release, candidate, blank=False):
    doc = dict(source, open_seconds=86400)
    doc.pop("leveling")
    peak = 70.
    lift_at = peak+hold
    # In the slide control the head travels one brush width along the donor.
    # The final position, brush orientation and peak pressure are identical.
    stroke = dict(op="stroke",brush="flat",points=[
        [0,112,150-slide,0,0], [peak,112,150-slide,.75,0],
        [lift_at,112,150,.75,0], [lift_at+release,112,150,0,0]])
    flow = np.zeros((3,2))
    def trace(data):
        ev = np.frombuffer(data,dtype=EVENT)
        phases = np.searchsorted([peak,lift_at],ev["ms"],side="left")
        np.add.at(flow, (phases,(ev["kind"]!=0).astype(int)),ev["donor"])
    with Engine(doc) as brush:
        load, donor, wipe = doc["actions"][:3]
        brush.apply(load)
        if not blank:
            brush.apply(donor)
        brush.apply(wipe)
        initial = hashlib.sha256(brush.surface("tracer")).hexdigest()
        donor_before = brush.stats()["on_paper"]
        patch = [82, 75, 62, 90]
        def relief_span():
            heights = brush.surface("free_surface_um", patch)
            low, high = np.percentile(heights, [5, 95])
            return float(high-low)
        relief_before = relief_span()
        assert brush.stats()["brushes"]["flat"]["load"]==0
        if candidate:
            # Both receiver arms see the exact same donor deposit.
            brush.lib.bp_integrate_footprint(brush.handle,2)
            brush.lib.bp_coated_contact(brush.handle,2)
        brush.apply(stroke, transfer_sink=trace)
        state = brush.stats()
        relief_after = relief_span()
        held = state["tracer"]["on_brushes"]["flat"]
        np.testing.assert_allclose(flow[:,0].sum(),state["tracer"]["last_picked_up"],rtol=1e-6,atol=1e-6)
        np.testing.assert_allclose(flow[:,0].sum()-flow[:,1].sum(),held,rtol=1e-5,atol=1e-5)
        deposits=[]
        for action in doc["actions"][5:7]:
            brush.apply(action)
            deposits.append(brush.stats()["tracer"]["last_deposited"])
        last=brush.stats()
        assert abs(last["balance_error"])<4e-6*max(1,last["supplied"])
        if blank:
            assert held==0 and not any(deposits)
    return dict(support=source["canvas"]["ground_map"]["sample_id"], donor_before=donor_before,
                relief_patch_xywh=patch, free_relief_span_um=[relief_before,relief_after], slide_pixels=slide,hold_or_slide_ms=hold,lift_ms=release,candidate=candidate,blank=blank,
                donor_hash=initial,phases_pickup_deposit=flow.tolist(),held_on_lift=held,
                gross_clean_prints=deposits,final_balance_error=last["balance_error"])


def main():
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[measure(starter,slide,hold,release,on) for slide in (0,60) for hold in (80,800)
          for release in (40,400) for on in (False,True)]
    assert len({r["donor_hash"] for r in rows})==1
    rows.append(measure(starter,0,800,400,True,True))
    smooth = geometry(starter, "smooth", large=True)
    controls = [measure(smooth, slide, 80, release, on) for slide in (0, 60)
                for release in (40, 400) for on in (False, True)]
    assert len({r["donor_hash"] for r in controls}) == 1
    OUT.mkdir(parents=True,exist_ok=True)
    save(OUT/"normal-pickup.json",dict(kernel=NATIVE_ID, smooth=controls, phase_order=["approach","hold or slide","release"],rows=rows))


if __name__=="__main__":
    main()
