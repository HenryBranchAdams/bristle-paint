"""Check timing errors, gesture boundaries, supported pose limits and the public replay."""
import argparse
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile

import numpy as np

from gesture_sampling import ROOT,curve,make_study
from engine import Engine,png
from pose_clock import prepare_points,prepare_study
sys.path.insert(0,str(ROOT.parent/"paint-physics/bench"))
import verify


def unwrapped(points,times):
    rows=np.asarray(points,dtype=float)
    if rows.shape[1]==5:
        rows=np.column_stack((rows,np.zeros(len(rows))))
    theta=np.array([rows[0,4],*([0.]*(len(rows)-1))])
    for i in range(1,len(rows)):
        theta[i]=theta[i-1]+math.remainder(rows[i,4]-rows[i-1,4],360.)
    values=[rows[:,1],rows[:,2],rows[:,3],theta,rows[:,5]]
    return np.column_stack([np.interp(times,rows[:,0],v) for v in values])


def geometry():
    canvas=dict(width=275,height=165)
    a=np.array([[0.,20,10,0,177,0],[31.7,45,10,.64,-178,.2],
                [32.,45,10,.64,-178,.2],[133.3,45,10,.64,-178,.2],
                [171.4,45,34,.27,-160,-.14],[179.1,43,30,0,-158,-.1],
                [179.4,43,30,.0001,-158,-.1],[179.7,43,30,0,-158,-.1],
                [321.9,60,38,0,-152,-.1],[800.,20,10,0,-135,0]])
    path=a.tolist()
    turns=[[i*13.37,30+i*.2,40,.5,v] for i,v in enumerate((35990,80,170,-100,-10,80,170,-100))]
    arc=curve(np.linspace(0,1,1009)).tolist()
    worst={}
    for name,original in (("corner_pulse_hold_wrap",path),("multiple_turns",turns),("smooth_curve",arc)):
        out,receipt=prepare_points(original,canvas,120)
        times=sorted({p[0] for p in original+out}|set(np.linspace(0,original[-1][0],701)))
        left=unwrapped(original,times)
        right=unwrapped(out,times)
        delta=np.abs(right-left)
        err=[float(np.hypot(delta[:,0],delta[:,1]).max()),*map(float,delta[:,2:].max(axis=0))]
        assert np.all(np.asarray(err)<np.array([.02,.001,.1,.002])+1e-7),(name,err)
        assert out[0][0]==0 and out[-1][0]==original[-1][0] and all(v[0]<w[0] for v,w in zip(out,out[1:]))
        if name=="corner_pulse_hold_wrap":
            assert {31.7,133.3,171.4,179.1,179.4,179.7}.issubset({q[0] for q in out})
        worst[name]=dict(independent_errors=err,**receipt)
    for original in ([[0,10,20,0,35]], [[0,10,20,.6,35],[3600000,10,20,.6,35]]):
        out,_=prepare_points(original,canvas,120)
        assert out==original
    limit=[[0.,10,10,.5,90]]+[[61.323*i,20 if i%2 else 10,10,.5,90] for i in range(1,8192)]
    preserved,receipt=prepare_points(limit,canvas,120)
    assert receipt["used_original_at_pose_limit"] and preserved==limit
    return dict(trajectories=worst,pulse_hold_turn_times_preserved=True,long_hold_and_single_pose_exact=True,
                supported_limit_fallback=receipt)


