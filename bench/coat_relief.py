"""Test whether a wet flat can retain color while filling the receiving relief."""

from argparse import ArgumentParser
from base64 import b64encode
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from backings import luminance, neutral
import coated_refill as trials
from contact_audit import HOP_ANCHOR
from engine import Engine, NATIVE_ID
from material_grid import regrid
from oil_ground_profiles import bands
from pickup_placement import RAKING, read_stroke
from prepared_ground import case_study, geometry
from pressure_cadence import stock_revisions, wet_document
from relief_displacement import kernel
from rework_trials import ROOT, save
from shoreline_contact import crop_fields
from support_handoff import check_ledger
from thaw_shoreline import FIXTURES, read_study
from tip_to_coat import setup


ARMS = (("Oil-fast", 0), ("Favor lower wet sites", 1))
ORDER_ARMS = (*ARMS, ("Favor lower original sites", 2), ("Buffer only", 3))
SAMPLES = ((4, 1.), (4, .5), (8, 1.))
BODY = (70, 38, 70, 36)
TAIL = (214, 38, 30, 36)

HOOKS = [
    ("struct Engine {", """struct Engine {
    int trial_fill_mode=0;
    double trial_fill_step=1.;
    std::vector<float> trial_receiving_surface;"""),
    ("    void stroke(int tool, const Pose *poses, int count, Observer observe = nullptr, double interval = 0) {",
     """    void stroke(int tool, const Pose *poses, int count, Observer observe = nullptr, double interval = 0) {
        if (trial_fill_mode==2) {
            trial_receiving_surface.resize(canvas.size());
            for (size_t i=0;i<canvas.size();++i)
                trial_receiving_surface[i]=float(free_surface_um(canvas[i]));
        }"""),
    (HOP_ANCHOR, "            int n = std::max(1, int(std::ceil(sweep / (.72 * trial_fill_step))));"),
    ("            int hops = std::max(1, int(std::ceil(travel / .78f)));",
     "            int hops = std::max(1, int(std::ceil(travel / (.78f * float(trial_fill_step)))));"),
    ("        const float receiver_focus = scumble_relief ?",
     """        const float leveling_focus = !scumble_relief && trial_fill_mode>0 && a.mechanical_contact
            ? ease((fullness-.32f)/.36f)*contact*(1.f-peel) : 0.f;
        const float receiver_focus = leveling_focus>0 ? leveling_focus : scumble_relief ?"""),
    ("""                        if (fill_focus>0) {
                            site.height_um=-receiving_height(ix,iy);""",
     """                        if (leveling_focus>0) {
                            if (trial_fill_mode==1) site.height_um=-free_surface_um(c);
                            if (trial_fill_mode==2) site.height_um=-trial_receiving_surface[&c-canvas.data()];
                        } else if (fill_focus>0) {
                            site.height_um=-receiving_height(ix,iy);"""),
    ("const double relief_scale=fill_focus>0 ? 20. : 4.;",
     "const double relief_scale=(leveling_focus>0 || fill_focus>0) ? 20. : 4.;"),
]
ABI = """
extern "C" void bp_trial_receiver_fill(Engine *e,double step,int mode) {
    e->trial_fill_step=step;
    e->trial_fill_mode=mode;
}
"""


@contextmanager
def instrument():
    with kernel(ABI, HOOKS) as lib:
        lib.bp_trial_receiver_fill.argtypes = [ct.c_void_p,ct.c_double,ct.c_int]
        lib.bp_trial_receiver_fill.restype = None
        yield


def configure(brush, step, value):
    brush.lib.bp_trial_receiver_fill(brush.handle,step,value)


