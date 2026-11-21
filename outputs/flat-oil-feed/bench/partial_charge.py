"""Separate solid contact, tip fill and deposition on the 13.5 mg straight-pull fixture."""
import base64
import copy
import json

import numpy as np

from experiment import OUT, engine, save


def stores(brush):
    matrix = np.asarray(brush.hair_states("flat")).reshape(-1, len(engine.HAIR_FIELDS))
    return dict(zip(engine.HAIR_FIELDS, matrix.T))


def run():
    doc = json.loads((OUT / "joined/2x/straight.json").read_text())
    dose, stroke = doc["actions"]
    with engine.Engine(doc) as brush:
        brush.apply(dict(op="load",color=dose["color"],amount=1,brush="flat"))
        capacities = stores(brush)
    rows = []
    for surface in ("analytic", "planar"):
        for pressure in (.12,.21,.35,.55,.8):
            for feed in ("legacy","metered"):
                study = copy.deepcopy(doc)
                if feed == "legacy":
                    study.pop("brush_feed")
                if surface == "planar":
                    ground = study["canvas"]["ground_map"]
                    ground["height_um_f32le"] = base64.b64encode(bytes(4*ground["width"]*ground["height"])).decode()
                action = copy.deepcopy(stroke)
                for point in action["points"]:
                    point[3] = pressure
                with engine.Engine(study) as brush:
                    brush.apply(dose)
                    trace = []
                    def observe(ms):
                        hairs = stores(brush)
                        down = hairs["contact"] > 0
                        trace.append(dict(ms=ms, touching=int(down.sum()),
                            mean_tip_fill=float(np.mean(hairs["tip"]/capacities["tip"])),
                            touching_tip_fill=float(np.mean(hairs["tip"][down]/capacities["tip"][down])) if down.any() else None,
                            touching_belly_fill=float(np.mean(hairs["belly"][down]/capacities["belly"][down])) if down.any() else None))
                    observe(0)
                    brush.apply(action,observer=observe,interval_ms=95)
                    weight = brush.weigh()
                    rows.append(dict(surface=surface,pressure=pressure,feed=feed,
                                     mass_mg=weight["on_canvas"]["total_mg"],trace=trace))
    save(OUT/"partial-charge.json",dict(kernel=engine.NATIVE_ID,mass_input_mg=dose["mass_mg"],rows=rows,
        limits="Synthetic 15 mm brush, 50 mg tare-derived capacity, analyst-defined relief and normal approach. Pressure changes and a planar substrate isolate causes in the native engine."))
    for row in rows:
        if row["surface"] == "analytic" and row["pressure"] == .21:
            print(row["feed"],row["mass_mg"],row["trace"][3])


if __name__ == "__main__":
    run()
