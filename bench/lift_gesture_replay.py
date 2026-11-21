"""Replay the three prepared-canvas edits and verify a fork immediately after loading."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

import numpy as np
from PIL import Image,ImageDraw

from regression import cli
from rework_trials import ROOT, save

OUT=ROOT/"outputs/paint-physics/evidence/lift-supply"


def receiver_actions(doc):
    first, second=doc["actions"][5:7]
    # Put the second landing on a separate row. The stock strokes on one
    # row can overlap when the retained brush is heavily loaded.
    second=dict(second,points=[[t,x,y+85,p,r] for t,x,y,p,r in second["points"]])
    return [first,second]


def main(studies):
    marks=json.loads((OUT/"coupons.json").read_text())["gesture_edits"]
    sheet=Image.new("RGB",(888,306),"white")
    draw=ImageDraw.Draw(sheet)
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    load=dict(starter["actions"][3],amount=.2,tracer=1)
    for mark in marks:
        if mark["support"]=="prepared":
            action=dict(op="stroke",brush="flat",points=mark["points"])
            name=mark["edit"].replace(" ","-")
            save(studies/(name+".json"),dict(starter,actions=[load,action,*receiver_actions(starter)]))
    receipt=[]
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)
        parent=path/"original.sqlite"
        cli("serve",parent,"--study",studies/"original.json",requests=[dict(op="quit")])
        for i,mark in enumerate(m for m in marks if m["support"]=="prepared"):
            name=mark["edit"]
            source=studies/(name.replace(" ","-")+".json")
            doc=json.loads(source.read_text())
            branch=path/f"edit-{i}.sqlite"
            cli("fork",parent,1,branch)
            actions=[dict(a,id=f"lift-{j}",if_revision=j) for j,a in enumerate(doc["actions"][1:],1)]
            replies=cli("serve",branch,requests=[*actions,dict(op="observe"),dict(op="quit")])
            shot=path/f"stroke-{i}.png"
            direct=cli("render",source,shot,"--at",2)[0]
            p=Image.open(shot).convert("RGB")
            whole=p.crop((0,0,256,112))
            assert hashlib.sha256(whole.tobytes()).hexdigest()==mark["image_sha256"]
            sources=direct["last_stroke"]["peeling_sheet_sources"]
            np.testing.assert_array_equal([sources[k] for k in ("exterior","tip","belly")],mark["sheet_source"])
            assert sources==replies[1]["last_stroke"]["peeling_sheet_sources"]
            for response,expected in zip(replies[2:4],mark["prints"]):
                tracer=response["tracer"]
                np.testing.assert_allclose(tracer["last_deposited"]-tracer["last_picked_up"],expected,rtol=1e-8)
            final=cli("render",source,shot)[0]
            assert final["image_sha256"]==hashlib.sha256(Path(replies[-2]["image"]).read_bytes()).hexdigest()
            labeled=Image.open(shot).convert("RGB")
            x=296*i+6
            draw.text((x,6),("Original lift","Ease pressure earlier","Turn toward the edge")[i],fill="black")
            sheet.paste(whole,(x,24))
            draw.text((x,139),"Lift detail, 2x",fill="black")
            sheet.paste(whole.crop((151,37,245,66)).resize((188,58),Image.Resampling.NEAREST),(x,156))
            draw.text((x,218),"Next two prints from this load",fill="black")
            for j,box in enumerate(((282,119,438,196),(438,204,594,281))):
                sheet.paste(labeled.crop(box).resize((140,69),Image.Resampling.LANCZOS),(x+j*144,233))
            receipt.append(dict(edit=name,fork_revision=1,stroke_revision=2,final_revision=replies[-2]["revision"],
                                final_revision_id=replies[-2]["revision_id"],image_sha256=final["image_sha256"],sources=sources))
    save(OUT/"public-replay.json",receipt)
    sheet.save(OUT/"Gesture-edits.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studies",type=Path)
    main(parser.parse_args().studies)
