"""Press the same recovered coat onto two grounds and follow its next clean landing."""
import base64
import ctypes as ct
import hashlib

import numpy as np
from PIL import Image, ImageDraw

from print_contact import CROP, Engine, EVENT, MODES, ROOT, TRANSFER_KINDS, instrument, recipe, save, top_up
import backings
from engine import NATIVE_ID
from pose_clock import set_pressure

OUT = ROOT/"outputs/paint-physics/evidence/print-pressure"
PEAKS = (0., .155, .31, .465, .62, .775, .93)
LOCAL_CONTACT = 256  # PrintProbe::local_exchange


# Source and second print remain on prepared ground for both trials.
def first_panel(x, y):
    return (x >= 270) & (x+y < 640)


def study(smooth=False, elevation_um=0.):
    doc=recipe("prepared",4,.86,"wipe")
    if smooth:
        ground=doc["canvas"]["ground_map"]
        z=np.frombuffer(base64.b64decode(ground["height_um_f32le"]),"<f4").copy().reshape(ground["height"],ground["width"])
        y,x=np.indices(z.shape)
        z[first_panel(x,y)]=elevation_um
        ground["height_um_f32le"]=base64.b64encode(z.tobytes()).decode()
        ground["sample_id"] += f" / first clean receiver planed to {elevation_um:g} um"
    return doc


def replay(doc, dose, peak, pigment_only, lib=None, mode=0, refinement=1, state_op=0):
    with Engine(doc) as b:
        for action in doc["actions"][:3]:
            b.apply(action)
        assert b.lib.bp_begin_origin(b.handle,*b.rectangle(),pigment_only)
        for action in doc["actions"][3:5]:
            b.apply(action)
        b.apply(top_up(dose))
        start=b.hair_states("flat")
        digest=hashlib.sha256(start.tobytes()).hexdigest()
        def held():
            return sum(s["native_donor_volume"] for s in b.brush_inventory("flat")["stores"].values())
        entry=held()
        first,_=set_pressure(doc["actions"][5],b.config,peak)
        events=[]
        if lib:
            lib.print_mode(mode)
            lib.print_refine(refinement)
        try:
            b.apply(first, transfer_sink=lambda buf:events.append(bytes(buf)))
            reached=lib.print_reached_samples() if lib else None
            after_first=b.brush_inventory("flat")["stores"]
        finally:
            if lib:
                lib.print_mode(0)
                lib.print_refine(1)
        ev=np.frombuffer(b"".join(events),dtype=EVENT)
        assert np.all(first_panel(ev["x"],ev["y"])) and not np.any(ev["kind"]==0)
        routes=np.bincount(ev["kind"],weights=ev["donor"],minlength=len(TRANSFER_KINDS)).astype(float)
        # One physical clock bin per millisecond; include events at initial touchdown.
        times=np.zeros((len(TRANSFER_KINDS),int(first["points"][-1][0])+1))
        np.add.at(times,(ev["kind"],np.floor(ev["ms"]).astype(int)),ev["donor"])
        first_left=held()
        image=Image.frombytes("RGB",CROP[2:],b.pixels(CROP)[2])
        events.clear()
        if state_op:
            assert lib.print_tuft_state(b.handle,b.brushes["flat"],state_op)
        b.apply(doc["actions"][6],transfer_sink=lambda buf:events.append(bytes(buf)))
        later=np.frombuffer(b"".join(events),dtype=EVENT)
        assert not np.any(first_panel(later["x"],later["y"])) and not np.any(later["kind"]==0)
        second=later["donor"].sum()
        final=held()
        assert max(abs(entry-routes.sum()-first_left),abs(first_left-second-final))*b.volume_unit_mm3<3e-7
        b.apply(doc["actions"][-1])
        assert held()==0
        return dict(start=digest,reached=reached,routes=routes*b.volume_unit_mm3, times=times*b.volume_unit_mm3,
                    entry=entry*b.volume_unit_mm3, second=second*b.volume_unit_mm3,
                    wipe=final*b.volume_unit_mm3, rgb=image,
                    stores={name:s["native_donor_volume"]*b.volume_unit_mm3 for name,s in after_first.items()})


