"""Test what a wet cylindrical flank can give up when it slides at grazing contact."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw

from flick_loading import OUT, ROOT, DIGEST, frame, color_text, geometry, loading, assay, contrast, score, widths, save
from relief_displacement import kernel
from flick_tracks import read_tracks


def build():
    subs=[("struct Tables {",Path(__file__).with_suffix(".hpp").read_text()+"""
static int grazing_mode=0;
static double grazing_um_per_unit=200, grazing_pose_step=.72;
static float grazing_tip_step=.78f;
struct Tables {"""),
        ("ceil(sweep / .72)","ceil(sweep / grazing_pose_step)"),
        ("ceil(travel / .78f)","ceil(travel / grazing_tip_step)"),
        ("        float flank_norm =", """        bool grazing=grazing_mode>0 && peel>0 && a.skin.amount>0 && paint_unit_um>0;
        double coat_depth_um=0;
        if (grazing) {
            double length=width*contact_feed.wet_length_widths*(grazing_mode==2 ? .25 : 1.);
            double scale=paint_unit_um/grazing_um_per_unit;
            GrazingCoat film(a.radius,a.skin.amount,length,scale);
            coat_depth_um=film.depth*grazing_um_per_unit;
            // The already external film travels with the hair. Half of the swept
            // segment goes to the surface before correction for a local gap.
            flank_flux=float(std::min(double(a.skin.amount),.5*film.section*travel/scale));
            flank_length=a.radius;
            flank_width=float(film.half_width);
        }
        float flank_norm ="""),
        ("double depth = outside*paint_unit_um/(pi*flank_length*flank_width);",
         "double depth = grazing ? coat_depth_um : outside*paint_unit_um/(pi*flank_length*flank_width);"),
        ("double coat_um = outside * paint_unit_um / (pi * flank_length * flank_width);",
         "double coat_um = grazing ? coat_depth_um : outside * paint_unit_um / (pi * flank_length * flank_width);"),
        ("float mobile_share = unit(1.f - gap / film_head);","float mobile_share = grazing ? 1.f : unit(1.f - gap / film_head);")]
    api=Path(__file__).with_name("grazing_control.cpp").read_text()+"""
extern "C" void lift_settings(int mode,float tip,double pose) {
    grazing_mode=mode; grazing_um_per_unit=200;grazing_pose_step=pose;grazing_tip_step=tip;
}
extern "C" void grazing_settings(int mode,double units,int refine) {
    grazing_mode=mode;grazing_um_per_unit=units;grazing_pose_step=.72/refine;grazing_tip_step=.78f/refine;
}
"""
    return kernel(api,subs)


def controls(lib):
    func=lib.grazing_coupon
    ptr=ct.POINTER(ct.c_double)
    func.argtypes=[ct.c_int,ct.c_int,ct.c_float,ct.c_float,ct.c_float,ct.c_int,ptr]
    rows=[]
    for grid in (2,4,8,16):
        for n in (1,2):
            for gap in (0,.5,1.1):
                for steps in (1,4,16):
                    out=(ct.c_double*4)()
                    func(grid,n,gap,.27,1,steps,out)
                    amount,held,error,initial=out
                    assert abs(error)<2e-5 and abs(amount+held-initial)<2e-5
                    if gap>1: assert amount==0
                    if n==1 and steps==1 and gap==0:
                        # Independent polar-angle quadrature for the circular segment.
                        r=.5
                        outer=np.sqrt(r*r+initial*.2/(np.pi*10))
                        theta=np.arccos(r/outer)
                        q=np.linspace(-theta,theta,2049)
                        section=np.trapezoid((outer**2-(r/np.cos(q))**2)/2,q)
                        np.testing.assert_allclose(amount,.5*section/.2,rtol=.001)
                    rows.append(dict(grid=grid,hairs=n,gap_in_film_depths=gap,steps=steps,
                                     deposited=amount,held=held,error=error))
    save(OUT/"grazing-controls.json",dict(rows=rows))


def main(video):
    assert hashlib.sha256(video.read_bytes()).hexdigest()==DIGEST
    before,after=frame(video,3.5),frame(video,5.4)
    ground=np.median(before[16:100,:35],axis=(0,1))
    pigment=np.median(after[40:61,114:138],axis=(0,1))
    axis=pigment-ground
    ref=contrast(before,after,axis)
    target=score(ref)
    doc0=json.loads((ROOT/"studies/artist-oil.json").read_text())
    rows=[]
    plate=Image.new("RGB",(4*206,2*255),"#f8f6f0")
    draw=ImageDraw.Draw(plate)
    with build() as lib:
        lib.grazing_settings.argtypes=[ct.c_int,ct.c_double,ct.c_int]
        controls(lib)
        for support in ("smooth","prepared"):
            doc=geometry(doc0,support,True)
            doc["canvas"]["paper"]=color_text(ground)
            doc["brushes"]["flat"]=50
            units=1000*doc["canvas"]["ground_map"]["mm_per_unit"]
            for i,charge in enumerate((.2,.86)):
                variants,groups,_=loading(doc,charge,color_text(pigment))
                for placement in ("stock","longest"):
                    actions,plan=variants[placement]
                    states=set()
                    for mode in (0,1,2):
                        for refine in (1,4):
                            lib.grazing_settings(0,units,1)
                            r,im,sig=assay(doc,actions,plan,groups,axis,False,
                                    at_release=lambda:lib.grazing_settings(mode,units,refine),
                                    after_flick=lambda:lib.grazing_settings(0,units,1),reference_peak=target["peak95"])
                            states.add(r["at_529_digest"])
                            rows.append(dict(support=support,charge=charge,placement=placement,mode=mode,
                                      refine=refine,tracks=read_tracks(sig[8:146,45:181],target["peak95"]),
                                      width_error_px=widths(sig,ref,target["peak95"]),**r))
                            if placement=="longest" and support=="smooth" and refine==1:
                                for col,title,pic in ((0,"Oil footage",Image.fromarray(after)),
                                      (mode+1,["Existing flank","Full-width wet length","Quarter-width wet length"][mode],im)):
                                    x,y=col*206+3,i*255+3
                                    draw.text((x,y),title+(f" / {charge:.0%}" if col else ""),fill="black")
                                    plate.paste(pic,(x,y+20))
                                    plate.paste(pic.crop((60,103,132,134)).resize((144,62),Image.Resampling.NEAREST),(x,y+184))
                    assert len(states)==1
    save(OUT/"grazing.json",dict(at_ms=529,assumed_panel_share=.5,rows=rows))
    plate.save(OUT/"Grazing.png")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    main(p.parse_args().video)
