"""How much of a narrow color streak survives a shear gesture and its reversal?"""
import ctypes
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw

from layered_slide import OUT, NATIVE_ID, kernel, save


def exact(edges,lo,hi):
    # Integrate the initial box of width 0.4 mm over all streamline offsets.
    if hi==lo:
        return np.diff(np.clip(edges-lo+.2,0,.4))/np.diff(edges)
    def ramp(x):
        return .5*(np.maximum(x-lo,0)**2-np.maximum(x-hi,0)**2)/(hi-lo)
    return np.clip(np.diff(ramp(edges+.2)-ramp(edges-.2))/np.diff(edges),0,1)


def slab_profiles(scale,upper,bands,limited):
    # Independent scalar audit of vertical averaging and lateral diffusion.
    # Constant thickness clean inlet, positive velocity followed by its mirror.
    pitch=.2/scale
    x=(np.arange(48*scale)+.5-24*scale)*pitch
    q=np.tile((np.abs(x)<.2).astype(float),(bands,1))
    lo,hi=(.4,1.) if upper else (0.,.4)
    speeds=lo+(np.arange(bands)+.5)*(hi-lo)/bands
    pieces=int(np.ceil(.3*scale/.25))
    fraction=speeds[:,None]*.3*scale/pieces
    def advance():
        for _ in range(24*pieces):
            slope=np.zeros_like(q)
            if limited:
                left=q[:,1:-1]-q[:,:-2]
                right=q[:,2:]-q[:,1:-1]
                slope[:,1:-1]=np.where(left*right>0,np.sign(left)*np.minimum(abs(left),abs(right)),0)
            flux=fraction*(q+.5*(1-fraction)*slope)
            q[:]+=np.pad(flux[:,:-1],((0,0),(1,0)))-flux
        assert q.min()>-1e-12 and q.max()<1+1e-12
        assert np.max(np.abs(q.sum(axis=1)*pitch-.4))<1e-8
    advance()
    forward=q.mean(axis=0)
    q=q[:,::-1].copy()
    advance()
    return forward,q[:,::-1].mean(axis=0)


def main():
    rows=[]
    fields={}
    with kernel(Path(__file__).with_name("layered_flow.cpp").read_text()) as lib:
        lib.trial_shear_ribbon.argtypes=[ctypes.c_int]*4+[ctypes.POINTER(ctypes.c_double)]
        lib.trial_shear_ribbon.restype=None
        for scale in (1,2,4,8):
            pitch=.2/scale
            edges=(np.arange(48*scale+1)-24*scale)*pitch
            centers=(edges[:-1]+edges[1:])/2
            for upper in (0,1):
                for reverse in (0,1):
                    values=(ctypes.c_double*(48*scale))()
                    lib.trial_shear_ribbon(scale,upper,reverse,1,values)
                    measured=np.asarray(values)
                    lo,hi=((.576,1.44) if upper else (0,.576)) if not reverse else (0.,0.)
                    reference=exact(edges,lo,hi)
                    total=measured.sum()*pitch
                    assert abs(measured@centers*pitch/total-(lo+hi)/2)<2e-5
                    assert abs(total-.4)<2e-5 and abs(reference.sum()*pitch-.4)<1e-9
                    fields[scale,upper,reverse]=(centers,reference,measured.copy())
                    rows.append(dict(scale=scale,pitch_um=1000*pitch,upper=bool(upper),reversed_path=bool(reverse),
                        centroid_mm=float(measured@centers*pitch/total),expected_centroid_mm=(lo+hi)/2,
                        peak_concentration=float(measured.max()),reference_peak=float(reference.max()),
                        fraction_outside_reference=float(measured[reference<1e-9].sum()*pitch/total),
                        relative_l1=float(np.abs(measured-reference).sum()*pitch/.4),amount_error_mm=total-.4))
    alternatives=[]
    limited_fields={}
    for scale in (1,2,4,8):
        pitch=.2/scale
        for upper in (0,1):
            for bands in (1,4,8):
                for limited in (False,True):
                    for reverse,field in enumerate(slab_profiles(scale,upper,bands,limited)):
                        _,ref,native=fields[scale,upper,reverse]
                        if scale==8 and bands==4 and limited:
                            limited_fields[upper,reverse]=field
                        if bands==1 and not limited:
                            assert np.max(abs(field-native))<1e-5
                        alternatives.append(dict(scale=scale,upper=bool(upper),reverse=bool(reverse),bands=bands,
                            reconstruction="minmod" if limited else "upwind",
                            relative_l1=float(abs(field-ref).sum()*pitch/.4),
                            peak=float(field.max()),outside_fraction=float(field[ref<1e-9].sum()*pitch/.4)))
    image=Image.new("RGB",(720,638),"white")
    pen=ImageDraw.Draw(image)
    pen.text((14,9),"Tagged 0.4 mm ribbon between parallel plates  |  1.44 mm wall travel",fill="black")
    for j,(upper,reverse) in enumerate(((0,0),(1,0),(0,1),(1,1))):
        y=64+j*143
        pen.text((14,y-27),("Upper" if upper else "Lower")+" pigment / "+("out and back" if reverse else "forward"),fill="black")
        for idx,(label,values) in enumerate((("Ideal shear",fields[8,upper,reverse][1]),("Engine, 25 um",fields[8,upper,reverse][2]),
                                             ("4-band trial, 25 um",limited_fields[upper,reverse]))):
            pen.text((14,y+idx*28),label,fill="black")
            for x,v in zip(fields[8,upper,reverse][0],values):
                if -.8125<x<1.9875:
                    px=round(154+(x+.8-.0125)*194)
                    color=tuple(int(round(a+(b-a)*v)) for a,b in zip((246,242,231),(30,62,141)))
                    pen.rectangle((px,y+idx*28,px+5,y+idx*28+19),fill=color)
        pen.text((145,y+83),"-0.8 mm",fill="#606060")
        pen.text((303,y+83),"0",fill="#606060")
        pen.text((490,y+83),"1 mm",fill="#606060")
    OUT.mkdir(exist_ok=True,parents=True)
    image.save(OUT/"Shear-ribbon.png")
    save(OUT/"ribbon.json",dict(kernel=NATIVE_ID,wall_travel_mm=1.44,initial_width_mm=.4,rows=rows,independent_transport=alternatives))


if __name__=="__main__":
    main()