def measure(doc,dose,peak,**options):
    all_paint=replay(doc,dose,peak,False,**options)
    pigment=replay(doc,dose,peak,True,**options)
    assert all_paint["rgb"].tobytes()==pigment["rgb"].tobytes()
    calibration=doc["charge_calibration"]
    base_density=calibration["base_density_mg_per_mm3"]
    density_difference=calibration["donor_density_mg_per_mm3"]-base_density
    def mass(key):
        return base_density*all_paint[key]+density_difference*pigment[key]
    routes=mass("routes")
    clock={}
    for name,history in zip(TRANSFER_KINDS,mass("times")):
        cumulative=history.cumsum()
        if cumulative[-1]>0:
            clock[name]=np.searchsorted(cumulative,cumulative[-1]*np.array([.1,.5,.9])).tolist()
    stores={name:base_density*v+density_difference*pigment["stores"][name] for name,v in all_paint["stores"].items()}
    row=dict(after_first_mg=stores, peak=peak, tip_load_mg=dose, incoming_hairs=[all_paint["start"],pigment["start"]],
             incoming_mg=mass("entry"), first_mg=routes.sum(), second_mg=mass("second"), wipe_mg=mass("wipe"),
             first_routes_mg=dict(zip(TRANSFER_KINDS,routes)), time_p10_p50_p90_ms=clock)
    if all_paint["reached"] is not None:
        assert all_paint["reached"]==pigment["reached"]
        row["contact_hair_samples"]=all_paint["reached"]
    return row,all_paint


def surface_comparison():
    """Read physical and optical fields over the same native window on both receivers."""
    window=(340,144,67,17)
    rows=[]
    sheet=Image.new("RGB",(766,389),"#faf8f4")
    pen=ImageDraw.Draw(sheet)
    for col,title in enumerate(("Smooth / whole","Smooth / native cells at 3x",
                                "Prepared / whole","Prepared / native cells at 3x")):
        pen.text(((6,180,384,558)[col],5),title,fill="black")
    for smooth in (True,False):
        base=study(smooth)
        for i,(dose,peak) in enumerate(((.1,.155),(.1,.62),(1.,.62))):
            first,_=set_pressure(base["actions"][5],base,peak)
            actions=[*base["actions"][:5],top_up(dose),first]
            doc=dict(base,actions=actions)
            with Engine(doc) as b:
                for action in actions[:-1]:
                    b.apply(action)
                initial=b.weigh()["brushes"]["flat"]["total_mg"]
                assert max(b.surface("amount",CROP))==0
                b.apply(first)
                left=b.weigh()["brushes"]["flat"]["total_mg"]
                rgb=Image.frombytes("RGB",CROP[2:],b.pixels(CROP)[2])
                wet=np.asarray(b.surface("amount",window))*doc["canvas"]["ground_map"]["paint_unit_um"]
                top=np.asarray(b.surface("free_surface_um",window))
            optics=backings.observe(doc,crop=window)
            _,remaining=backings.response(optics)
            rows.append(dict(support="smooth" if smooth else "prepared", tip_load_mg=dose,peak=peak,
                             initial_total_brush_mg=initial,final_total_brush_mg=left,
                             bare_fraction=float(np.mean(wet==0)),
                             fraction_above_um={str(threshold):float(np.mean(wet>threshold))
                                                for threshold in (.1,1.,5.)},
                             median_thickness_um=float(np.median(wet)),
                             relief_p90_p10_um=float(np.percentile(top,90)-np.percentile(top,10)),
                             backing_contrast_fraction=float(np.mean(remaining))))
            x=6 if smooth else 384
            y=22+121*i
            sheet.paste(rgb,(x,y))
            detail=rgb.crop((65,39,132,56)).resize((201,51),Image.Resampling.NEAREST)
            sheet.paste(detail,(x+174,y+23))
            pen.text((x,y+101),f"{dose:g} mg fresh tip load / peak {peak:g}",fill="black")
    sheet.save(OUT/"Receiver-grounds.png")
    save(OUT/"grounds.json",dict(kernel=NATIVE_ID,window_xywh=window,rows=rows))


