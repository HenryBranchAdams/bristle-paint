"""Add a finite resistance at bare outlets in both pressure solve and routing."""
import argparse
import ctypes as ct
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from blue_lanes import chroma
from coat_pulses import FINE
from curved_contact import ARMS, CASES, curved_path, prepared_fixture, transverse_grid
from engine import SOURCE
from flick_loading import stocks
from pressure_dry_lanes import ABI, ROUTE_HOOKS, SAMPLINGS, bind, capture
from track_reference import regions
from wet_tile import Engine, NATIVE_ID
from wetting_front import instrument

MODES = (0., 50., 200.)
TRIAL_ABI = '''
extern "C" void trial_dry_resistance(Engine *e, double factor) {
    e->rim_field.bare_conductance = factor;
}
'''
TRIAL_HOOKS = [
    ("field.dry_edge[k]=wet<=0 && current_patch.at(x,y)==0;", """field.dry_edge[k]=wet<=0 && current_patch.at(x,y)==0;
            field.bare_edge[k]=field.dry_edge[k] && RidgeFlow::height(canvas[size_t(y)*w+x])==0.;"""),
]
HEADER_EDITS = [
    ("    double energy_cutoff=1e-16;", """    double energy_cutoff=1e-16;
    std::vector<uint8_t> bare_edge;
    double bare_conductance = 1.;
    double entry(int j) const {
        return bare_edge[j] ? bare_conductance : 1.;
    }"""),
    ("        dry_edge.resize(cells);", "        dry_edge.resize(cells);\n        bare_edge.assign(cells, 0);"),
    ("                inverse_diagonal[j]=1./diagonal;", """                if (bare_conductance < 1.)
                    neighbors(i,[&](int k){ diagonal -= 1. - entry(k); });
                inverse_diagonal[j]=1./diagonal;"""),
    ("total+=std::max(0.,p-pressure[j]);", "total+=std::max(0.,p-pressure[j])*entry(j);"),
    ("send(i,j,(p-pressure[j])/total);", "send(i,j,(p-pressure[j])*entry(j)/total);"),
]


def overrides():
    header = SOURCE.parent / "pressure_rim.hpp"
    source = header.read_text()
    for before,after in HEADER_EDITS:
        assert source.count(before) == 1, before
        source = source.replace(before, after)
    return {header.name:source}


def assess(data, baseline, action, path, headings, brush_width, paint, scale):
    clip = (0, 0, data["pixels"].shape[1], data["pixels"].shape[0])
    stations, valid, sample = transverse_grid(action,path,headings,brush_width,clip)
    blank = chroma(data["blank"])
    strength = sample((chroma(data["pixels"]) - blank) / (chroma(paint) - blank))
    if scale is None:
        focus = strength[(stations >= 2.1*brush_width) & (stations <= 8*brush_width)]
        scale = float(np.quantile(focus,.95))
    rows = []
    for record in baseline["rows"]:
        y,x = np.array(record["yx"]).T
        trace = data["trace"][y,x]
        depth = data["depth_um"][y,x]
        rows.append(dict(hair=record["hair"], sites=len(x), bare=int((depth==0).sum()),
                         mean_um=float(depth.mean()), pressure_first=int((trace[:,0]==2).sum()),
                         first_film_um=float(np.median(trace[:,2]))))
    route = data["trace"][:,:,0]
    full = dict(pressure_first=int((route==2).sum()), direct_first=int((route==1).sum()),
                pressure_first_depth_um=float(data["depth_um"][route==2].sum(dtype=float)))
    return dict(tubes=rows, full=full, contrast=regions(strength/scale,valid,stations,path[-1],brush_width),
                stats=data["state"]["stats"], rgb_sha256=data["state"]["rgb"]), scale


def make_plate(images,path):
    height= max(im.height for _,_,im in images)+18
    width=max(im.width for _,_,im in images)
    page=Image.new("RGB",(width, height*len(images)),"#faf5eb")
    pen=ImageDraw.Draw(page)
    for i,(case,mode,image) in enumerate(images):
        y=height*i
        label="Stock" if mode==0 else f"{mode:g} µm additional resistance length"
        pen.text((4,y+2),case+" · "+label,fill="#24231f")
        page.paste(image,(0,y+16))
    page.save(path)


def run(out, stock):
    out.mkdir(parents=True,exist_ok=True)
    baseline=json.loads(stock.read_text())['results']
    report={}
    for sampling in SAMPLINGS:
        fine=sampling=='25um'
        substitutions=[*ROUTE_HOOKS,*TRIAL_HOOKS,*(FINE if sampling=='half-movement' else [])]
        with instrument(ABI+TRIAL_ABI,substitutions,header_overrides=overrides()) as lib:
            bind(lib)
            lib.trial_dry_resistance.argtypes=[ct.c_void_p,ct.c_double]
            lib.trial_dry_resistance.restype=None
            doc,paint=prepared_fixture('prepared',fine)
            load,path=doc['actions'][:2]
            pitch=25 if fine else 50
            width=doc['brushes']['flat']
            with Engine(doc) as brush:
                brush.apply(dict(load,amount=.36))
                target=stocks(brush).sum()
            report[sampling]={}
            images=[]
            for (case, pressure),lean in zip(CASES,(.82,-.82),strict=True):
                action,arc,headings=curved_path(path,width,pressure,ARMS[2],lean)
                report[sampling][case]={}
                scale=None
                for mode in MODES:
                    def select(brush):
                        lib.trial_dry_resistance(brush.handle,1/(1+mode/pitch))
                    d=capture(doc,load,case,target,action,arc,paint,select)
                    if mode==0:
                        assert d['state']==baseline[sampling][case]['state']
                    row,scale=assess(d,baseline[sampling][case],action,arc,headings,width,paint,scale)
                    report[sampling][case][str(mode)]=row
                    if sampling=='50um': images.append((case, mode, Image.fromarray(d['pixels'])))
                    print(sampling,case,mode,row['full']['pressure_first'],flush=True)
            if images: make_plate(images,out/'resistance.png')
    (out/'resistance.json').write_text(json.dumps(dict(kernel=NATIVE_ID, resistance_um=MODES, cases=report),indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--stock',type=Path,required=True)
    args=parser.parse_args()
    run(args.output,args.stock)
