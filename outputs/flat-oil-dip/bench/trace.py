"""Trace blue material and bracket its visible signal at the same deposited geometry."""
import copy
import json
import numpy as np

from preparation import OUT, PLAN_DATA, donor_selection, engine, experiment, study
from donor_split import crossed


def run():
    selected = donor_selection()
    fit = experiment.fitted()
    rows = []
    with experiment.archive() as archive:
        for i in PLAN_DATA["scale_marks"]:
            pair = experiment.Pair(archive,i,fit["source_widths"])
            chips = json.loads((experiment.PREVIOUS/f"evidence/contact/2x/{i:02d}.json").read_text())
            colors = [np.asarray(chips[k],float) for k in ("paper","receiver","donor")]
            real = experiment.arrays(experiment.COLOR/f"evidence/loaded-crossings/photographs/{i:02d}.npz")
            records, samples = {}, {}
            for name,d,r in (("before",0,0),("donor",selected,0),("receiver",0,selected),("both",selected,selected),
                             ("film",selected,0)):
                doc = study(pair,fit,2,d,r)
                if name=="film":
                    doc["wet_exchange"]="coated_contact"
                records[name],samples[name] = crossed(pair,fit,False,False,colors,document=doc)
                if name in ("before","donor","film"):
                    for ink, source in (("red",2),("blue",0)):
                        single = copy.deepcopy(doc)
                        for a in single["actions"][::2]:
                            a["color"]=doc["actions"][source]["color"]
                        check, images = crossed(pair,fit,False,False,colors,document=single)
                        assert check == records[name]
                        for channel in ("amount","tracer","prior"):
                            np.testing.assert_array_equal(images[channel],samples[name][channel])
                        samples[name][ink]=images["wake"]
            for first,second in (("before","receiver"),("donor","both")):
                assert records[first]["donor_bed_sha256"]==records[second]["donor_bed_sha256"]
            for first,second in (("before","donor"),("receiver","both")):
                assert records[first]["charged_receiver_sha256"]==records[second]["charged_receiver_sha256"]
            assert records["film"]["charged_receiver_sha256"]==records["before"]["charged_receiver_sha256"]
            for brush in ("donor","receiver"):
                actual=[sum(s["native_volume"] for s in r["initial_stores"][brush].values()) for r in records.values()]
                np.testing.assert_allclose(actual,actual[0],rtol=2e-7)
            for label,lo,hi in (("near",.125,1.),("far",1.,2.)):
                mask,share=experiment.clean_window(real,samples,lo,hi,.04)
                for name, data in samples.items():
                    results = dict(samples=int(mask.sum()), eligible_share=share,
                               actual_scan=float(np.clip(real["wake"][mask],0,1).mean()),
                               material_depth=float(data["amount"][mask].mean()),donor_depth=float(data["tracer"][mask].mean()),
                               volume_fraction=float(data["tracer"][mask].sum()/data["amount"][mask].sum()))
                    for key in ("wake","red","blue"):
                        if key in data:
                            results[key] = float(np.clip(data[key][mask],0,1).mean())
                    records[name][label] = results
            rows.append(dict(mark=i,modes=records))
    experiment.save(OUT/"pickup-and-color.json",dict(kernel=engine.NATIVE_ID,fraction=selected,rows=rows,
        color_controls="Pure-red and pure-blue tubes at identical total and donor deposits, passive tags, bristle charge, hand path and transfer events. Clipped camera projection is dimensionless. The source images give no pigment assay.",
        intervals=["before geometric stripe exit","exit to one width","one to two widths","two widths to release"]))
    print("Exterior and internal inventory, four preparations and fixed-deposit recoloring passed on marks 14, 23 and 27.")


if __name__=="__main__":
    run()
