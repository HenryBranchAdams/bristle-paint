"""Compare contact on a buried weave across material pitches and the artist's full sequence."""
import base64
import copy
import ctypes as ct
import hashlib
import json

import numpy as np

from PIL import Image, ImageDraw

from brush_exchange import trial_library
from engine import HAIR_FIELDS
from live_squeeze import EVENT
from relief_displacement import kernel
from lift_gesture_replay import receiver_actions
from support_handoff import (Engine, NATIVE_ID, ROOT, bind_handoff, check_ledger, save,
                             surface, with_firm_bed)

OUT = ROOT/"outputs/paint-physics/evidence/firm-touchdown"


def grid_document(base, z, scale):
    doc = copy.deepcopy(base)
    doc.pop("leveling")
    doc["brushes"]["flat"] = 9*scale
    doc["canvas"].update(width=80*scale, height=42*scale, pixels_per_unit=scale)
    doc["canvas"]["ground_map"].update(sample_id="Synthetic 50 um witness", width=320, height=168,
                                       height_um_f32le=base64.b64encode(z.astype("<f4").tobytes()).decode())
    return doc


def projected(lib, brush, xy):
    values = np.empty_like(xy)
    ptr = ct.POINTER(ct.c_double)
    lib.trial_interfaces(brush.handle, xy.ctypes.data_as(ptr), len(xy), values.ctypes.data_as(ptr))
    return values


def slide(scale, x, y, travel, pressure):
    return dict(op="stroke",brush="flat",points=[
        [t,(x+dx)*scale,y*scale,p,90] for t,dx,p in
        ((0,0,0), (50,0,pressure), (190,travel,pressure), (235,travel+1,0))])


def witness(lib, base, scale, geometry, fill):
    # Every adjacent pair of 50 µm stripes averages to zero in a 100 or
    # 200 µm cell. The smooth control has identical coarse material inventory.
    yy,xx = np.indices((168,320))
    z = 24.*((xx % 2)*2-1) if geometry == "ribbed" else np.zeros_like(xx,dtype=float)
    if geometry == "rolling":
        z = 20*np.sin(xx*2*np.pi/68)+15*np.cos(yy*2*np.pi/82)
    doc = grid_document(base,z,scale)
    clean_doc = grid_document(base,np.zeros_like(z),scale)
    with Engine(doc) as brush, Engine(clean_doc) as printer:
        blue = np.zeros((brush.height,brush.width), dtype="<f4")
        blue[12*scale:28*scale,12*scale:36*scale] = .16
        assert lib.trial_seed_wet_blue(brush.handle,blue.ctypes.data_as(ct.POINTER(ct.c_float)),blue.size,0x22499b)
        assert lib.trial_level_undercoat(brush.handle,40.,fill)
        brush.tracer_in_use = printer.tracer_in_use = True
        coords = np.column_stack(((xx[60:68,64:96].ravel()+.5)/4,(yy[60:68,64:96].ravel()+.5)/4))
        firm,wet = projected(lib,brush,coords).T
        truth = 40.+(1-fill)*z[60:68,64:96].ravel()
        np.testing.assert_allclose(wet-firm,6.4,atol=1e-5)
        stored = hashlib.sha256(surface(brush,"bound").tobytes()).hexdigest()
        initial_mass = brush.canvas_amount()
        brush.apply(slide(scale,16,20,22,.12))
        held,error = check_ledger(brush)
        assert abs(initial_mass-brush.canvas_amount()-held)<.001
        assert lib.trial_import_receiver(printer.handle,brush.handle,printer.brushes["flat"])
        np.testing.assert_allclose(check_ledger(printer)[0],held,atol=1e-7)
        prints = []
        for x,y in ((9,10),(46,32)):
            prior=printer.canvas_amount()
            # Separate rows and endpoints. Test the receiver before its print.
            assert not surface(printer,"amount")[int((y-8)*scale):int((y+8)*scale)].any()
            printer.apply(slide(scale,x,y,16,.55))
            balance,err=check_ledger(printer)
            received=printer.canvas_amount()-prior
            prints.append(received)
            assert abs(held-balance-sum(prints))<.001
            error=max(error,err)
        return dict(pitch_um=200/scale,ground=geometry,fill=fill,coarse_bound_sha256=stored,
                    firm_min_um=float(firm.min()),firm_max_um=float(firm.max()),
                    max_firm_error_um=float(abs(firm-truth).max()),tag_on_lift=held,
                    prints=prints,max_ledger_error=error)


