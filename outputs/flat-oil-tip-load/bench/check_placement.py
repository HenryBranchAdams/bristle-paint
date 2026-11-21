"""Measure the actual initial paint distribution and its effect in the public stroke tool."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
PREVIOUS=ROOT.parent/"flat-oil-feed"
COLOR=ROOT.parent/"flat-oil-color-texture"
OUT=ROOT/"evidence"
sys.path.insert(0,str(ROOT/"agent"))
import engine


def read(path):
    return json.loads(path.read_text())


def store(brush):
    h=np.asarray(brush.hair_states("flat")).reshape(-1,len(engine.HAIR_FIELDS))
    return h[:,6:].astype(float)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cli(release,*args,requests=()):
    return [json.loads(line) for line in subprocess.run(
        [sys.executable,str(release/"agent/paint.py"),*map(str,args)],check=True,capture_output=True,text=True,
        input="".join(json.dumps(msg)+"\n" for msg in requests)).stdout.splitlines()]


def capacity_checks(doc):
    dose=doc["actions"][0]
    with engine.Engine(doc) as brush:
        brush.apply(dict(op="load",color=dose["color"],amount=1.))
        cap=store(brush)
    with engine.Engine(doc) as brush:
        brush.apply(dict(dose,tip_fraction=0))
        first=store(brush)
        # The initial dose fits in the belly alone.
        assert not np.any(first[:,0])
        for fraction in (1.,0.,.4):
            old=store(brush)
            start=brush.weigh()
            addition=dict(dose,tip_fraction=fraction,mass_mg=2.1,tracer=1.,color="#843736",mode="topup")
            brush.apply(addition)
            fresh=store(brush)-old
            end=brush.weigh()
            assert abs((end["supplied"]["total_mg"]-start["supplied"]["total_mg"])-2.1)<.00002
            np.testing.assert_allclose(fresh[:,::2],fresh[:,1::2],rtol=3e-5,atol=4e-6)
            available=np.maximum(0,cap[:,[0,2]]-old[:,[0,2]])
            offered=fresh[:,[0,2]].sum(axis=1)
            expected=np.clip(offered*fraction,np.maximum(0,offered-available[:,1]),available[:,0])
            np.testing.assert_allclose(fresh[:,0],expected,rtol=3e-5,atol=3e-6)
        saved=store(brush)
        for invalid in (dict(dose,tip_fraction=1.01),dict(dose,tip_fraction=-.1),dict(dose,tip_fraction=None),
                        dict(dose,tip_fraction=True),dict(dose,tip_fraction=1,mass_mg=100000,mode="topup")):
            try:
                brush.apply(invalid)
            except ValueError:
                pass
            else:
                raise AssertionError(invalid)
            np.testing.assert_array_equal(store(brush),saved)
        # Replace a feathered band on a wet brush. Accounting includes all discarded pigment.
        brush.apply(dict(op="load",color="#ab431c",amount=.14,tracer=.7,range=[.3,.65],feather=.08,tip_fraction=1))
        balance=brush.weigh()["balance_error"]
        assert max(map(abs,balance.values()))<.00003
    return dict(full_capacity_native=[float(cap[:,i].sum()) for i in (0,2)],topup_fractions=[1.,0.,.4],
                rejected_inputs_leave_stores_unchanged=5,feathered_partial_replace_balance_mg=balance)


def compare():
    rows=[]
    probe=read(PREVIOUS/"evidence/partial-interventions.json")
    controls={(r["scale"],r["surface"],r["placement"],r["pause_s"]):r["deposited_mg"]
              for r in probe["rows"] if r["contact"]=="with_tooth"}
    for scale in (1,2,4):
        base=read(PREVIOUS/f"evidence/joined/{scale}x/straight.json")
        for surface in ("analytic","planar"):
            doc=copy.deepcopy(base)
            ground=doc["canvas"]["ground_map"]
            if surface=="planar":
                ground["height_um_f32le"]=base64.b64encode(bytes(4*ground["width"]*ground["height"])).decode()
            for fraction in (None,0,.25,.5,1.):
                for pause in (0.,.16,.64):
                    with engine.Engine(doc) as brush:
                        dose,stroke=doc["actions"]
                        brush.apply(dose if fraction is None else dict(dose,tip_fraction=fraction))
                        weights=brush.weigh()
                        assert abs(weights["brushes"]["flat"]["total_mg"]-13.5)<.00001
                        h=store(brush)
                        share=h[:,0].sum()/h[:,::2].sum()
                        if pause:
                            brush.apply(dict(op="wait",seconds=pause))
                        brush.apply(stroke)
                        bead=brush.weigh()
                        amount=bead["on_canvas"]["total_mg"]
                        if fraction is None or fraction==1:
                            key=(scale,surface,"even" if fraction is None else "tip_first",pause)
                            assert np.isclose(amount,controls[key],rtol=1e-5,atol=3e-9)
                        assert max(map(abs,bead["balance_error"].values()))<.00004
                        rows.append(dict(scale=scale,surface=surface,requested_tip_fraction=fraction,
                                    stored_tip_fraction=share,pause_s=pause,deposited_mg=amount))
    return rows


def journal_checks(tmp):
    study=OUT/"joined/2x/straight.json"
    data=read(study)
    full=tmp/"tip.png"
    out=cli(ROOT,"render",study,full)[0]
    q={"op":"quit"}
    db,forked=tmp/"tip.db",tmp/"forked.db"
    opened=cli(ROOT,"serve",db,"--study",study,requests=[q])[0]
    cli(ROOT,"fork",db,1,forked)
    action=dict(data["actions"][1],id="repeat-pull",if_revision=1)
    _,live,bad,first,repeat,_=cli(ROOT,"serve",forked,requests=[
        {"op":"inventory","brush":"flat"},{"op":"inventory","brush":"missing"},action,action,q])
    at_load=cli(ROOT,"inventory",study,"--brush","flat","--at",1)[0]
    assert live==dict(ok=True,**at_load) and not bad["ok"]
    assert abs(sum(p["total_mg"] for p in live["stores"].values())-13.5) < .00001
    assert cli(ROOT,"inventory",study,"--brush","flat","--at",0)[0]["tip_fraction_of_internal_volume"] is None
    assert first["revision_id"]==repeat["revision_id"]==opened["revision_id"] and repeat["repeated"]
    assert digest(Path(first["image"]))==out["image_sha256"]
    exported=tmp/"output.json"
    cli(ROOT,"export",forked,exported)
    assert read(exported)["actions"][0]["tip_fraction"]==1
    legacy=PREVIOUS/"evidence/discharge-crossing-14.json"
    unweighed=cli(ROOT,"inventory",legacy,"--brush","receiver","--at",4)[0]["stores"]
    assert all("total_mg" not in values for values in unweighed.values()) and unweighed["skin"]["native_donor_volume"]>0
    original_db=tmp/"old.db"
    former=cli(PREVIOUS,"serve",original_db,"--study",legacy,requests=[q])[0]
    newer=cli(ROOT,"serve",original_db,requests=[q])[0]
    assert former["revision_id"]==newer["revision_id"]
    old=read(PREVIOUS/"evidence/controls.json")
    rgb={}
    for name in ("loaded-pull","dry-tail","wet-crossing"):
        rgb[name]=cli(ROOT,"render",COLOR/"studies"/(name+".json"),tmp/(name+".png"))[0]["image_sha256"]
        assert rgb[name]==old["accepted_color_renders"][name]
    original=read(legacy)
    for action in original["actions"]:
        if action["op"]=="load":
            action["tip_fraction"]=1.
    saturated=tmp/"saturated.json"
    saturated.write_text(json.dumps(original))
    assert cli(ROOT,"render",saturated,tmp/"saturated.png")[0]["image_sha256"]==old["full_cli_sha256"]
    return dict(tip_loaded_revision=first["revision_id"],tip_loaded_sha256=out["image_sha256"],initial_inventory=at_load,
                previous_engine_revision=newer["revision_id"],original_colors=rgb,
                full_saturation_previous_oil_crossing_sha256=old["full_cli_sha256"])


if __name__=="__main__":
    doc=read(PREVIOUS/"evidence/joined/2x/straight.json")
    stock=capacity_checks(doc)
    rows=compare()
    with tempfile.TemporaryDirectory() as temp:
        replay=journal_checks(Path(temp))
    (OUT/"placement.json").write_text(json.dumps(dict(kernel=engine.NATIVE_ID,checks=stock,
        public_replay=replay,charges=rows),indent=2,allow_nan=False)+"\n")
    print(f"{len(rows)} partial-load pulls, fresh and wet charges, previous color references and public journals passed.")