def reference_ground(doc, profile):
    ground = doc["canvas"]["ground_map"]
    # Reflect the one observed section in its measured axis. Extruding it
    # across the stroke leaves a strip control with no invented other axis.
    patch = np.asarray(profile["sections"]["T1"]["pitch_um"]["25"]["ground_um"],dtype=float)
    width, height = ground["width"]*2, ground["height"]*2
    line = np.pad(patch-patch.mean(),(0,width-len(patch)),mode="symmetric")
    heights = np.broadcast_to(line, (height,width))
    pitch = [q/2 for q in ground["pitch_mm"]]
    ground.update(width=width,height=height,pitch_mm=pitch,datum_um=0.,
                  height_um_f32le=b64encode(heights.astype("<f4").tobytes()).decode(),
                  sample_id="Duivenvoorden Fig. 9 T1, one buried chalk boundary repeated and extruded")


def coupon(doc, step, value, rect, tail, reflectance=None):
    if reflectance is not None:
        code = neutral(reflectance)
        doc = dict(doc,canvas=dict(doc["canvas"],paper="#"+f"{code:02x}"*3))
    with Engine(doc) as brush:
        brush.tracer_in_use = True
        for action in doc["actions"][:-1]:
            brush.apply(action)
        original = crop_fields(brush,rect,("ground_um","free_surface_um","amount"))
        configure(brush,step,value)
        brush.apply(doc["actions"][-1])
        fields = crop_fields(brush,rect,("amount","free_surface_um","mobile","tracer"))
        roughness = crop_fields(brush,tail,("amount",))["amount"]
        _,error = check_ledger(brush)
        state = sha256(brush.hair_states("flat"))
        for field in fields.values():
            state.update(field.tobytes())
        material = dict(state=state.hexdigest(), rows=fields, original=original, tail=roughness,
                        stats=brush.stats(), ledger_error=error)
        material["diffuse"] = brush.pixels(rect,albedo=True)[2]
        if reflectance is None:
            material["raking"] = Image.frombytes("RGB",(brush.width,brush.height),brush.pixels(light=RAKING)[2])
    return material


def characterize(doc, samples, case, step, value):
    mult = doc["canvas"]["pixels_per_unit"]//4
    rect, tail = [tuple(mult*v for v in crop) for crop in (BODY,TAIL)]
    run = coupon(doc,step,value,rect,tail)
    under = [coupon(doc,step,value,rect,tail,reflectance) for reflectance in (.053,.75)]
    assert all(sample["state"]==run["state"] for sample in under)
    dark, light = [np.asarray(luminance(sample["diffuse"])) for sample in under]
    transmission = (light-dark)/(luminance(bytes([neutral(.75)])*3)[0]-luminance(bytes([neutral(.053)])*3)[0])
    heights = run["rows"]
    base = run["original"]["ground_um"]
    top = heights["free_surface_um"]
    factor = doc["canvas"]["ground_map"]["paint_unit_um"]
    thick = heights["amount"]*factor
    stats = run["stats"]
    stroke = stats["last_stroke"]
    span = np.percentile(top,[5,95])
    row = dict(case=case,sampling=samples,requested_rule=value,clock_step=step,mean_paint_um=float(thick.mean()),
               body_gap=float((thick==0).mean()),tail_gap=float((run["tail"]==0).mean()),
               backing_fraction=float(transmission.mean()),body_height_span_um=float(span[1]-span[0]),
               ground_rms_um=float(base.std()),paint_height_rms_um=float(top.std()),
               horizontal_bands=bands(base,top,50./mult),
               transverse_bands=bands(base.T,top.T,50./mult),
               gross_placed=stroke["deposited"],gross_pickup=stroke["picked_up"],
               displaced=stroke["displaced_volume"],brush_held=stats["brushes"]["flat"]["load"],
               ledger_error=run["ledger_error"],material_sha256=run["state"],
               ground_paint_covariance_um2=float(((base-base.mean())*(thick-thick.mean())).mean()))
    return row,run["raking"]


def sheet(output, tiles):
    # The marks stay at the native dimensions of the reference replay.
    w,h = tiles[0][1].size
    plate = Image.new("RGB",(2*(w+12)+8,len(tiles)*(h+25)+8),"#f6f2e9")
    draw = ImageDraw.Draw(plate)
    for j,(title,stock,trial) in enumerate(tiles):
        for i,(label,panel) in enumerate((("Oil-fast",stock),("Favor lower wet sites",trial))):
            x,y = 8+i*(w+12),8+j*(h+25)
            draw.text((x,y),f"{title} · {label}",fill="#293c44")
            plate.paste(panel,(x,y+16))
    plate.save(output)