def witnesses(original, starter):
    rows=[]
    with trial_library() as lib:
        bind_handoff(lib)
        ptr=ct.POINTER(ct.c_double)
        lib.trial_interfaces.argtypes=[ct.c_void_p, ptr, ct.c_size_t, ptr]
        lib.trial_interfaces.restype=None
        for scale in (1,2,4):
            for ground,fill in (("smooth",1),("ribbed",0),("ribbed",1)):
                rows.append(witness(lib,starter,scale,ground,fill))
            smooth,conform,level=rows[-3:]
            if scale==4:
                assert max(r["max_firm_error_um"] for r in rows[-3:])<1e-4
                np.testing.assert_allclose([smooth["tag_on_lift"],*smooth["prints"]],
                                           [level["tag_on_lift"],*level["prints"]],atol=.0001)
            else:
                assert conform["coarse_bound_sha256"]==level["coarse_bound_sha256"]
                assert conform["tag_on_lift"]==level["tag_on_lift"] and conform["prints"]==level["prints"]
        rolling=[]
        for config,label in ((original,"bare"),(starter,"firm")):
            for geometry in ("smooth","rolling"):
                rolling.append(dict(tuft=label,**witness(lib,config,4,geometry,1)))
        levels=[np.array([r["tag_on_lift"],*r["prints"]]) for r in rolling]
        assert np.max(abs(levels[1]-levels[0]))>1e-4
        np.testing.assert_allclose(levels[2],levels[3],rtol=0,atol=.0001)
    save(OUT/"material-grid.json",dict(kernel=NATIVE_ID, rows=rows, resolved_buried_control=rolling))


def artist_sequence(doc, case, refine=None, switch_at_cross=False):
    charge, stripe, wipe, red, cross = doc["actions"][:5]
    if case == "light":
        red=dict(red,amount=.20)
    with Engine(doc) as brush:
        for act in (charge,stripe,wipe):
            brush.apply(act)
        if case in ("set","fresh over set"):
            brush.apply({"op":"wait","seconds":13*doc["open_seconds"]})
            assert not surface(brush,"mobile_tracer").any()
        if case == "fresh over set":
            brush.apply(dict(charge,amount=.20))
            brush.apply(stripe)
            brush.apply(wipe)
        brush.apply(red)
        bed_hash=hashlib.sha256(surface(brush,"firm_surface_um").tobytes()).hexdigest()
        # Right-endpoint integration of overlapping disk time during the
        # crossing only. All branches use ordinary sampling on both prints.
        prior=0.
        pair_ms=overlap_ms=0.
        def trace(ms):
            nonlocal prior,pair_ms,overlap_ms
            hair=np.asarray(brush.hair_states("flat")).reshape(-1,len(HAIR_FIELDS))
            active=(hair[:-1,4]!=0)&(hair[1:,4]!=0)
            d=np.linalg.norm(np.diff(hair[:,2:4],axis=0),axis=1)
            pair_ms+=(ms-prior)*int(active.sum())
            overlap_ms+=(ms-prior)*int((active&(d<hair[:-1,5]+hair[1:,5])).sum())
            prior=ms
        if switch_at_cross: brush.lib.bp_firm_tuft_bed(brush.handle,1)
        if refine: refine(2)
        brush.apply(cross,observer=trace,interval_ms=.1)
        if refine: refine(1)
        held,error=check_ledger(brush)
        crossing=brush.stats()["last_stroke"]
        prints=[]
        picture=np.frombuffer(brush.pixels()[2],np.uint8).copy()
        for act in receiver_actions(doc):
            bed=surface(brush,"amount")
            def clean(data):
                ev=np.frombuffer(data,dtype=EVENT)
                assert not bed[ev["y"],ev["x"]].any()
            brush.apply(act,transfer_sink=clean)
            s=brush.stats()
            remaining,err=check_ledger(brush)
            received=s["tracer"]["last_deposited"]-s["tracer"]["last_picked_up"]
            prints.append(received)
            assert abs(held-remaining-sum(prints))<.001
            error=max(error,err)
        return dict(firm_before_sha256=bed_hash,tag_on_lift=held,clean_prints=prints,
                    deposited=crossing["deposited"],picked_up=crossing["picked_up"],
                    overlapping_pair_time=overlap_ms/pair_ms,max_ledger_error=error),picture


