"""Run both ground-contact laws at identical dip, color, dose and pose on the three saved swatches."""
import json
import sys
import numpy as np
from preparation import OUT, ROOT, SETTINGS, donor_selection, engine, experiment
sys.path.insert(0,str(experiment.COLOR/"bench"))
import sheet


def run():
    rows=[]
    destination=OUT/"swatches"
    for title,note,name,view,detail,height in sheet.ROWS:
        source=experiment.COLOR/"studies"/(name+".json")
        fixed=json.loads(source.read_text())
        # A single-brush pull is freshly dipped. In the crossing, just the brush
        # preparing the wet yellow stripe is dipped on its exterior.
        fractions={b:(donor_selection() if name!="wet-crossing" or b=="donor" else 0) for b in fixed["brushes"]}
        fixed["brush_feed"]={"by_brush":{b:SETTINGS["by_brush"]["donor" if b=="donor" else "receiver"]
                                             for b in fixed["brushes"]}}
        for a in fixed["actions"]:
            if a["op"]=="load":
                a["coat_fraction"]=fractions[a.get("brush","flat")]
        modes={}
        for key,law in (("before","film_split"),("after","coated_contact")):
            doc=dict(fixed,wet_exchange=law)
            folder=destination/key
            experiment.save(folder/(name+".json"),doc)
            with engine.Engine(doc) as b:
                for a in doc["actions"]:
                    b.apply(a)
                pixels=engine.png(b.pixels())
                (folder/(name+".png")).write_bytes(pixels)
                data=np.asarray(b.surface("amount")).reshape(b.height,b.width)
                x0,y0,x1,y1=[v*b.pixels_per_unit for v in detail]
                patch=data[y0:y1,x0:x1]
                s=b.stats()
                assert abs(s["balance_error"])<s["supplied"]*4e-6
                modes[key]=dict(paint_on_canvas=s["on_paper"],supplied=s["supplied"],balance_error=s["balance_error"],
                                bare_in_detail=float((patch==0).mean()),below_005_in_detail=float((patch<.05).mean()),
                                image_sha256=experiment.sha(folder/(name+".png")))
        assert modes["before"]["supplied"]==modes["after"]["supplied"]
        rows.append(dict(mark=name,original_hash=experiment.sha(source),modes=modes))
    experiment.save(destination/"results.json",dict(kernel=engine.NATIVE_ID,rows=rows))
    sheet.main(destination,ROOT/"Three-gestures.png","Wet contact on three saved gestures",
               (("before","Earlier contact"),("after","Wet bristle contact")))


if __name__=="__main__":
    run()
