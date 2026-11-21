"""Localize loss of donor on a clean print by switching squeeze at brush lift."""
import json

from live_squeeze import OUT
from rework_trials import Engine, NATIVE_ID, save


def run():
    doc=json.loads((OUT/"enabled.json").read_text())
    first=next(i for i,a in enumerate(doc["actions"]) if a.get("brush")=="receiver")
    rows=[]
    for cross in (0,.25):
        for printing in (0,.25):
            with Engine(doc) as brush:
                history=[]
                for i,action in enumerate(doc["actions"]):
                    # A bench-only intervention on the same loaded native tuft.
                    # The engine reads this validated setting at stroke start.
                    if action["op"]=="stroke" and i>=first:
                        brush.config["wet_rework"]["squeeze_depth"]["by_brush"]["receiver"]=cross if i==first else printing
                    brush.apply(action)
                    if action["op"]=="stroke" and i>=first:
                        stats=brush.stats()["tracer"]
                        ug=brush.volume_unit_mm3*brush.charge["donor_density_mg_per_mm3"]*1000
                        history.append(dict(brush_donor_ug=brush.weigh()["brushes"]["receiver"]["donor_mg"]*1000,
                            deposited_ug=stats["last_deposited"]*ug,picked_up_ug=stats["last_picked_up"]*ug,
                            stores_ug={k:v["donor_mg"]*1000 for k,v in brush.brush_inventory("receiver")["stores"].items()}))
                prints=[sum(brush.surface("tracer",[i*150,0,150,150]))*ug/4 for i in (1,2)]
                assert max(map(abs,brush.weigh()["balance_error"].values()))<3e-5
                rows.append(dict(crossing=cross,printing=printing,history=history,prints_blue_ug=prints))
    by_depth={r["depth"]:r for r in json.loads((OUT/"crossing-2x.json").read_text())["rows"]
              if r["case"]=="deep" and not r["leveling"]}
    for r in rows:
        if r["crossing"]==r["printing"]:
            assert max(abs(x-y) for x,y in zip(r["prints_blue_ug"],by_depth[r["printing"]]["prints_blue_ug"]))<1e-6
    save(OUT/"print-stages.json",dict(kernel=NATIVE_ID,rows=rows))


if __name__=="__main__":
    run()
