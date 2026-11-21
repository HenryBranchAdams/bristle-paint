"""Verify physical dosing, wet carry, transactional replay and the artist's three preferred PNGs."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"agent"))
from engine import Engine, ENGINE_ID, NATIVE_ID, config_of


def close(a,b,tol=4e-6):
    assert abs(a-b)<=tol, (a,b)


def rejected(fn):
    try:
        fn()
    except (ValueError,KeyError):
        return
    raise AssertionError("invalid operation succeeded")


def study(scale):
    poses=[[0,15,40,.5,90],[620,80,40,.38,90],[750,87,40,0,90]]
    def move(points):
        return dict(op="stroke",brush="flat",points=[[t,x*scale,y*scale,p,r] for t,x,y,p,r in points])
    return dict(format="bristle-paint/1",canvas=dict(width=100*scale,height=80*scale,pixels_per_unit=scale),
        brushes=dict(flat=20*scale,small=7*scale),seed=791,open_seconds=60,footprint="cell_integral",
        charge_calibration=dict(mm_per_unit=.2,paint_unit_um=40,base_density_mg_per_mm3=1.25,
            donor_density_mg_per_mm3=1.75,capacity_mm3=dict(flat=4.,small=.75)),
        actions=[dict(op="load",brush="flat",color="#b82c20",mass_mg=2.5),
            dict(op="load",brush="flat",color="#244cbb",mass_mg=.65,tracer=1,mode="topup",range=[.35,.85],feather=.06),
            move(poses),dict(op="wipe",brush="flat",fraction=.3),
            dict(op="load",brush="flat",color="#73417e",mass_mg=.40,tracer=.25,mode="replace",range=[0,.55],feather=.06),
            move([[0,85,50,.35,90],[600,23,33,.35,90]]),dict(op="wait",seconds=.2)])


def balances(scale):
    doc=study(scale)
    with Engine(doc) as e:
        start=e.weigh()
        close(start["brushes"]["flat"]["internal_capacity_mm3"],4)
        close(start["brushes"]["small"]["internal_capacity_mm3"],.75)
        worst=0
        last=start
        for action in doc["actions"]:
            e.apply(action)
            mass=e.weigh()
            if action["op"]=="load":
                supplied={k:mass["supplied"][k]-last["supplied"][k] for k in ("total_mg","donor_mg","volume_mm3")}
                q=action["mass_mg"]
                frac=action.get("tracer",0)
                rho=1.25*(1-frac)+1.75*frac
                close(supplied["total_mg"],q)
                close(supplied["volume_mm3"],q/rho)
                close(supplied["donor_mg"],q/rho*1.75*frac)
            if action["op"]=="stroke":
                assert mass["on_canvas"]["donor_mg"]>0 and mass["on_canvas"]["base_mg"]>0
            worst=max(worst,*map(abs,mass["balance_error"].values()))
            assert worst<5e-6
            last=mass
        fail=dict(op="load",brush="flat",color="#101010",mass_mg=30,range=[.10,.13],feather=.02)
        original=(e.weigh(),e.stats(),e.pixels())
        rejected(lambda:e.apply(fail))
        rejected(lambda:e.apply(dict(fail,amount=.25)))
        rejected(lambda:e.apply(dict(fail,mass_mg=-1)))
        assert original==(e.weigh(),e.stats(),e.pixels())
        e.apply(dict(op="load",brush="flat",color="#102040",mass_mg=0,mode="replace"))
        close(e.weigh()["brushes"]["flat"]["total_mg"],0)
        full=dict(op="load",brush="flat",color="#104030",mass_mg=5)
        e.apply(full)
        filled=e.weigh()
        close(filled["brushes"]["flat"]["total_mg"],5)
        e.apply(dict(full,mode="topup",mass_mg=0))
        assert filled==e.weigh()
        rejected(lambda:e.apply(dict(full,mode="topup",mass_mg=.0001)))
        rejected(lambda:e.apply(dict(full,mode="topup",mass_mg=1e-18)))
        assert filled==e.weigh()
        # A representable tiny dose on an empty brush is admissible.
        e.apply(dict(full,brush="small",mass_mg=1e-9))
        close(e.weigh()["brushes"]["small"]["total_mg"],1e-9,3e-15)
    return dict(grid=scale,peak_abs_balance_error_mg=worst,total_supplied_mg=last["supplied"]["total_mg"],
                net_on_canvas_mg=last["on_canvas"]["total_mg"],donor_on_canvas_mg=last["on_canvas"]["donor_mg"])


def run(agent,args,messages=None):
    lines=None if messages is None else "".join(json.dumps(m)+"\n" for m in [*messages,dict(op="quit")])
    r=subprocess.run([sys.executable,str(agent/"paint.py"),*map(str,args)],input=lines,text=True,capture_output=True,check=True)
    if messages is None:
        return json.loads(r.stdout)
    return [json.loads(s) for s in r.stdout.splitlines()]


def persisted(folder):
    agent=ROOT/"agent"
    doc=study(1)
    blank=folder/"blank.json"
    blank.write_text(json.dumps(dict(doc,actions=[])))
    journal=folder/"artist.sqlite"
    actions=doc["actions"]
    init=dict(actions[0],id="weighed-red",if_revision=0)
    bad=dict(init,id="oversize",if_revision=1,mass_mg=300)
    rest=[dict(a,id=str(j),if_revision=j) for j,a in enumerate(actions[1:],1)]
    msgs=[init,dict(op="weigh"),init,bad,dict(op="weigh"),*rest,dict(op="weigh")]
    ans=run(agent,["serve",journal,"--study",blank],msgs)
    assert ans[3]["repeated"] and not ans[4]["ok"] and ans[2]==ans[5]
    assert all(a["ok"] for i,a in enumerate(ans) if i!=4)
    final=ans[-2]
    assert final["revision"]==len(actions)
    reopened=run(agent,["serve",journal],[dict(op="weigh")])
    assert reopened[1]==final
    exported=folder/"export.json"
    run(agent,["export",journal,exported])
    from_disk=run(agent,["weigh",exported])
    assert from_disk=={k:v for k,v in final.items() if k!="ok"}
    assert json.loads(exported.read_text())["actions"]==actions
    child=folder/"fork.sqlite"
    run(agent,["fork",journal,3,child])
    forked=run(agent,["serve",child],[dict(op="weigh"),dict(op="wipe",id="feedback",fraction=.6),dict(op="weigh")])
    at3=run(agent,["weigh",exported,"--at",3])
    assert {k:v for k,v in forked[1].items() if k!="ok"}==at3
    assert forked[-2]["brushes"]["flat"]["total_mg"]<at3["brushes"]["flat"]["total_mg"]
    assert run(agent,["serve",journal],[dict(op="weigh")])[1]==final
    measured=folder/"fields.zip"
    run(agent,["measure",exported,measured,"--layers"])
    with zipfile.ZipFile(measured) as z:
        meta=json.loads(z.read("metadata.json"))
        assert meta["charge_calibration"]["capacity_mm3"]["flat"]==4
        assert meta["revision_id"]==final["revision_id"]
    traced=folder/"transfer.zip"
    run(agent,["trace",exported,traced,"--at",3])
    with zipfile.ZipFile(traced) as z:
        trace=json.loads(z.read("metadata.json"))
        assert trace["revision_id"]==at3["revision_id"]
    ordinary=dict(doc,actions=[dict(op="load",brush="flat",color="#244cbb",amount=.3),actions[2]])
    del ordinary["charge_calibration"]
    legacy=folder/"ordinary.json"
    legacy.write_text(json.dumps(ordinary))
    for release in ("flat-oil-layers","flat-oil-color-texture"):
        old_journal=folder/(release+".sqlite")
        old=run(ROOT.parent/release/"agent",["serve",old_journal,"--study",legacy],[])[0]
        new=run(agent,["serve",old_journal],[dict(op="observe")])[1]
        assert old["revision_id"]==new["revision_id"]
    return dict(revision=final["revision_id"],third_revision=at3["revision_id"],
                rejected_overcapacity_without_journal_or_mass_change=True,retry_exactly_once=True,
                fork_and_restart_exact=True,bulk_and_live_exact=True,layer_and_color_journals_read=True)


def preferred_colors(folder):
    release=ROOT.parent/"flat-oil-color-texture"
    feedback=json.loads((release/"evidence/artist-feedback.json").read_bytes())["feedback"][-1]
    assert feedback["aspect"]=="color" and feedback["preferred"]=="revised"
    hashes={}
    for mark in ("loaded-pull","dry-tail","wet-crossing"):
        out=folder/(mark+".png")
        run(ROOT/"agent",["render",release/"studies"/(mark+".json"),out])
        data=out.read_bytes()
        assert data==(release/"evidence/revised"/out.name).read_bytes()
        hashes[mark]=hashlib.sha256(data).hexdigest()
    return hashes


def main():
    doc=study(1)
    spec=doc["charge_calibration"]
    no_profile=copy.deepcopy(doc)
    del no_profile["charge_calibration"]
    with Engine(no_profile) as e:
        rejected(lambda:e.apply(doc["actions"][0]))
        rejected(e.weigh)
    rejected(lambda:config_of(dict(doc,charge_calibration=dict(spec,base_density_mg_per_mm3=0))))
    rejected(lambda:config_of(dict(doc,charge_calibration=dict(spec,capacity_mm3=dict(unknown=1)))))
    graph=dict(capillary_rate=.003,yield_threshold=.025,curvature="graph",depth_to_length=.4)
    rejected(lambda:config_of(dict(doc,leveling=graph)))
    source=json.loads((ROOT.parent/"paint-physics/evidence/flat-brush-trials/manufactured/straight.json").read_text())
    rejected(lambda:config_of(dict(source,charge_calibration=dict(spec,mm_per_unit=.3))))
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        report=dict(engine=ENGINE_ID,kernel=NATIVE_ID,grids=[balances(s) for s in (1,2,4)],
                    journal=persisted(folder),identical_to_preferred_color_pngs=preferred_colors(folder))
    (ROOT/"evidence/weighed-replay-checks.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    main()
