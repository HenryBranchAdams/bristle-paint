"""Check lateral routing against unequal flooded channels and inspect both blue prints."""
import ctypes
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw

from live_squeeze import run as crossing
from pressure_layers import OUT, NATIVE_ID, kernel, save


def channel_splits(lib):
    lib.trial_channel_split.argtypes=[ctypes.c_int,ctypes.c_double,ctypes.c_double,ctypes.POINTER(ctypes.c_double)]
    lib.trial_channel_split.restype=None
    rows=[]
    for left,right in ((2,2),(2,3),(2,4),(4,2)):
        for arm in (4,12,24):
            out=(ctypes.c_double*4)()
            lib.trial_channel_split(arm,left,right,out)
            assert sum(map(abs,out[2:]))<1e-7 and abs(out[0]+out[1]-.0625)<5e-6
            # Sum half-cell resistances at the common piston and at the
            # outlet. Each outlet is extended by half a cell at its arm height.
            center=(left+right)*.5
            resist=[.5/center**3+(arm+.5)/h**3 for h in (left,right)]
            rows.append(dict(cells_per_arm=arm,left_gap=left,right_gap=right,piston_gap=center,
                expelled_left=out[0],expelled_right=out[1],right_share=out[1]/(out[0]+out[1]),
                no_slip_right_share=resist[0]/sum(resist)))
    return rows


def plate(views):
    s=4
    image=Image.new("RGB",(840,530),"white")
    draw=ImageDraw.Draw(image)
    draw.text((12,10),"Wet crossing and two receiver prints  |  50 um sampling  |  same gesture and starting donor",fill="black")
    for col,(label,x0) in enumerate((("Crossing",0),("First print",100*s),("Second print",200*s))):
        x=140+col*229
        draw.text((x,43),label,fill="black")
        max_tag=np.maximum(*(v[1][:,x0:x0+75*s] for v in views))
        labels=np.nonzero(max_tag>max_tag.max()*.001)
        y0=max(0,labels[0].min()-6); y1=min(max_tag.shape[0],labels[0].max()+7)
        a=max(0,labels[1].min()-6); b=min(75*s,labels[1].max()+7)
        # Include visible untagged paint in the registered RGB view too.
        crop=(x0+a,y0,x0+b,y1)
        tags=[v[1][y0:y1,x0+a:x0+b] for v in views]
        pooled=np.maximum(*tags)
        vmax=float(np.quantile(pooled[pooled>max_tag.max()*.001],.98))
        draw.text((x,63),f"Map ceiling {vmax:.1f} ug/mm2",fill="#474747")
        for row,((rgb,_,origin),tag) in enumerate(zip(views,tags)):
            y=94+row*211
            for i,im in enumerate((rgb.crop(crop),Image.fromarray(np.uint8(
                    250-np.clip(tag/vmax,0,1)[...,None]*np.array([221.,179.,110.]))))):
                im.thumbnail((212,90),Image.Resampling.LANCZOS)
                image.paste(im,(x,y+i*101))
            if col==0:
                draw.text((12,y+14),origin,fill="black")
                draw.text((12,y+115),"Blue donor mass",fill="#284b78")
    image.save(OUT/"Receiver-prints.png")


def main():
    # Observe gross internal face flow separately from pickup and release.
    changes=[("    void pressure_layers(", "    static inline double path_stats[5]={};\n    void pressure_layers("),
             ("            for (size_t k=0;k<drawn.size();++k) drawn[k].add_fraction(received[k],through);",
              """            path_stats[0]+=demand*cell_area;
            path_stats[1]+=through*available*cell_area;
            if (std::isfinite(f.gap[i])) path_stats[2]+=demand*cell_area;
            if (f.wet[i]>0 && demand>f.wet[i]) path_stats[3]+=demand*cell_area;
            if (local>0) path_stats[4]+=local*cell_area;
            for (size_t k=0;k<drawn.size();++k) drawn[k].add_fraction(received[k],through);""")]
    source=Path(__file__).with_name("layered_flow.cpp").read_text()+'''
extern "C" void trial_path_stats(double *out,int reset) {
    for (int k=0;k<5;++k) {out[k]=Engine::path_stats[k]; if (reset) Engine::path_stats[k]=0.;}
}'''
    views=[]
    audits=[]
    with kernel(source,substitutions=changes) as lib:
        rows=channel_splits(lib)
        lib.trial_path_stats.argtypes=[ctypes.POINTER(ctypes.c_double),ctypes.c_int]
        lib.trial_path_stats.restype=None
        def stats(reset=0):
            out=(ctypes.c_double*5)()
            lib.trial_path_stats(out,reset)
            return list(out)
        for mode,label in (("layered-slide","Previous squeeze"),("layered-flow","Local layer flow")):
            for s in ((4,) if mode=="layered-slide" else (1,2,4)):
                stats(1)
                def crossed(b):
                    demand,transit,under,large,local=stats()
                    if demand:
                        audits.append(dict(scale=s,internal_demand_native=demand,drawn_from_local=local,
                            arriving_paint_routed_on=transit,fraction_under_tip=under/demand,
                            fraction_demand_above_original_column=large/demand))
                def printed(b,blue,factor):
                    if s==4:
                        w,h,p=b.pixels()
                        views.append((Image.frombytes("RGB",(w,h),p),blue*factor/(.2/s)**2,label))
                crossing(s,"deep",.25,margins=True,routing=mode,print_gap=25,after_crossing=crossed,after_prints=printed)
    plate(views)
    save(OUT/"paths.json",dict(kernel=NATIVE_ID,channel_splits=rows,live_crossings=audits))


if __name__=="__main__":
    main()