def coupons(output, profile):
    source = json.loads((ROOT/"studies/artist-flat.json").read_bytes())
    setup(source)
    rows,tiles = [],[]
    for support in ("smooth","prepared","OCT section"):
        base = geometry(source,"smooth" if support=="OCT section" else support)
        if support=="OCT section":
            reference_ground(base,profile)
        for grid,step in SAMPLES:
            for case in ("loaded","light","wet","set"):
                if step==.5 and case=="set":
                    continue
                doc = regrid(case_study(base,case),grid)
                images = []
                for _,value in ARMS:
                    row,raking = characterize(doc,grid,case,step,value)
                    rows.append(dict(support=support,**row))
                    images.append(raking)
                if (grid,step)==SAMPLES[0]:
                    tiles.append((f"{support} / {case}",*images))
                print(support,grid,step,case,[round(r["body_height_span_um"],2) for r in rows[-2:]],flush=True)
        save(output/"coupons.json",dict(kernel=NATIVE_ID,rows=rows))
    sheet(output/"coupons.png",tiles)


def order_check(profile):
    source = json.loads((ROOT/"studies/artist-flat.json").read_bytes())
    setup(source)
    rows = []
    for support in ("smooth","prepared","OCT section"):
        base = geometry(source,"smooth" if support=="OCT section" else support)
        if support=="OCT section":
            reference_ground(base,profile)
        for grid in (4,8):
            for phase in ("loaded","wet"):
                doc = regrid(case_study(base,phase),grid)
                for label,value in ORDER_ARMS:
                    row,_ = characterize(doc,grid,phase,1.,value)
                    rows.append(dict(support=support,variant=label,**row))
                print(support,grid,phase,[round(r["body_height_span_um"],2) for r in rows[-4:]],flush=True)
    return rows


def stack(profile):
    source = json.loads((ROOT/"studies/artist-flat.json").read_bytes())
    setup(source)
    base = geometry(source,"smooth")
    reference_ground(base,profile)
    rows = []
    for grid in (4,8):
        doc = regrid(case_study(base,"loaded"),grid)
        mult = grid//4
        rect = tuple(v*mult for v in BODY)
        load, stroke = doc["actions"]
        for label,value in ORDER_ARMS[:3]:
            with Engine(doc) as brush:
                brush.tracer_in_use = True
                configure(brush,1.,value)
                ground = crop_fields(brush,rect,("ground_um",))["ground_um"]
                factor = doc["canvas"]["ground_map"]["paint_unit_um"]
                for layer in range(1,7):
                    if layer>1:
                        brush.apply(dict(op="wait",seconds=13*doc["open_seconds"]))
                    brush.apply(load)
                    brush.apply(stroke)
                    maps = crop_fields(brush,rect,("amount","free_surface_um"))
                    top = maps["free_surface_um"]
                    _,error = check_ledger(brush)
                    rows.append(dict(grid=grid,variant=label,coat=layer,mean_paint_um=float(maps["amount"].mean()*factor),
                                     span_um=float(np.percentile(top,95)-np.percentile(top,5)),
                                     horizontal_bands=bands(ground,top,50./mult),ledger_error=error))
                print(grid,label,[(round(row["mean_paint_um"],1),round(row["span_um"],1))
                                  for row in rows[-6:]],flush=True)
    return rows


