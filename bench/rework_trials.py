"""Rework the same blue base beneath two red passes, then print on two clean coupons."""
import argparse
import copy
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
DIP=ROOT/"outputs/flat-oil-dip"
OUT=ROOT/"outputs/paint-physics/evidence/wet-rework"
sys.path.insert(0,str(ROOT/"engine"))
from engine import Engine, NATIVE_ID

REWORK={"full_contact_depth":.75}


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")


def study(scale,case,rework):
    original=json.loads((DIP/f"evidence/joined/{scale}x/crossing.json").read_text())
    doc=copy.deepcopy(original)
    # Isolate pickup and depth of contact. Resting corrugations and the A–F
    # controls exercise the leveling solver separately.
    doc.pop("leveling")
    if rework:
        doc["wet_rework"]=REWORK
    blue,vertical,wipe,red,cross,first,second,_=original["actions"]
    actions=[]
    labels=[]
    def add(label,action):
        labels.append(label)
        actions.append(copy.deepcopy(action))
    add("blue charge",dict(blue,mass_mg=0 if case=="absent" else blue["mass_mg"]))
    add("blue base",vertical)
    add("wipe after base",wipe)
    if case=="set":
        add("set blue for 13 open times",dict(op="wait",seconds=13*doc["open_seconds"]))
    for name,mg in (("first",8.),("second",3.)):
        add(name+" red charge",dict(red,mass_mg=mg))
        add(name+" red cover",vertical)
        add("wipe "+name+" cover",wipe)
    # Reworking happens with a wiped flat. Any blue on its next two prints
    # must have come from the surface during this reworking pass.
    working=copy.deepcopy(cross)
    for pt in working["points"]:
        pt[3]=.20 if case=="shallow" else .70
    add("rework underpaint",working)
    if case=="wiped":
        add("wipe before printing",wipe)
    add("first print",first)
    add("second print",second)
    add("final wipe",wipe)
    doc["actions"]=actions
    return doc,labels


def run_layers(scale):
    rows=[]
    for case in ("shallow","deep","wiped","absent","set"):
        modes={}
        for mode in ("prior","wet"):
            doc,labels=study(scale,case,mode=="wet")
            history=[]
            with Engine(doc) as b:
                for label,action in zip(labels,doc["actions"]):
                    b.apply(action)
                    mass=b.weigh()
                    assert max(map(abs,mass["balance_error"].values())) < .0003
                    row=dict(stage=label,supplied=mass["supplied"],wiped=mass["wiped"],brush=mass["brushes"]["flat"],
                             canvas=mass["on_canvas"],balance_mg=mass["balance_error"])
                    if mode=="wet":
                        factor=b.volume_unit_mm3*b.charge["donor_density_mg_per_mm3"]/scale**2
                        for field in ("mobile_tracer","buried_tracer"):
                            row[field+"_mg"]=math.fsum(b.surface(field))*factor
                    history.append(row)
                factor=b.volume_unit_mm3*b.charge["donor_density_mg_per_mm3"]/scale**2
                deposits=[math.fsum(b.surface("tracer",[k*75*scale,0,75*scale,75*scale]))*factor for k in (1,2)]
                if case in ("absent","wiped","set"):
                    assert max(deposits)<1e-7
                else:
                    assert min(deposits)>0
                modes[mode]=dict(landings_mg=deposits,history=history)
            if scale==2 and mode=="wet" and case in ("deep","shallow","set"):
                save(OUT/(case+".json"),doc)
        rows.append(dict(case=case,modes=modes))
    save(OUT/f"reworking-{scale}x.json",dict(kernel=NATIVE_ID,scale=scale,rework=REWORK,rows=rows))
    print(scale,[(r["case"],r["modes"]["wet"]["landings_mg"]) for r in rows],flush=True)


def delays(scale):
    base=json.loads((DIP/f"evidence/joined/{scale}x/straight.json").read_text())
    charge,pull=base["actions"]
    rows=[]
    for mode in ("tip inside","exterior","wet contact","wet rework"):
        doc=copy.deepcopy(base)
        doc["wet_exchange"]="film_split" if mode in ("tip inside","exterior") else "coated_contact"
        if mode=="wet rework":
            doc["wet_rework"]=REWORK
        dose=dict(charge,coat_fraction=0 if mode=="tip inside" else .15)
        for pause in (0.,.16,.64):
            with Engine(doc) as b:
                b.apply(dose)
                if pause:
                    b.apply(dict(op="wait",seconds=pause))
                inventory=b.brush_inventory("flat")["stores"]
                assert abs(sum(s["total_mg"] for s in inventory.values())-13.5)<.00002
                b.apply(pull)
                receipt=b.weigh()
                assert max(map(abs,receipt["balance_error"].values()))<.00008
                rows.append(dict(mode=mode,pause_seconds=pause,starting_stores_mg={k:s["total_mg"] for k,s in inventory.items()},
                                 deposit_mg=receipt["on_canvas"]["total_mg"],balance_mg=receipt["balance_error"]))
    save(OUT/f"delays-{scale}x.json",dict(scale=scale,kernel=NATIVE_ID,rows=rows))
    print(scale,[(r["pause_seconds"],r["deposit_mg"]) for r in rows if r["mode"]=="wet rework"],flush=True)


def gestures(scale,group,*,destination=OUT,rework=REWORK,prepare_landings=None):
    import engine
    sys.path.insert(1,str(ROOT/"outputs/flat-oil-feed/bench"))
    from gestures import run
    feed=json.loads((ROOT/"outputs/flat-oil-feed/evidence/development.json").read_text())["selected"]
    run(scale,group,implementation=engine,destination=destination,brush_feed=feed,tip_fraction=1,coat_fraction=.15,
        wet_exchange="coated_contact",wet_rework=rework,prepare_landings=prepare_landings)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    p.add_argument("group",choices=("layers","delays","strokes","controls","rest"))
    a=p.parse_args()
    if a.group=="layers": run_layers(a.scale)
    elif a.group=="delays": delays(a.scale)
    else: gestures(a.scale,a.group)
