"""Test whether a wet ridge should reinforce transfer through dry tooth."""
import argparse
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

import backings
import contact_audit as audit
import coated_refill as trials
from engine import Engine
import prepared_ground
from relief_displacement import kernel
from rework_trials import NATIVE_ID, ROOT, save
from shoreline_contact import read_study
from tip_to_coat import setup

ARMS = (("Oil-fast", 0), ("Earlier film relief", 1), ("Firm relief", 2))
ORIGINAL = "                const float tip_tooth = tip_relief_span > 0 ? local_tip_tooth(c) : exposed_tooth;"
HOOKS = [
    ("    float local_tip_tooth(const Cell &c) const {", """    int direct_tooth_mode=0;
    double relief_for_tooth(const Cell &c,float t) const {
        if (direct_tooth_mode==2) return firm_surface_um(c,t);
        return c.contact==stroke_number
            ? free_surface_um(c)-paint_unit_um*RidgeFlow::upper(c)
            : free_surface_um(c);
    }
    float earlier_tip_tooth(const Cell &c,float t) const {
        const size_t i=size_t(&c-canvas.data());
        const int x=int(i%w), y=int(i/w);
        const int dx=std::min({tip_relief_span,x,w-1-x});
        const size_t dy=size_t(std::min({tip_relief_span,y,h-1-y}))*w;
        const double neighbors=relief_for_tooth(canvas[i-dx],t)+relief_for_tooth(canvas[i+dx],t)+
                               relief_for_tooth(canvas[i-dy],t)+relief_for_tooth(canvas[i+dy],t);
        const double relief=(relief_for_tooth(c,t)-neighbors*.25)/180.;
        const double existing=paint_unit_um*(double(c.bound)+RidgeFlow::lower(c)+RidgeFlow::undercoat(c));
        return unit(float(.5+relief+.16*existing/(20.+existing)));
    }
    float local_tip_tooth(const Cell &c) const {"""),
    (ORIGINAL, """                const float ordinary_tooth = tip_relief_span > 0 ? local_tip_tooth(c) : exposed_tooth;
                const float tip_tooth = direct_tooth_mode && tip_relief_span>0 ? earlier_tip_tooth(c,t) : ordinary_tooth;"""),
    ("                float release_tooth = relative_release ? tip_tooth : exposed_tooth;",
     "                float release_tooth = relative_release ? ordinary_tooth : exposed_tooth;"),
]
ABI = """extern "C" void bp_trial_direct_tooth(Engine *e,int mode) {e->direct_tooth_mode=mode;}"""


@contextmanager
def instrument():
    with kernel(audit.ABI + ABI, [*audit.HOOKS, *HOOKS]) as lib:
        audit.bind(lib)
        lib.bp_trial_direct_tooth.argtypes = [ct.c_void_p,ct.c_int]
        lib.bp_trial_direct_tooth.restype = None
        yield


def arm(brush, step, mode):
    brush.lib.bp_audit_contact_step(brush.handle,step)
    brush.lib.bp_trial_direct_tooth(brush.handle,mode)


def painted(output):
    source = ROOT / "outputs/paint-physics/evidence/coated-refill/The Last Light on the Sound.study.json.gz"
    doc = read_study(source)
    setup(doc)
    # Three later broad water marks from the same dark load.
    prefix = 86
    doc["actions"] = doc["actions"][:prefix+3]
    doc["actions"][79]["tracer"] = 1
    crop = (80, 187, 520, 112)
    results = {}
    for step in (1.,.5):
        results[f"{step:g}"] = trials.compare(doc,prefix,crop,step,output/f"painting-{step:g}.png",
                                              ARMS,configure=arm,compare_pixels=True)
    save(output/"painting.json",dict(kernel=NATIVE_ID,fixture=source.name,
                                    fixture_sha256=sha256(source.read_bytes()).hexdigest(),
                                    prefix=prefix,tagged_load_revision=80,crop=crop,results=results))


def surfaces(output, detail=False):
    from measured_surface import CASES, ji_patches, pack

    source = read_study(ROOT/"studies/artist-flat.json")
    setup(source)
    smooth, primer = (prepared_ground.geometry(source,name) for name in ("smooth","prepared"))
    with TemporaryDirectory(dir=output) as folder:
        scratch = Path(folder)
        starter = scratch/"starter.json"
        save(starter,smooth)
        supports = [("smooth", smooth, {}), ("prepared proxy", primer, {})]
        for name, raster, pitch, provenance in ji_patches():
            packed, config = pack(starter,smooth,raster,name,pitch,scratch)
            supports.append((name, packed, dict(**provenance,**config)))

        if detail:
            supports = supports[-1:]
        grids = (8,) if detail else (4,8)
        cases = ("light",) if detail else CASES
        report = []
        for support, doc, provenance in supports:
            for grid in grids:
                for case in cases:
                    actions = prepared_ground.case_study(doc,case)["actions"]
                    rows, frames = {}, []
                    for label, mode in (ARMS[0],ARMS[2]):
                        def configured(config):
                            brush = Engine(config)
                            step = brush.apply
                            remaining = len(actions)
                            def apply(action,*args,**kwargs):
                                nonlocal remaining
                                remaining-=1
                                if remaining==0:
                                    arm(brush,1.,mode)
                                return step(action,*args,**kwargs)
                            brush.apply=apply
                            return brush

                        with patch.object(prepared_ground,"Engine",configured),patch.object(backings,"Engine",configured):
                            row, image = prepared_ground.run(doc,support,case,use_source_ground=True,grid=grid)
                        frame = np.asarray(image,dtype=np.int16)
                        if frames:
                            delta=np.abs(frame-frames[0]).max(axis=2)
                            row["pixels_with_five_code_difference"]=int((delta>=5).sum())
                        frames.append(frame)
                        rows[label]=row
                    baseline, trial = rows.values()
                    assert baseline["free_relief_before_um"]==trial["free_relief_before_um"]
                    report.append(dict(support=support,pitch_um=200//grid,case=case,provenance=provenance,readings=rows))
                    if detail:
                        h,w = frames[0].shape[:2]
                        plate = Image.new("RGB",(2*w+24,h+30),"#f8f5ee")
                        title = ImageDraw.Draw(plate)
                        for i,(label,frame) in enumerate(zip(rows,frames,strict=True)):
                            x = 8+i*(w+8)
                            title.text((x,4),label,fill="#242421")
                            plate.paste(Image.fromarray(frame.astype(np.uint8)),(x,22))
                        plate.save(output/"Surface-detail.png")
                print(support, 200//grid, flush=True)
    save(output/"surfaces.json",dict(kernel=NATIVE_ID,results=report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=("clean","wet","painting","surfaces"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--fine", action="store_true")
    parser.add_argument("--detail", action="store_true", help="render the native comparison at the fourth measured surface")
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    samples = trials.SAMPLES if args.fine else trials.SAMPLES[:1]
    with instrument():
        if args.trial=="surfaces":
            surfaces(args.output,args.detail)
        elif args.trial=="painting":
            painted(args.output)
        elif args.trial=="clean":
            trials.clean(args.output,ARMS,samples,configure=arm,refine_wipes=("Even","Wipe left"),prepare=setup)
        else:
            trials.wet(args.output,ARMS,samples,configure=arm,prepare=setup)


if __name__=="__main__":
    main()