def integration(original, firm):
    rows=[]
    plate=Image.new("RGB",(280*3,216*2),"#f6f3ec")
    pen=ImageDraw.Draw(plate)
    def compare(case,refine=None,switch_at_cross=False):
        prior,a=artist_sequence(original,case,refine)
        current,b=artist_sequence(original if switch_at_cross else firm,case,refine,switch_at_cross)
        if switch_at_cross:
            assert prior["firm_before_sha256"]==current["firm_before_sha256"]
        if case in ("set","fresh over set") and not refine and not switch_at_cross:
            y=216*int(case=="fresh over set")
            for image,i,title in ((a,0,"Previous"),(b,1,"Firm at touchdown")):
                im=Image.fromarray(image.reshape(300,600,3))
                x=3+280*i
                pen.text((x,y+3),case+" / "+title,fill="black")
                plate.paste(im.crop((12,38,286,153)),(x,y+21))
                plate.paste(im.crop((88,82,150,114)).resize((124,64),Image.Resampling.NEAREST),(x,y+141))
            diff=abs(a.astype(int)-b.astype(int)).reshape(300,600,3).max(axis=2)
            intensity=Image.fromarray(np.minimum(255,diff*4).astype("uint8"))
            pen.text((563,y+3),"Absolute RGB difference, 4x gain",fill="black")
            plate.paste(intensity.crop((12,38,286,153)),(563,y+21))
            plate.paste(intensity.crop((88,82,150,114)).resize((124,64),Image.Resampling.NEAREST),(563,y+141))
        delta=np.abs(a.astype(int)-b.astype(int)).reshape(-1,3)
        for r in (prior,current):
            if case=="set": assert r["tag_on_lift"]==0 and r["clean_prints"]==[0,0]
            else: assert min(r["clean_prints"])>0
        return dict(case=case,crossing_sampling=2 if refine else 1, switch_at_cross=switch_at_cross,bare=prior,firm=current,
                    changed_pixels=int((delta.max(axis=1)>0).sum()),rms=float(np.sqrt(np.mean(delta**2))),
                    max_channel_change=int(delta.max()))
    for case in ("loaded","light","fresh over set","set"):
        rows.append(compare(case))
    rows.append(compare("fresh over set",switch_at_cross=True))
    switch='extern "C" void refine_crossing(int value){movement_refine=value;}'
    with kernel(switch,[("struct Tables {","static int movement_refine=1;\nstruct Tables {"),
                        ("ceil(sweep / .72)","ceil(sweep / (.72/movement_refine))"),
                        ("ceil(travel / .78f)","ceil(travel / (.78f/movement_refine))")]) as lib:
        lib.refine_crossing.argtypes=[ct.c_int]
        lib.refine_crossing.restype=None
        rows.append(compare("fresh over set",lib.refine_crossing))
    save(OUT/"artist-sequence.json",dict(kernel=NATIVE_ID,rows=rows))
    plate.save(OUT/"Crossing-set-oil.png")


if __name__=="__main__":
    base=json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    firm=with_firm_bed(base)
    witnesses(base,firm)
    integration(base,firm)