def wet(output):
    results = {}
    doc,start = wet_document()
    for grid,step in SAMPLES:
        crop = tuple(v*grid//4 for v in (10,21,584,260))
        key = f"{grid}/{step:g}"
        results[key] = trials.compare(regrid(doc,grid),start,crop,step,output/f"wet-{grid}-{step:g}.png",
                                       ORDER_ARMS[:3],configure=configure,read_stroke=read_stroke,compare_pixels=True)
    return results


def painting(output):
    path = FIXTURES/"thaw-ii-shoreline.json.gz"
    doc = read_study(path)
    setup(doc)
    load,start = 30,31
    doc["actions"] = doc["actions"][:start+3]
    assert doc["actions"][load]["op"]=="load" and doc["actions"][load]["brush"]=="flat"
    assert all(a["op"]=="stroke" and a["brush"]=="flat" for a in doc["actions"][start:])
    doc["actions"][load]["tracer"] = 1.

    def shaded(brush, action, crop, step, scale, tape):
        row,_ = read_stroke(brush,action,crop,step,scale,tape)
        w,h,raw = brush.pixels(crop,light=RAKING)
        row["raking_sha256"] = sha256(raw).hexdigest()
        return row,np.frombuffer(raw,np.uint8).reshape(h,w,3)
    rows = {f"{step:g}":trials.compare(doc,start,(520,208,262,131),step,output/f"thaw-{step:g}.png",
                                       ORDER_ARMS[:3],configure=configure,read_stroke=shaded,compare_pixels=True)
            for step in (1.,.5)}
    return dict(rows=rows,light=RAKING,source_sha256=sha256(path.read_bytes()).hexdigest(),
                actions=list(range(start,start+3)))


def fill_snapshot_replay():
    """Check the saved option against the original whole-grid snapshot."""
    source = json.loads((ROOT/"studies/artist-flat.json").read_bytes())
    leveling = source["leveling"]
    setup(source)
    prepared = geometry(source,"prepared")
    cases = {}
    for support in ("smooth","prepared"):
        base = geometry(source,support)
        for phase in ("loaded","light","wet","set"):
            cases[f"{support} {phase}"] = (case_study(base,phase),1.)
    crossing,_ = wet_document()
    for grid,step in SAMPLES:
        cases[f"wet crossing and prints {grid}/{step:g}"] = (regrid(crossing,grid),step)
    resting = dict(case_study(prepared,"wet"),leveling=leveling)
    turn = dict(op="stroke",points=[[0,178,104,0,90],[50,167,99,.64,90],[140,137,91,.57,30],
                                   [180,135,92,0,20],[240,246,104,.59,92],[310,264,104,0,88]])
    turn_study = case_study(prepared,"wet")
    turn_study["actions"].extend([turn,dict(turn,points=[[0,244,96,0,70],[160,16,74,.6,70]])])
    cases["interrupted turn and two returns"] = (turn_study,.5)
    resting["actions"][-1] = turn
    cases["resting flow during a gesture"] = (resting,1.)

    def replay(doc,step,dense):
        if not dense:
            canvas = dict(doc["canvas"],ground_map=dict(doc["canvas"]["ground_map"],tip_transfer="fill_relief"))
            doc = dict(doc,canvas=canvas)
        revisions = []
        with Engine(doc) as brush:
            brush.record_layers()
            brush.tracer_in_use = True
            configure(brush,step,2 if dense else 0)
            for action in doc["actions"]:
                brush.apply(action)
                if action["op"] != "stroke":
                    continue
                check_ledger(brush)
                fields = ("amount","mobile","tracer","free_surface_um")
                revisions.append(dict(image=sha256(brush.pixels()[2]).hexdigest(),
                    fields={name:sha256(brush.surface(name)).hexdigest() for name in fields},
                    layers={name:sha256(values).hexdigest() for name,values in brush.layers().items()},
                    hair=sha256(brush.hair_states("flat")).hexdigest(),stats=brush.stats()))
        return revisions

    rows = {}
    for label,(doc,step) in cases.items():
        dense,tiles = (replay(doc,step,using_dense) for using_dense in (True,False))
        assert dense == tiles, label
        if "leveling" in doc:
            state = tiles[-1]["stats"]["leveling"]
            assert state["steps"]>0 and state["volume_across_faces"]>0
        rows[label] = dict(strokes=len(tiles),last_image_sha256=tiles[-1]["image"],
                           exact_material_fields=True,exact_layer_order=True,exact_brush=True,
                           exact_decoded_pixels=True,exact_ledgers=True)
        print(label,len(tiles),flush=True)
    return rows


def registered_prediction():
    from capture_pair import measure as register

    source = json.loads((ROOT/"studies/artist-flat.json").read_bytes())
    capillary = source["leveling"]
    setup(source)
    rows = {}
    x,y,width,height = BODY
    for support in ("smooth","prepared"):
        study = geometry(source,support)
        w,h = study["canvas"]["width"],study["canvas"]["height"]
        coupon = np.zeros((h,w),bool)
        witness = np.zeros_like(coupon)
        coupon[y:y+height,x:x+width] = True
        witness[:10,:12] = True
        marks = np.array([[0,0],[w-1,0],[0,h-1],[w-1,h-1]],float)
        for tip_transfer in ("local_relief","fill_relief"):
            doc = dict(case_study(study,"loaded"),leveling=capillary)
            doc["canvas"]["ground_map"]["tip_transfer"] = tip_transfer
            states = {}
            with Engine(doc) as brush:
                for action in doc["actions"]:
                    brush.apply(action)
                ground = np.asarray(brush.surface("ground_um")).reshape(h,w)
                for phase,seconds in (("release",0.),("after_rest",3.)):
                    if seconds:
                        brush.apply(dict(op="wait",seconds=seconds))
                    surface = np.asarray(brush.surface("free_surface_um")).reshape(h,w)
                    assert np.array_equal(surface[witness],ground[witness])
                    arrays = dict(ground_um=ground,painted_um=surface,coupon=coupon,stationary_reference=witness,
                                  painted_fiducials_xy=marks,ground_fiducials_xy=marks)
                    meta = dict(sample_id=f"predicted {support} {tip_transfer}",brush_id="artist-flat",
                        paint_lot="modeled fixture paint",support_id=support,phase=phase,elapsed_since_release_s=seconds,
                        painted_pitch_xy_mm=[.05,.05],
                        ground_texture=dict(crop_xywh_px=list(BODY),bands_mm=[[.15,.5],[.5,1.4]]))
                    report,_,_ = register(arrays,meta)
                    assert report["full_coupon"] and report["reference_rms_um"]<1e-6
                    stats = brush.stats()
                    states[phase] = dict(summary=report,total_canvas_paint=stats["on_paper"],leveling=stats["leveling"])
                first,last = states["release"],states["after_rest"]
                assert last["leveling"]["steps"]>first["leveling"]["steps"]
                assert abs(last["total_canvas_paint"]-first["total_canvas_paint"])<.0001
            rows[f"{support}/{tip_transfer}"] = states
    return dict(modeled=True,leveling=capillary,results=rows)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case",choices=("coupons","order","stack","wet","painting","snapshot","registered"))
    parser.add_argument("output",type=Path)
    parser.add_argument("--profile",type=Path)
    args = parser.parse_args()
    if args.case in ("coupons","order","stack") and args.profile is None:
        parser.error("--profile needs the extracted OCT line profiles")
    args.output.mkdir(parents=True,exist_ok=True)
    if args.case=="registered":
        save(args.output/"registered-predictions.json",dict(kernel=NATIVE_ID,**registered_prediction()))
        return
    if args.case=="wet":
        doc,start=wet_document()
        expected=stock_revisions(doc,start)
    with instrument():
        if args.case=="wet":
            assert stock_revisions(doc,start)==expected
            rows=wet(args.output)
        elif args.case=="painting":
            rows=painting(args.output)
        elif args.case=="order":
            rows=order_check(json.loads(args.profile.read_bytes()))
        elif args.case=="stack":
            rows=stack(json.loads(args.profile.read_bytes()))
        elif args.case=="snapshot":
            rows=fill_snapshot_replay()
        else:
            coupons(args.output,json.loads(args.profile.read_bytes()))
            return
    save(args.output/f"{args.case}.json",dict(kernel=NATIVE_ID,results=rows))


if __name__=="__main__":
    main()
