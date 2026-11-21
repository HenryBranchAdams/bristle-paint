"""After a common wet crossing, wipe either edge and follow the donor through two clean prints."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image,ImageDraw

from feed_retention import prefix
from flick_loading import stocks
from lift_gesture_replay import receiver_actions
from regression import cli
from selective_wipe import OUT, wipe_across
from support_handoff import check_ledger
from wet_tile import Engine, ROOT, save


def main():
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    entry=doc["actions"][:5]
    prints=receiver_actions(doc)
    cases=[]
    sheet=Image.new("RGB",(2*251,3*132),"#faf8f4")
    with TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        study=tmp/"cross.json"
        save(study,dict(doc,actions=entry))
        parent=tmp/"cross.sqlite"
        ancestor=cli("serve",parent,"--study",study,requests=[dict(op="quit")])[0]
        for j,mode in enumerate(("Even","Wipe left","Wipe right")):
            with Engine(doc) as brush:
                for a in entry:
                    brush.apply(a)
                initial=prefix(brush)
                before, _=check_ledger(brush)
                original=stocks(brush).sum()
                # Across arms the same total paint remains. Recovered donor
                # has a lateral distribution of its own, so let its amount vary.
                actions=wipe_across(brush,mode,.35*original)
                held=stocks(brush)
                after,err=check_ledger(brush)
                row=dict(mode=mode,prefix=initial,before_tag=before,after_tag=after,
                         total_retained=float(held.sum()),balance=err,prints=[])
                for i,landing in enumerate(prints):
                    brush.apply(landing)
                    state=brush.stats()
                    tag=state["tracer"]
                    assert state["last_stroke"]["picked_up"]==0
                    left,error=check_ledger(brush)
                    row["prints"].append(dict(total=state["last_stroke"]["deposited"],tagged=tag["last_deposited"],
                                              tagged_left=left,balance=error))
                    assert abs(after-tag["last_deposited"]-left)<2e-4
                    after=left
                    p=np.array(landing["points"])
                    x0=max(0,int(p[:,1].min())-25)
                    y0=max(0,int(p[:,2].min())-35)
                    crop=(x0,y0,min(239,brush.width-x0),min(84,brush.height-y0))
                    im=Image.frombytes("RGB",crop[2:],bytes(brush.pixels(crop)[2]))
                    x,y=251*i+3,132*j+3
                    ImageDraw.Draw(sheet).text((x,y),f"{mode} / clean print {i+1}",fill="black")
                    sheet.paste(im,(x,y+16))
                expected_rgb=bytes(brush.pixels()[2])
            branch=tmp/f"fork-{j}.sqlite"
            cli("fork",parent,5,branch)
            edits=[dict(a,id=f"action-{i}") for i,a in enumerate(actions+prints)]
            repeated=[edits[0],*edits]
            answers=cli("serve",branch,requests=[*repeated,dict(op="quit")])
            assert answers[0]["revision_id"]==ancestor["revision_id"]
            assert answers[2]["repeated"] and answers[1]["revision_id"]==answers[2]["revision_id"]
            final=answers[-2]
            assert final["tracer"]["last_deposited"]==row["prints"][-1]["tagged"]
            journal=tmp/"export.json"
            image=tmp/"replay.png"
            cli("export",branch,journal)
            assert json.loads(journal.read_text())["actions"]==entry+actions+prints
            receipt=cli("render",journal,image)[0]
            with Image.open(image) as im:
                assert im.convert("RGB").tobytes()==expected_rgb
            row.update(revision=final["revision"],revision_id=final["revision_id"],
                       rgb_sha256=hashlib.sha256(expected_rgb).hexdigest(),png_sha256=receipt["image_sha256"])
            cases.append(row)
        assert len({r["prefix"] for r in cases})==1
        assert max(r["total_retained"] for r in cases)-min(r["total_retained"] for r in cases)<.0002
        assert len({r["rgb_sha256"] for r in cases})==3
    OUT.mkdir(parents=True,exist_ok=True)
    sheet.save(OUT/"Wiped-pickup.png")
    save(OUT/"wet-prints.json",dict(rows=cases))


if __name__=="__main__":
    main()
