"""Verify exterior placement, bounded top-ups, mixing, rejection and replay through the public API."""
import json
from pathlib import Path
import sys
import tempfile
import numpy as np

from preparation import FEED, OUT, ROOT, TIP, engine, experiment
sys.path.insert(1,str(TIP/"bench"))
from check_placement import cli, digest, store


def run():
    doc = json.loads((TIP/"evidence/joined/2x/straight.json").read_text())
    dose = dict(doc["actions"][0],tip_fraction=.25)
    rows = []
    for scale in (1,2,4):
        source = json.loads((TIP/f"evidence/joined/{scale}x/straight.json").read_text())
        for f in (0,.025,.15,1):
            with engine.Engine(source) as b:
                b.apply(dict(dose,coat_fraction=f))
                inv = b.brush_inventory("flat")["stores"]
                total = sum(s["total_mg"] for s in inv.values())
                np.testing.assert_allclose(total,13.5,atol=.000015)
                share = inv["skin"]["total_mg"]/total
                assert 0 <= share <= f+1e-6
                if f <= .15:
                    np.testing.assert_allclose(share,f,atol=2e-7)
                rows.append(dict(scale=scale,requested=f,actual=share,mass_mg=total))
    with engine.Engine(doc) as b:
        b.apply(dict(dose,coat_fraction=.15))
        for f in (0,.15,1):
            old = store(b)
            b.apply(dict(dose,color="#334ab2",tracer=1,mass_mg=2.1,coat_fraction=f,mode="topup",range=[.1,.9],feather=.06))
            change = store(b)-old
            np.testing.assert_allclose(change[:,::2],change[:,1::2],atol=4e-6,rtol=2e-5)
            np.testing.assert_allclose(change[:,::2].sum()*b.volume_unit_mm3*b.charge["donor_density_mg_per_mm3"],2.1,atol=.00001)
        previous = store(b)
        for bad in (dict(coat_fraction=True),dict(coat_fraction=None),dict(coat_fraction=-.1),dict(coat_fraction=1.1),
                    dict(coat_fraction=.3,mass_mg=1e7)):
            try:
                b.apply(dict(dose,**bad))
            except ValueError:
                pass
            else:
                raise AssertionError(bad)
            np.testing.assert_array_equal(store(b),previous)
        b.apply(dict(op="load",amount=.7,tracer=.37,color="#bc462f",range=[.3,.66],feather=.07,coat_fraction=.4))
        assert max(map(abs,b.weigh()["balance_error"].values()))<.00004
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        study = path/"coated.json"
        doc["wet_exchange"]="coated_contact"
        doc["actions"][0]=dict(dose,coat_fraction=.15)
        study.write_text(json.dumps(doc))
        rgb=cli(ROOT,"render",study,path/"render.png")[0]["image_sha256"]
        state=cli(ROOT,"inventory",study,"--at",1,"--brush","flat")[0]
        quit={"op":"quit"}
        initial=cli(ROOT,"serve",path/"base.db","--study",study,requests=[quit])[0]
        cli(ROOT,"fork",path/"base.db",1,path/"fork.db")
        stroke=dict(doc["actions"][1],id="same-pull",if_revision=1)
        _,load,new,again,_=cli(ROOT,"serve",path/"fork.db",requests=[{"op":"inventory","brush":"flat"},stroke,stroke,quit])
        assert load==dict(ok=True,**state) and new["revision_id"]==again["revision_id"]==initial["revision_id"]
        assert again["repeated"] and digest(Path(new["image"]))==rgb
        cli(ROOT,"export",path/"fork.db",path/"fork.json")
        assert json.loads((path/"fork.json").read_text())["actions"][0]==doc["actions"][0]
        legacy=TIP/"evidence/joined/2x/straight.json"
        original=cli(TIP,"serve",path/"legacy.db","--study",legacy,requests=[quit])[0]
        assert cli(ROOT,"serve",path/"legacy.db",requests=[quit])[0]["revision_id"]==original["revision_id"]
        refs=json.loads((FEED/"evidence/controls.json").read_text())["accepted_color_renders"]
        for name,code in refs.items():
            assert cli(ROOT,"render",experiment.COLOR/"studies"/(name+".json"),path/(name+".png"))[0]["image_sha256"]==code
    experiment.save(OUT/"loading-controls.json",dict(kernel=engine.NATIVE_ID,rows=rows,legacy_journal=original["revision_id"],
        accepted_swatches=refs,coated_replay=rgb,coated_revision=new["revision_id"],initial_inventory=state,
        checks="Three tracer top-ups, feathered replacement, five rejected edits, fork/export, duplicate request and replay."))


if __name__=="__main__":
    run()
