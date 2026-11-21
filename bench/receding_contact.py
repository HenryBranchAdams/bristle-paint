"""Follow the loss of wet contact area through a prescribed withdrawal and a loaded flat."""
import ctypes as ct
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lift_gesture_replay import receiver_actions
from normal_split import Engine, GESTURE, ROOT, PTR, amounts, geometry, press, save, trial_kernel

OUT=ROOT/"outputs/paint-physics/evidence/receding-contact"


def check_faces(lib):
    f=lib.receding_coupon
    f.argtypes=[ct.c_int,ct.c_int,ct.c_int,ct.c_float,ct.c_float,ct.c_bool,
                ct.c_float,ct.c_float,ct.c_bool,ct.c_bool,PTR]
    f.restype=None
    rows=[]
    for grid in (2,4,8,16):
        for hairs,spacing in ((1,0),(2,0),(2,.75),(2,3)):
            for steps in (1,4,16,64):
                for phase in (0,.37):
                    readings=[]
                    for reverse in (False,True):
                        data=(ct.c_double*7)()
                        f(grid,steps,hairs,spacing,phase,reverse,0,.2,False,True,data)
                        readings.append(list(data))
                    np.testing.assert_allclose(*readings,atol=2e-6)
                    area,deposit,pickup,mass,blue,printed,held=readings[0]
                    assert max(abs(mass),abs(blue))<5e-6 and pickup>0 and printed>0,(grid,steps,hairs,spacing,phase,readings)
                    expected=np.pi*(1-1/(2*hairs)) if spacing==0 else (np.pi if spacing==3 else None)
                    if expected is not None and grid==16:
                        np.testing.assert_allclose(area,expected,atol=.003)
                    rows.append(dict(grid=grid,tips=hairs,spacing=spacing,phase=phase,steps=steps,
                                     area=area,expected=expected,pickup=pickup,deposit=deposit,
                                     next_print=printed,held=held,mass_error=mass,blue_error=blue))
    for set_film,charge in ((True,0),(True,2),(False,2)):
        data=(ct.c_double*7)()
        f(8,32,1,0,.37,False,charge,.2,set_film,True,data)
        if set_film and not charge: assert data[2]==0 and data[1]==0
        assert max(abs(data[3]),abs(data[4]))<2e-5
    save(OUT/"faces.json",dict(rows=rows))


def pulls(lib,starter):
    rows=[]
    marks=[]
    for support in ("smooth","prepared"):
        doc=geometry(starter,support,large=True)
        for travel in (0,1):
            pts=[p.copy() for p in GESTURE["points"]]
            for p in pts:
                if p[0]>395: p[1]=190+travel*(p[1]-190)
            snapshots=set()
            for mode in (0,2,4):
                for steps in (1,4,8,16):
                    with Engine(doc) as b:
                        lib.lift_settings(0,.78,.72)
                        b.apply(dict(doc["actions"][3],amount=.2,tracer=1))
                        state=[]
                        def fork(ms):
                            if abs(ms-395)<1e-6:
                                h=hashlib.sha256()
                                h.update(np.asarray(b.surface("amount")).tobytes())
                                h.update(np.asarray(b.hair_states("flat")).tobytes())
                                state.append(h.hexdigest())
                                lib.lift_settings(mode,.78/steps,.72/steps)
                        b.apply(dict(GESTURE,points=pts),observer=fork,interval_ms=.1)
                        assert len(state)==1
                        snapshots.add(state[0])
                        deposited,picked=amounts(lib,b)
                        area=lib.released_area(b.handle)
                        held=b.stats()["tracer"]["on_brushes"]["flat"]
                        w,h,raw=b.pixels((0,0,256,112))
                        rgb=np.frombuffer(raw,np.uint8).reshape(h,w,3)
                        if mode==0:
                            if steps==1: references={}
                            references[steps]=rgb.copy()
                        delta=abs(rgb.astype(float)-references[steps])
                        if support=="prepared" and steps==1:
                            marks.append((travel,mode,Image.fromarray(rgb)))
                        lib.lift_settings(0,.78,.72)
                        prints=[]
                        for action in receiver_actions(doc):
                            b.apply(action)
                            tracer=b.stats()["tracer"]
                            prints.append(tracer["last_deposited"]-tracer["last_picked_up"])
                        end=b.stats()
                        donor=end["tracer"]
                        remaining=donor["on_brushes"]["flat"]
                        error=donor["supplied"]-donor["wiped"]-remaining-b.lib.bp_canvas_donor(b.handle)
                        assert abs(held-sum(prints)-remaining)<.001
                        assert max(abs(end["balance_error"]),abs(error))<.001
                        rows.append(dict(support=support,travel_mm=2.7*travel,mode=mode,steps=steps,
                                         before_lift=state[0],area=area,deposited=deposited,pickup=picked,
                                         held=held,prints=prints,rgb_rms=float(np.sqrt(np.mean(delta**2))),
                                         max_rgb=int(delta.max()),changed_pixels=int((delta.max(axis=2)>0).sum()),
                                         ledger=end["balance_error"],tag_error=error))
            assert len(snapshots)==1
    save(OUT/"pulls.json",dict(rows=rows))
    sheet=Image.new("RGB",(790,346),"#f8f6f0")
    draw=ImageDraw.Draw(sheet)
    for travel,mode,img in marks:
        x=5+260*(mode//2)
        y=6+170*travel
        draw.text((x,y),("Stopped lift" if not travel else "2.7 mm moving lift")+" / "+
                  {0:"starter",2:"last contact",4:"receding area"}[mode],fill="black")
        sheet.paste(img,(x,y+23))
        # Native last contact at x=190 (stopped) or the terminal band x=209..239 (moving).
        cx=190 if not travel else 229
        sheet.paste(img.crop((cx-12,44,cx+12,56)).resize((48,24),Image.Resampling.NEAREST),(x+2,y+138))
    sheet.save(OUT/"Pulls.png")


def main():
    starter=json.loads((ROOT/"studies/artist-oil.json").read_text())
    assert starter["canvas"]["ground_map"]["mm_per_unit"]==.2
    OUT.mkdir(parents=True,exist_ok=True)
    with trial_kernel(Path(__file__).with_name("receding_control.cpp").read_text()) as lib:
        lib.lift_settings.argtypes=[ct.c_int,ct.c_float,ct.c_double]
        lib.split_amounts.argtypes=[ct.c_void_p,PTR]
        lib.released_area.argtypes=[ct.c_void_p]
        lib.released_area.restype=ct.c_double
        lib.split_seed.argtypes=[ct.c_void_p,ct.c_bool]
        lib.split_seed.restype=None
        check_faces(lib)
        pulls(lib,starter)
        rows=[]
        for support in ("smooth","prepared"):
            doc=geometry(starter,support,large=True)
            doc.pop("leveling")
            for fixed in (False,True):
                for refined in (False,True):
                    r=press(lib,doc,fixed,160,.2,4,refined)
                    rows.append(dict(support=support,set_blue=fixed,refined=refined,**r))
        save(OUT/"undercoat.json",dict(rows=rows))


if __name__=="__main__":
    main()
