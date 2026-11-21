"""Compare donor distribution on the two landings even when their total amounts agree."""
import argparse
import numpy as np
from series import ROOT, GROUND, coupons, engine, save, settings
import json

E=ROOT/"evidence"


def measure(scale,geometry):
    curved=geometry=="graph"
    coupons.SETTINGS=settings(geometry,"faces" if curved else "peak")
    with np.load(GROUND/"evidence/cotton-grounds.npz") as src:
        bed=coupons.atlas(src["plain_relief_um"],3)
    # The direct wet case in coupons.two_landings. Verify every checkpoint against the saved run.
    actions=[coupons.load(.8),coupons.stroke([[0,35,11,.64,90],[530,35,64,.64,90]]),
             dict(op="wipe",brush="flat"),coupons.pull(6,67,pressure=.36),coupons.pull(84,137,pressure=.36),
             coupons.pull(159,212,pressure=.36)]
    doc=coupons.document(bed,"three adjoining cotton coupons",scale,actions,width=225)
    source=E/"graph-faces" if curved else GROUND/"evidence/runs"
    controls=json.loads((source/f"landings-{scale}x.json").read_text())["cases"]["wet"]
    step=0
    with engine.Engine(doc) as brush:
        for action in doc["actions"]:
            brush.apply(action)
            if action["op"]!="stroke": continue
            donor=coupons.plane(brush,"tracer")
            first=donor[:,75*scale:150*scale].sum()/scale**2
            second=donor[:,150*scale:].sum()/scale**2
            assert first==controls[step]["first_landing"] and second==controls[step]["second_landing"]
            step+=1
    assert step==len(controls)
    np.savez_compressed(E/f"donor-{geometry}-{scale}x.npz",
        first=donor[:,75*scale:150*scale].astype("<f4"),second=donor[:,150*scale:].astype("<f4"))


def compare(a,b,cell_mm):
    # Total variation after giving each footprint unit mass is the fraction that
    # must change cells to reproduce the other spatial distribution.
    wa,wb=a/a.sum(),b/b.sum()
    def widths(field):
        percent=[]
        for axis in (0,1):
            prob=field.sum(axis=axis)
            bounds=np.interp([.05,.95],np.r_[0,np.cumsum(prob)],np.arange(len(prob)+1)*cell_mm)
            percent.append(float(bounds[1]-bounds[0]))
        return percent
    return dict(mass_change_fraction=float(b.sum()/a.sum()-1),
                shape_total_variation=float(.5*abs(wa-wb).sum()),
                central90_length_width_mm=[widths(wa),widths(wb)])


def summarize():
    result={}
    for which in ("first","second"):
        fields={}
        for scale in (1,2,4):
            for geom in ("small","graph"):
                with np.load(E/f"donor-{geom}-{scale}x.npz") as f:
                    fields[geom,scale]=f[which].astype(float)
        def down(field, factor):
            h,w=field.shape
            return field.reshape(h//factor,factor,w//factor,factor).mean(axis=(1,3))
        settings_change={str(s):compare(fields["small",s],fields["graph",s],.2/s) for s in (1,2,4)}
        coarse={str(s):compare(down(fields["small",s],s),down(fields["graph",s],s),.2) for s in (1,2,4)}
        resolution={f"{g}-{s}x-vs-4x":compare(fields[g,s],down(fields[g,4],4//s),.2/s)
                    for g in ("small","graph") for s in (1,2)}
        result[which]=dict(curvature_and_clock_at_native_pitch=settings_change,
            curvature_and_clock_at_200um=coarse,grid_comparison_at_coarser_pitch=resolution)
    save(E/"pickup-shape.json",dict(kernel=engine.NATIVE_ID,case="wet stripe, crossing and two landings",landings=result))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale",type=int,choices=(1,2,4))
    parser.add_argument("--geometry",choices=("small","graph"))
    args=parser.parse_args()
    if args.scale and args.geometry: measure(args.scale,args.geometry)
    elif args.scale is None and args.geometry is None: summarize()
    else: parser.error("use --scale and --geometry together")
