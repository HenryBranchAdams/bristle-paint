"""Isolate the printed square grid with fixed gestures, lighting and paint on thirteen oil donors."""
import argparse
import ctypes
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"evidence"
CASES = ("normal","film_on_hair","filled_bed","unrestricted_tip","paper","inside")


def build(target):
    shutil.copytree(ROOT/"agent",target,ignore=shutil.ignore_patterns("bin","__pycache__"))
    src=target/"src/bristle.cpp"
    code=src.read_text()
    # Temporary switches retain exactly the same contact force, shading, bare
    # ground geometry and deposited color. Only tip discharge is changed.
    hook="                float demand = wanted * shape * contact_grain"
    assert code.count(hook)==1 and code.count("struct Engine {")==1
    code=code.replace("struct Engine {","struct Engine {\n    int diagnostic_tooth = 0;")
    code=code.replace(hook,"""                if (diagnostic_tooth == 1)
                    contact_grain = blend(contact_grain, 1.f, covered_flank * (1.f - skim));
                if (diagnostic_tooth == 2)
                    contact_grain = blend(contact_grain, 1.f, ease(c.pass.amount / .45f) * (1.f - skim));
                if (diagnostic_tooth == 3) contact_grain = 1.f;
"""+hook)
    src.write_text(code+'\nextern "C" void trial_tooth(Engine *e, int mode) { e->diagnostic_tooth=mode; }\n')
    subprocess.run([sys.executable,__file__,"--agent",str(target)],check=True)


def readout(photo,mask):
    # Red-channel contrast isolated from variations broader than a few yarns.
    red=Image.fromarray(photo[:,:,0].astype("uint8"))
    high=(np.asarray(red,dtype=float)-np.asarray(red.filter(ImageFilter.GaussianBlur(3)),dtype=float))/255
    y,x=np.where(mask)
    phases=[2*np.pi*x/5.9,2*np.pi*y/5.2]
    predictors=np.column_stack([fn(phase) for phase in phases for fn in (np.sin,np.cos)])
    predictors -= predictors.mean(axis=0)
    signal=high[mask]
    beta=np.linalg.lstsq(predictors,signal-signal.mean(),rcond=None)[0]
    return dict(mesh_rms=float(np.sqrt(np.mean((predictors@beta)**2))),texture_rms=float(signal.std()),
                pale=float(np.mean(np.asarray(red)[mask]>220)))


def run(agent):
    sys.path.insert(0,str(agent))
    import engine
    from preparation import PLAN_DATA, donor_selection, experiment, study
    assert engine.ROOT==agent.resolve()
    lib=engine.binding()
    lib.trial_tooth.argtypes=[ctypes.c_void_p,ctypes.c_int]
    lib.trial_tooth.restype=None
    fit=experiment.fitted()
    rows=[]
    with experiment.archive() as archive:
        for i in PLAN_DATA["regression_marks"]:
            pair=experiment.Pair(archive,i,fit["source_widths"])
            source=experiment.read(archive,pair.name+"_before.png","RGB",pair.size)
            # Fixed interior mask from the physical donor, independent of every
            # candidate. Shrink four registered pixels to exclude its outline.
            mask=np.asarray(Image.fromarray(pair.back.astype("uint8")*255).filter(ImageFilter.MinFilter(9)))>0
            assert np.count_nonzero(mask)>100
            modes={"oil_scan":readout(source,mask)}
            profile,target=experiment.donor_profile(pair,source,mask_red=False)
            for case in CASES:
                doc=study(pair,fit,2,0 if case=="inside" else donor_selection(),0)
                if case=="paper":
                    doc["canvas"]["support"]="paper"
                with engine.Engine(doc) as b:
                    lib.trial_tooth(b.handle,CASES.index(case) if case not in ("paper","inside") else 0)
                    for a in doc["actions"][:2]:
                        b.apply(a)
                    photo=experiment.registered_frame(b,pair,2)
                    modes[case]=readout(photo,mask)
                    modes[case]["donor_profile_rms"]=float(np.sqrt(np.mean((profile(photo)-target)**2)))
                    depth=experiment.loaded_replay.plane(b,"amount",[experiment.PAD,experiment.PAD,*pair.size],2)
                    modes[case]["empty_in_donor_mask"]=float((depth[mask]==0).mean())
                    stats=b.stats()
                    modes[case]["deposited"]=stats["on_paper"]
                    assert abs(stats["balance_error"])<stats["supplied"]*4e-6
                if i in PLAN_DATA["scale_marks"]:
                    folder=OUT/"weave"
                    folder.mkdir(exist_ok=True)
                    if case=="normal":
                        earlier=np.asarray(Image.open(OUT/f"donor/2x/{i:02d}-donor.png"))
                        np.testing.assert_array_equal(photo,earlier)
                    elif i==14:
                        Image.fromarray(photo.astype("uint8")).save(folder/f"{case}-{i}.png")
                if case=="film_on_hair":
                    with engine.Engine(dict(doc,wet_exchange="coated_contact")) as public:
                        for a in doc["actions"][:2]:
                            public.apply(a)
                        np.testing.assert_array_equal(photo,experiment.registered_frame(public,pair,2))
                        np.testing.assert_array_equal(depth,experiment.loaded_replay.plane(
                            public,"amount",[experiment.PAD,experiment.PAD,*pair.size],2))
            rows.append(dict(mark=i,interior_samples=int(mask.sum()),modes=modes))
    means={k:{m:float(np.mean([r["modes"][k][m] for r in rows])) for m in rows[0]["modes"][k]}
               for k in rows[0]["modes"]}
    experiment.save(OUT/"weave.json",dict(instrumented_kernel=engine.NATIVE_ID,rows=rows,means=means,
        measurement="RMS in normalized red code explained by four phase regressors at the engine's built-in grid periods, 5.9 and 5.2 registered pixels. All samples inside the same eroded photographed donor. A phase-locked signal at those two frequencies does not measure all real canvas texture.",
        modes="Inside uses the previous zero exterior charge. Normal has the 15 percent blue preparation. Film_on_hair lets the wet exterior ease the tooth gate. Filled_bed counts the current stroke's wet deposit instead. Unrestricted_tip bypasses the gate. Paper replaces the whole procedural support. Public coated_contact reproduces the film_on_hair donor pixels and material depth on all marks."))
    print({k:round(v["mesh_rms"],5) for k,v in means.items()},flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent",type=Path)
    args=parser.parse_args()
    if args.agent:
        run(args.agent)
    else:
        with tempfile.TemporaryDirectory() as folder:
            build(Path(folder)/"agent")