def actions_and_replay(tmp):
    poses=curve(np.linspace(0,1,1153))
    doc=make_study(poses,1)
    before=tmp/"input.json"; before.write_text(json.dumps(doc))
    target=tmp/"prepared.json"
    call=lambda *a,**kwargs:verify.cli(ROOT/"agent",*a,**kwargs)
    call("resample",before,target,"--hz",120)
    prepared=json.loads(target.read_text())
    expected,report=prepare_study(doc,120)
    assert prepared==expected and prepared["actions"][:-1]==doc["actions"][:-1]
    direct=tmp/"direct.png"; call("render",target,direct)
    plain=tmp/"blank.json"; plain.write_text(json.dumps(dict(doc,actions=[])))
    parent=tmp/"initial.sqlite"
    events=call("serve",parent,"--study",plain,messages=[dict(a,id=f"prefix-{i}") for i,a in enumerate(prepared["actions"][:-1])])
    proposal=call("serve",parent,messages=[dict(op="resample",stroke=doc["actions"][-1],hz=120)])[-1]
    assert proposal["ok"] and proposal["stroke"]==prepared["actions"][-1]
    fork=tmp/"fork.sqlite"; call("fork",parent,3,fork)
    response=call("serve",fork,messages=[dict(proposal["stroke"],id="cross",if_revision_id=events[-1]["revision_id"]),
                                         dict(op="measure")])
    snap=Path(response[-1]["measurement"]).read_bytes()
    preview=call("serve",fork,messages=[dict(op="observe")])[-1]
    assert Path(preview["image"]).read_bytes()==direct.read_bytes()
    exported=tmp/"export.json"; call("export",fork,exported)
    material=tmp/"export.zip"; call("measure",exported,material)
    assert material.read_bytes()==snap
    assert call("serve",parent,messages=[dict(op="observe")])[-1]["revision"]==3
    prior=target.read_bytes()
    invalid=deepcopy(doc); invalid["actions"][-1]["points"][2][0]=-1
    bad=tmp/"invalid.json"; bad.write_text(json.dumps(invalid))
    call("resample",bad,target,success=False)
    assert target.read_bytes()==prior
    return dict(preparation=report,reopened_journal_and_direct_render_exact=True,
                journal_proposal_equals_cli=True,parent_at_original_revision=True,exported_measurement_exact=True,invalid_input_preserved_destination=True,
                prepared_render_sha256=hashlib.sha256(direct.read_bytes()).hexdigest())


def canonical():
    base=ROOT/"agent/studies"
    files=[base/(name+".json") for name in ("ridge-crossing","pressure-ramp","turn-and-reversal")]
    files.extend([ROOT/"evidence/current/rolling-lift-study.json",ROOT.parent/"pickup-film/studies/two-clean-landings.json"])
    checks={}
    for path in files:
        source=json.loads(path.read_text())
        chosen,receipt=prepare_study(source,120)
        same_points=all(a.get("points")==b.get("points") for a,b in zip(source["actions"],chosen["actions"]))
        def evaluate(doc):
            with Engine(doc) as e:
                for action in doc["actions"]:
                    e.apply(action)
                return (hashlib.sha256(png(e.pixels())).hexdigest(),np.asarray(e.surface("amount"),dtype=float),e.stats())
        ref,old,so=evaluate(source)
        final,new,sn=evaluate(chosen)
        checks[path.stem]=dict(geometry_identical=same_points,final_image_exact=ref==final,final_stats_exact=so==sn,
                amount_l1_fraction=float(abs(old-new).sum()/max(old.sum(),1e-30)),
                maximum_position_error_material_units=max(r["maximum_position_error_material_units"] for r in receipt["strokes"]))
    return checks


def filmed_lifts(output):
    fixtures = ROOT.parent / "bristle-paint-v4"
    sys.path.insert(0, str(fixtures / "analysis"))
    from measure_edge import edge_reading
    from measure_lift import checked_sources

    evidence = fixtures / "evidence"
    checked_sources(evidence)
    settings = json.loads((ROOT / "agent/studies/ridge-crossing.json").read_text())["leveling"]
    results = {}
    for speed, name in (("slow", "wet-crossing-canvas"), ("quick", "quick-crossing-canvas")):
        source = json.loads((fixtures / "studies" / (name + ".json")).read_text())
        source["leveling"] = settings
        prepared, _ = prepare_study(source, 120)
        comparisons = [("physical", "filmed_oil", None), ("Bizarro", "bizarro", None)]
        for mode, doc in (("ordinary", source), ("prepared_120hz", prepared)):
            target = output / f"{speed}-{mode}.png"
            with Engine(doc) as engine:
                for action in doc["actions"]:
                    engine.apply(action)
                target.write_bytes(png(engine.pixels()))
            comparisons.append((mode, "after", target))
        results[speed] = {}
        for label, case, target in comparisons:
            reading = edge_reading(evidence, case, target, quick=speed == "quick", cutoff=.15)
            results[speed][label] = dict(
                sampled=len(reading["profiles"]),
                dark_rim_rows=sum(profile["difference_pp"] >= 10 for profile in reading["profiles"]),
                median_rim_contrast_pp=reading["median_difference_pp"])
    return results


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    out=parser.parse_args().output
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        results=dict(geometry=geometry(),public=actions_and_replay(Path(directory)),
                     standard_gestures=canonical(),filmed_lifts=filmed_lifts(out.parent))
    out.write_text(json.dumps(results,indent=2,allow_nan=False)+"\n")
