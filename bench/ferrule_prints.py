"""Follow tagged wet underpaint across the ferrule and onto two clean coupons after a turn."""
import hashlib
import json
import tempfile
import struct
from pathlib import Path

from rework_trials import ROOT, Engine, save
from measurement import brush_inventory, region_mass
from orientation import orient_stroke
from engine import png, TRANSFER_KINDS, TRANSFER_BYTES
from regression import cli

OUT = ROOT/"outputs/paint-physics/evidence/ferrule-turn"
SOURCE = ROOT/"outputs/paint-physics/evidence/pressure-rim/pressure/enabled.json"


def document(scale,case):
    doc = json.loads(SOURCE.read_text())
    for name in ("width","height"):
        doc["canvas"][name] = doc["canvas"][name]*scale//2
    doc["canvas"]["pixels_per_unit"] = scale
    for name in doc["brushes"]:
        doc["brushes"][name] *= scale/2
    for action in doc["actions"]:
        for pose in action.get("points",[]):
            pose[1] *= scale/2
            pose[2] *= scale/2
    revision = 10
    if case=="set":
        doc["actions"].insert(3,dict(op="wait",seconds=13*doc["open_seconds"]))
        revision += 1
    if case=="absent":
        doc["actions"][0]["mass_mg"] = 0
    if case=="wiped":
        doc["actions"].insert(revision,dict(op="wipe",brush="receiver"))
    # Curve the clean receiver as it leaves the wet stripe. The remote
    # printing gestures, blue base and both fresh red covers are unaltered.
    poses = [[0,6,37.5,.7,90],[240,30,37.5,.7,90],[370,42,34,.7,65],
             [500,52,25,.7,40],[610,56,15,.7,12]]
    for pt in poses:
        pt[1] *= scale
        pt[2] *= scale
    doc["actions"][revision-1]["points"] = poses
    return doc,revision


def run(scale,case,fraction):
    doc,rev = document(scale,case)
    doc["actions"][rev-1],_ = orient_stroke(doc["actions"][rev-1],doc,fraction)
    with Engine(doc) as brush:
        bands = []
        initial = []
        transfer = []
        event = struct.Struct("=3d6i")
        assert event.size==TRANSFER_BYTES
        for i,a in enumerate(doc["actions"],1):
            if i>rev and a["op"]=="stroke":
                # Accumulate native gross exchange on the remote clean coupon.
                # Each event already carries volume, with cell area integrated.
                accum = dict.fromkeys(TRANSFER_KINDS,0.)
                def collect(data):
                    for _,_,donor,_,_,_,_,kind,_ in event.iter_unpack(data):
                        accum[TRANSFER_KINDS[kind]] += donor
                brush.apply(a,transfer_sink=collect)
                to_mg = brush.volume_unit_mm3*brush.charge["donor_density_mg_per_mm3"]
                transfer.append({name:v*to_mg for name,v in accum.items()})
            else:
                brush.apply(a)
            if i>=rev:
                reading = brush_inventory(brush,"receiver",4)
                bands.append([v["total"]["donor_mg"] for v in reading["across"]])
            if i==rev or i==len(doc["actions"])-1:
                masses = [region_mass(brush,[x*scale,0,75*scale,75*scale])["donor_mg"] for x in (100,200)]
                whole = region_mass(brush,None)
                assert abs(whole["donor_mg"]-brush.weigh()["on_canvas"]["donor_mg"])<1e-5
                if i==rev:
                    initial=masses
                else:
                    prints=masses
        ledger = brush.weigh()
        assert max(map(abs,ledger["balance_error"].values()))<.0003
        assert initial == [0,0] and bands[-1]==[0,0,0,0]
        for mass,events in zip(prints,transfer):
            net = sum(events.values())-2*events["pickup"]
            # A few fringe cells can print in the bare guard beside the coupon.
            assert net+1e-7>=mass
        if case=="wet":
            assert min(prints)>0
        else:
            assert prints==[0,0]
        return dict(scale=scale,case=case,rotation_fraction=fraction,cross_revision=rev,
                    brush_donor_mg_after_actions=bands,prints_donor_mg=prints,
                    print_donor_events_mg=transfer,ledger=ledger,pixel_sha256=hashlib.sha256(png(brush.pixels())).hexdigest())


def journal():
    doc,rev = document(2,"wet")
    src = OUT/"turned-crossing.json"
    save(src,doc)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        parent,branch = tmp/"source.sqlite",tmp/"fixed.sqlite"
        edited = tmp/"fixed.json"
        quit_req = dict(op="quit")
        expected = cli("orient",src,edited,"--at",rev,"--rotation-fraction",0)[0]
        study = json.loads(edited.read_text())
        assert study["actions"][:rev-1]==doc["actions"][:rev-1] and study["actions"][rev:]==doc["actions"][rev:]
        cli("serve",parent,"--study",src,requests=[quit_req])
        cli("fork",parent,rev-1,branch)
        requested = dict(op="orient",stroke=doc["actions"][rev-1],rotation_fraction=0)
        before,prepared,still,_ = cli("serve",branch,requests=[requested,dict(op="observe"),quit_req])
        assert before["revision_id"]==still["revision_id"] and prepared["stroke"]==study["actions"][rev-1]
        actions = [dict(a,id=f"turn-{i}",if_revision=i) for i,a in enumerate(study["actions"][rev-1:],rev-1)]
        read = dict(op="inventory",brush="receiver",bins=4)
        responses = cli("serve",branch,requests=[actions[0],read,*actions[1:],actions[-1],dict(op="observe"),quit_req])
        assert responses[-3]["repeated"]
        crop = [200,0,150,150]
        area = cli("weigh",edited,"--crop",*crop)[0]["region"]
        live = cli("serve",branch,requests=[dict(op="weigh",crop=crop),quit_req])[1]
        assert live["region"]==area
        direct = cli("render",edited,tmp/"fixed.png")[0]
        assert direct["image_sha256"]==hashlib.sha256(Path(responses[-2]["image"]).read_bytes()).hexdigest()
        return dict(first_print_mg=area,fork_at_revision=rev-1,edited_revision=rev,edited_net_degrees=expected["revised_net_degrees"],
                    pickup_donor_mg_by_quarter=[v["total"]["donor_mg"] for v in responses[2]["across"]],
                    image_sha256=direct["image_sha256"])


if __name__=="__main__":
    rows = [run(scale,"wet",f) for scale in (1,2,4) for f in (1,0)]
    rows += [run(2,case,f) for case in ("set","wiped","absent") for f in (1,0)]
    check = journal()
    fixed = next(r for r in rows if r["scale"]==2 and r["case"]=="wet" and r["rotation_fraction"]==0)
    assert check["pickup_donor_mg_by_quarter"]==fixed["brush_donor_mg_after_actions"][0]
    assert check["first_print_mg"]["donor_mg"]==fixed["prints_donor_mg"][0]
    assert check["image_sha256"]==fixed["pixel_sha256"]
    save(OUT/"prints.json",dict(journal=check,rows=rows))
