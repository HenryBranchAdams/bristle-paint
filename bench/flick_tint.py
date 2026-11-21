"""Cross the measured color path with the moving fan trial on a persistent loaded flat."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from flick_body import RECT, body_kernel, regions
from flick_optics import OUT, ROOT, action, color_text, contrast, filmed, geometry, save, score, signature, widths
from film_view import FilmView
from flick_tracks import read_tracks
from lift_gesture_replay import receiver_actions
from regression import cli
from rework_trials import Engine


def main(video):
    _,_,_,_,real,paper,paint,observed=filmed(video)
    peak=score(observed)["peak95"]
    body,_,margin=regions(observed,peak)
    starter=json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    palette=OUT/"flick-pink.json"
    plate=Image.new("RGB",(5*206,2*256),"#f6f3ec")
    pen=ImageDraw.Draw(plate)
    def panel(image,col,row,title):
        x,y=3+206*col,3+256*row
        pen.text((x,y),title,fill="black")
        plate.paste(image,(x,y+17))
        plate.paste(image.crop((82,47,172,78)).resize((180,62),Image.Resampling.NEAREST),(x,y+181))
    docs=[]
    data=[]
    with body_kernel() as lib:
        for support in ("prepared","smooth"):
            for j,charge in enumerate((.2,.86)):
                doc=geometry(starter,support,True)
                doc["brushes"]["flat"]=50
                doc["canvas"]["paper"]=color_text(paper)
                load=dict(doc["actions"][3],amount=charge,color=color_text(paint),tracer=1)
                stroke=action("filmed","moving")
                doc["actions"]=[load,stroke,*receiver_actions(doc)]
                held=set()
                panel(Image.fromarray(real),0,j,f"Filmed oil / model row {charge:.0%}")
                for mode in (0,3):
                    with Engine(doc) as b:
                        view=FilmView(b,palette,doc["actions"])
                        blank=np.array(Image.frombytes("RGB",RECT[2:],b.pixels(RECT)[2]))
                        b.apply(load)
                        def fork(ms):
                            if ms==430:
                                held.add(signature(b))
                                lib.body_switch(mode,0)
                        b.apply(stroke,observer=fork,interval_ms=.1)
                        lib.body_switch(0,0)
                        record=dict(support=support,charge=charge,fan="narrow" if mode else "stock",
                                    deposit=b.stats()["last_stroke"]["deposited"],material=signature(b),views={})
                        for i,name in enumerate(("native","fitted pink")):
                            if i:
                                w,h,rgb=view.pixels()
                                image=Image.frombytes("RGB",(w,h),bytes(rgb)).crop((0,0,*RECT[2:]))
                            else:
                                image=Image.frombytes("RGB",RECT[2:],b.pixels(RECT)[2])
                            signal=contrast(blank,np.array(image),paint-paper)
                            record["views"][name]=dict(body_rgb=np.array(image)[body].mean(axis=0).tolist(),
                                body_mae=float(np.abs(np.asarray(image)[body].astype(float)-real[body]).mean()),
                                visible_margin=int((signal[margin]>=.1*peak).sum()),
                                tracks=read_tracks(signal[8:146,45:181],peak),width_errors=widths(signal,observed,peak))
                            if support=="prepared":
                                panel(image,1+2*bool(mode)+i,j,("Narrow fan" if mode else "Stock fan")+" / "+name)
                                if i and not mode:
                                    docs.append((doc,hashlib.sha256(image.tobytes()).hexdigest()))
                        assert record["material"]==signature(b)
                        prints=[]
                        for q in doc["actions"][2:]:
                            b.apply(q)
                            s=b.stats()
                            tr=s["tracer"]
                            prints.append(tr["last_deposited"]-tr["last_picked_up"])
                            assert max(abs(s["balance_error"]),abs(tr["supplied"]-tr["wiped"]-
                                    tr["on_brushes"]["flat"]-b.lib.bp_canvas_donor(b.handle)))<.001
                        record["prints"]=prints
                        data.append(record)
                assert len(held)==1
    with TemporaryDirectory() as directory:
        folder=Path(directory)
        for doc,digest in docs:
            path=folder/"replay.json"
            save(path,doc)
            cli("render",path,folder/"test.png","--at",2,"--film-palette",palette)
            with Image.open(folder/"test.png") as f:
                actual=f.convert("RGB").crop((0,0,*RECT[2:]))
                assert hashlib.sha256(actual.tobytes()).hexdigest()==digest
    save(OUT/"combined.json",dict(rows=data,source_tracks=read_tracks(observed[8:146,45:181],peak)))
    plate.save(OUT/"Fan-and-pigment.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    main(p.parse_args().video)
