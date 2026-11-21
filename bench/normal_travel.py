"""Compare published width versus normal travel with a level-ground flat-brush sweep."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image
from rework_trials import ROOT, Engine, save
from engine import NATIVE_ID

OUT=ROOT/"outputs/paint-physics/evidence/last-tips"
TRAVEL=(.25,.5,1,2,4,6,8)
SOURCE="https://mdpi-res.com/arts/arts-07-00084/article_deploy/html/images/arts-07-00084-g007.png"


def measured(image, left, right, x_scale, y_scale):
    # Exclude both legends and the adjacent panels. Blue uniquely labels size 12.
    pixels=image[:1160,left:right]
    blue=(pixels[:,:,2]>240)&(pixels[:,:,0]<10)&(pixels[:,:,1]<10)
    blue[:380]=False
    xs=np.flatnonzero(np.any(blue,axis=0))
    # The plotted curve starts at its first visible column. Use the center of
    # the thick line at each sample, with its vertical extent as a reading range.
    rows=[]
    for mm in TRAVEL:
        col=int(round(xs[0]+mm*x_scale))
        ys=np.flatnonzero(blue[:,col])
        rows.append(dict(normal_travel_mm=mm,source_x_px=int(left+col),
                         width_mm=float((1154.-np.median(ys))/y_scale),
                         trace_half_width_mm=float((ys.max()-ys.min())/(2*y_scale))))
    return rows


def replay(fitted=None):
    # 15 mm flat. Set depth gain to 8 mm and preserve the physical free tip
    # heights of the earlier 500 µm brush. Pressures from 0 to 1 now traverse
    # this known distance on a plane. Pin all non-height inputs for every pull.
    base=dict(format="bristle-paint/1",canvas=dict(width=300,height=120,support="primed_canvas",
              ground_map=dict(sample_id="level 60 x 24 mm",width=1,height=1,pitch_mm=[60,24],
              mm_per_unit=.2,full_indent_um=500,paint_unit_um=40,datum_um=0,height_um_f32le="AAAAAA==")),
              brushes=dict(flat=75),seed=845,wet_exchange="coated_contact",footprint="cell_integral",
              brush_feed=dict(wet_length_widths=1.,recharge_seconds=.16))
    if fitted:
        base["brushes"]["flat"] = fitted["width_mm"]/.2
    with Engine(base) as brush:
        geometry=brush.tip_profile("flat")
    base["tip_recession_um"]=dict(flat=[[0.,geometry[0][1]],*geometry,[1.,geometry[-1][1]]])
    base["canvas"]["ground_map"]["full_indent_um"]=8000.
    # Put commanded zero at first solid contact of the longest free tip.
    base["canvas"]["ground_map"]["datum_um"]=-min(height for _,height in geometry)
    if fitted and "knots" in fitted:
        base["tip_recession_um"] = dict(flat=fitted["knots"])
        base["canvas"]["ground_map"]["datum_um"] = 0
    from material_grid import regrid
    base = regrid(base,2)
    rows=[]
    for z in TRAVEL:
        with Engine(base) as brush:
            brush.apply(dict(op="load",color="#1645af",amount=1.,tip_fraction=1.,coat_fraction=.15,tracer=1))
            brush.apply(dict(op="stroke",points=[[0,60,120,z/8,90],[400,460,120,z/8,90]]))
            w,h,raw=brush.pixels()
            red=np.frombuffer(raw,np.uint8).reshape(h,w,3)[:,:,0]
            # Median central stroke span; include blank transects. Fixed analysis
            # thresholds let the reader check the dependence on visible coverage.
            widths={}
            for limit in (128,192,224):
                spans=[]
                for col in red[:,160:360].T:
                    indices=np.flatnonzero(col<limit)
                    spans.append(indices[-1]-indices[0]+1 if len(indices) else 0)
                widths[str(limit)]=float(np.median(spans)*.1)
            rows.append(dict(normal_travel_mm=z,width_at_red_threshold_mm=widths))
    return rows


def calibrate(rows):
    # At a given approach, the simulated tuft spans W*(.56+.51*sqrt(p)).
    # On each flank, assign clearance z to the root reaching half the measured
    # width at that z. The same piecewise-linear envelope applies to all pulls.
    # This fitted shape can include bending, paint spreading and threshold bias.
    anchors = [r for r in rows if r["normal_travel_mm"] in (.25,1,4,8)]
    width = anchors[-1]["width_mm"]/1.07
    flank = [(0.,0.)]
    for r in anchors:
        z = r["normal_travel_mm"]
        normalized = r["width_mm"]/(width*(.56+.51*np.sqrt(z/8)))
        flank.append((min(1.,float(normalized)),1000*z))
    assert np.all(np.diff([v[0] for v in flank])>0)
    flank[-1]=(1.,flank[-1][1])
    knots = [[(1.-u)*.5,h] for u,h in reversed(flank[1:])] + [[(1.+u)*.5,h] for u,h in flank]
    default = replay(dict(width_mm=width))
    fitted = replay(dict(width_mm=width,knots=knots))
    def error(run,depths):
        return float(np.mean([abs(r["width_mm"]-v["width_at_red_threshold_mm"]["192"])
                              for r,v in zip(rows,run) if r["normal_travel_mm"] in depths]))
    reserved=(.5,2,6)
    return dict(width_mm=width,tip_recession_um=knots,training_depths_mm=[r["normal_travel_mm"] for r in anchors],
                reserved_depths_mm=reserved,default_widths=default,fitted_widths=fitted,
                default_reserved_mae_mm=error(default,reserved),fitted_reserved_mae_mm=error(fitted,reserved))


def plot(series,fits):
    from matplotlib import pyplot as plt

    figure,axes=plt.subplots(1,2,figsize=(8.4,3.8),constrained_layout=True)
    for ax,(name,physical),title in zip(axes,series.items(),("Junior 12 · gouache","College 12 · acrylic")):
        fit=fits[name]
        z=[r["normal_travel_mm"] for r in physical]
        for key,label,color in (("default_widths","Original tip heights","#8b8173"),
                                ("fitted_widths","Fitted tip heights","#037a82")):
            ax.plot(z,[r["width_at_red_threshold_mm"]["192"] for r in fit[key]],
                    label=label,color=color,linewidth=2)
        for reserved,marker,label in ((False,"o","Fit observation"),(True,"s","Reserved observation")):
            points=[(r["normal_travel_mm"],r["width_mm"]) for r in physical
                    if (r["normal_travel_mm"] in fit["reserved_depths_mm"])==reserved]
            ax.scatter(*zip(*points),s=31,marker=marker,color="#292525" if reserved else "white",
                       edgecolors="#292525",label=label,zorder=3)
        ax.set(title=title,xlabel="Normal travel from onset (mm)",xlim=(-.1,8.3),ylim=(0,12))
        ax.grid(axis="y",alpha=.16)
        ax.spines[["top","right"]].set_visible(False)
    axes[0].set_ylabel("Painted width (mm)")
    axes[0].legend(frameon=False,fontsize=8)
    figure.savefig(OUT/"Normal-travel.png",dpi=150)
    plt.close(figure)


def main(path):
    image=np.asarray(Image.open(path).convert("RGB"))
    assert image.shape==(1717,2942,3)
    series=dict(junior12_gouache=measured(image,450,1320,54.72,73.0),
                college12_acrylic=measured(image,1950,2800,43.8,54.75))
    simulated=replay()
    fits={name:calibrate(readings) for name,readings in series.items()}
    plot(series,fits)
    save(OUT/"normal-travel.json",dict(kernel=NATIVE_ID,source=SOURCE,
         source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),physical=series,simulated=simulated,
         per_brush_fits=fits))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure",type=Path)
    main(parser.parse_args().figure)