def airborne_control():
    """Vary travel on a lower panel beyond the reach of the loaded flat."""
    rows=[]
    starts=None
    with instrument() as lib:
        lib.print_tuft_state.argtypes=[ct.c_void_p,ct.c_int,ct.c_int]
        for distance in (0.,.5,1.):
            doc=study(True,elevation_um=-1000.)
            first=doc["actions"][5]
            x0,y0=first["points"][0][1:3]
            first["points"]=[[t,x0+distance*(x-x0),y0+distance*(y-y0),p,90]
                             for t,x,y,p,_ in first["points"]]
            for peak in (0.,.155,.62):
                for name,mode in (("ordinary",0),("local contact",LOCAL_CONTACT)):
                    row,_=measure(doc,.1,peak,lib=lib,mode=mode)
                    assert row["contact_hair_samples"]==0 and row["first_mg"]==0
                    if starts is None:
                        starts=row["incoming_hairs"]
                    assert starts==row["incoming_hairs"]
                    rows.append(dict(travel_fraction=distance,mode=name,**row))
        swaps=[]
        for name,state,peak in (("record airborne geometry",1,0.),("ordinary local control",0,.62),
                                 ("restore bundle deflection and compression",2,.62),
                                 ("restore neighboring bridges",4,.62),("restore both",6,.62)):
            result,_=measure(doc,.1,peak,lib=lib,mode=LOCAL_CONTACT,state_op=state)
            assert result["contact_hair_samples"]==0 and result["first_mg"]==0
            swaps.append(dict(intervention=name,**result))
    local=[r["second_mg"] for r in rows if r["mode"]=="local contact"]
    save(OUT/"clearance.json",dict(kernel=NATIVE_ID,first_receiver_um=-1000.,
                                   local_second_mg_range=max(local)-min(local),full_travel_state_swaps=swaps,rows=rows))


def exchange_controls():
    """Change exchange on the first receiver only, then restore ordinary mechanics."""
    rows=[]
    with instrument() as lib:
        for smooth in (False,True):
            doc=study(smooth)
            for peak in (0., 1e-9, .155, .62):
                cases=[(name,MODES[name],1) for name in
                       ("ordinary","no pockets","no lateral exchange","neither exchange")]
                cases.extend(("local contact",LOCAL_CONTACT,n) for n in (1,2,4))
                cases.extend(("ordinary",0,n) for n in (2,4))
                for name,mode,n in cases:
                    row,_=measure(doc,.1,peak,lib=lib,mode=mode,refinement=n)
                    rows.append(dict(support="smooth" if smooth else "prepared",mode=name,
                                     refinement=n,**row))
    # Over a genuinely smooth receiver this path misses every hair at tiny pressure.
    # A missed first print must neither transfer paint nor drive the local contact rule.
    for n in (1,2,4):
        smooth_local={r["peak"]:r for r in rows if r["support"]=="smooth"
                      and r["mode"]=="local contact" and r["refinement"]==n}
        air,grazing=smooth_local[0.],smooth_local[1e-9]
        for r in (air,grazing):
            assert r["first_mg"]==0 and r["contact_hair_samples"]==0
        assert abs(air["second_mg"]-grazing["second_mg"])<1e-6
    save(OUT/"exchange.json",dict(kernel=NATIVE_ID,rows=rows))


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    rows=[]
    starts={}
    selected=(.31,.62,.93)
    sheet=Image.new("RGB",(636,526),"#faf8f4")
    pen=ImageDraw.Draw(sheet)
    for column,peak in enumerate(selected):
        pen.text((6+210*column,6),f"First print / peak {peak:.2f}",fill="black")
    for smooth in (False,True):
        doc=study(smooth)
        for i,dose in enumerate((0.,.1,1.)):
            for peak in PEAKS:
                row,read=measure(doc,dose,peak)
                assert row["incoming_hairs"]==starts.setdefault(dose,row["incoming_hairs"])
                rows.append(dict(support="smooth" if smooth else "prepared",**row))
                if not smooth and peak in selected:
                    x=6+210*selected.index(peak)
                    y=24+166*i
                    sheet.paste(read["rgb"],(x,y))
                    # Same native crop enlarged without interpolation for every cell.
                    detail=read["rgb"].crop((65,39,132,56)).resize((201,51), Image.Resampling.NEAREST)
                    sheet.paste(detail,(x,y+99))
                    pen.text((x,y+150),f"{dose:g} mg top-up / {row['first_mg']:.3f} mg from trail",fill="black")
    sheet.save(OUT/"Matched-prints.png")
    save(OUT/"sweep.json",dict(kernel=NATIVE_ID,rows=rows))


if __name__=="__main__":
    main()
    surface_comparison()
    exchange_controls()
    airborne_control()
