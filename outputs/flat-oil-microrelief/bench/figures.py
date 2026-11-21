"""Place native measurements, photographed crossings and filmed lifts in shared coordinates."""
import argparse
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

from results import OUT, MODES, contracted, maps, read
from replays import ROOT


def lifts():
    from physical_marks import checked_sources
    sys.path.insert(1,str(ROOT.parent/"pickup-film/bench"))
    from plates import registered_crop
    fixture=ROOT.parent/"bristle-paint-v4"
    base=fixture/"evidence"
    sources=checked_sources(base)
    fig,axes=plt.subplots(2,4,figsize=(13.4,6.5))
    fig.subplots_adjust(left=.055,right=.988,top=.795,bottom=.145,hspace=.35,wspace=.07)
    titles=["Real oil · MoMA","Before · averaged weave","After · measured crests","Bizarro’s digital brush"]
    for row,(speed,name) in enumerate((("slow","wet-crossing-canvas"),("quick","quick-crossing-canvas"))):
        study=read(fixture/"studies"/(name+".json"))
        data=sources if speed=="slow" else sources["quick_crossing"]
        real=data["references"]["filmed_oil"]
        path=np.array(study["actions"][-1]["points"])[:,1:3]
        cases=[(base/real["after"]["file"],"filmed_oil"),(OUT/"physical"/f"lift-{speed}-cell.png","cell"),
               (OUT/"physical"/f"lift-{speed}-source_area.png","source_area"),
               (base/(("" if speed=="slow" else "quick-")+"bizarro.png"),"bizarro")]
        for col,(file,key) in enumerate(cases):
            reports=read(OUT/"physical"/f"lift-{speed}-{key if col in (1,2) else 'cell'}.json")["readings"]
            stats=reports[key if col in (0,3) else "after"]
            g=real if col==0 else data["gesture"]
            x=g["lift_x"]
            if speed=="quick":
                y=g["edge_scan_first_y"]+14*g["nominal_width_px"]/64
            else:
                line=np.array(real["centerline_xy"]) if col==0 else path
                y=np.interp(x,line[:,0],line[:,1])
            p=np.array([x,y],dtype=float)
            if col==0: p-=real["after"]["source_crop_xyxy"][:2]
            with Image.open(file) as img:
                crop=registered_crop(img,p,np.array([1,0]),np.array([0,1]),g["nominal_width_px"],(350,172),(-1.32,.72),-.04)
            ax=axes[row,col];ax.imshow(crop);ax.set_xticks([]);ax.set_yticks([])
            for spine in ax.spines.values():spine.set_visible(False)
            if row==0:ax.set_title(titles[col],loc="left",fontsize=11,weight="bold",pad=8)
            if col==0:ax.set_ylabel(speed.capitalize()+" lift",weight="bold")
            n=stats["eligible"]
            ax.set_xlabel(f"Dark rim in {stats['dark_rim']} of {n} sections" if n else "Film below the contrast cutoff",fontsize=9)
    fig.text(.055,.933,"What happens as the flat lifts",fontsize=22,weight="bold")
    fig.text(.055,.868,"Both engine strokes use the same gesture and assumed 15 mm brush on the same measured cotton weave.",fontsize=11)
    fig.text(.055,.052,"MoMA film at 8:57 and 9:00. Crops are registered by brush width. The filmed support has no registered height scan.",fontsize=10)
    fig.savefig(OUT/"Lift-on-the-weave.png",dpi=160);plt.close(fig)


def swipes():
    fig,axes=plt.subplots(2,4,figsize=(13.4,7.2))
    fig.subplots_adjust(left=.055,right=.982,top=.80,bottom=.14,hspace=.27,wspace=.125)
    heads=["Original stripe","Real oil after crossing","Before · averaged weave","After · measured crests"]
    for row,mark in enumerate((8,11)):
        masks=[]
        for condition in ("photo","cell","source_area"):
            with np.load(OUT/"texture"/f"swipe-{mark:02d}-{condition}-1x.npz") as z:
                for phase in ("before","after"):
                    rgb=z[phase].astype(float)
                    background=np.median(rgb[:8,:8,:].reshape(-1,3),axis=0)
                    masks.append(np.max(abs(rgb-background),axis=2)>45)
        yy,xx=np.where(np.logical_or.reduce(masks))
        x0=max(0,xx.min()-10);x1=min(rgb.shape[1],xx.max()+11)
        y0=max(0,yy.min()-14);y1=min(rgb.shape[0],yy.max()+14)
        for col,(mode,phase) in enumerate((("photo","before"),("photo","after"),("cell","after"),("source_area","after"))):
            prefix=OUT/"texture"/f"swipe-{mark:02d}-{mode}-1x"
            with np.load(prefix.with_suffix(".npz")) as data:
                rgb=data[phase];mask=data["crossed"];control=data["untouched"]
            ax=axes[row,col]
            ax.imshow(rgb)
            if col==0:
                ax.contour(mask.astype(float),[.5],colors=["#dc6733"],linewidths=.85)
                ax.contour(control.astype(float),[.5],colors=["#379986"],linewidths=.85)
            ax.set_xlim(x0,x1);ax.set_ylim(y1,y0);ax.set_xticks([]);ax.set_yticks([])
            for s in ax.spines.values():s.set_visible(False)
            if row==0:ax.set_title(heads[col],loc="left",weight="bold",fontsize=11)
            if col==0:
                ax.set_ylabel(f"Mark {mark:02d}",weight="bold")
                ax.set_xlabel("Orange = crossed   Green = untouched",fontsize=8)
            else:
                result=read(prefix.with_suffix(".json"))["regions"]["crossed"]
                measure=read(OUT/"physical"/f"swipe-{mark:02d}-1x-{'cell' if mode=='photo' else mode}.json")
                width=measure["measured_width" if mode=="photo" else "width"]
                ax.set_xlabel(f"Stripe contrast ×{result['contrast_ratio']:.2f}   •   Width {width:.2f}",fontsize=9)
    fig.text(.055,.936,"Two photographed crossings",fontsize=22,weight="bold")
    fig.text(.055,.877,"Width is the fraction of a nominal brush width visibly marked downstream. Contrast is measured inside the original stripe.",fontsize=10.5)
    fig.text(.055,.053,"Princeton RealBrush oil smudges 08 and 11. The replays share the supplied paths and the same hypothetical cotton support.",fontsize=10)
    fig.savefig(OUT/"Scanned-oil-crossings.png",dpi=160);plt.close(fig)


def donor():
    fig,axes=plt.subplots(2,4,figsize=(13,7),gridspec_kw=dict(width_ratios=[1,1,1,1.25]))
    fig.subplots_adjust(left=.061,right=.983,top=.80,bottom=.15,wspace=.30,hspace=.30)
    refs=maps("cotton","cell",4)
    before=maps("cotton","cell",1);after=maps("cotton","source_area",1)
    scores=read(OUT/"crossing-scores.json")["results"]["cotton"]
    for row,stage in enumerate(("first","second")):
        reference=contracted(refs[row],4)
        plots=[before[row],after[row],reference]
        vmax=max(np.percentile(a[a>0],97) for a in plots)
        for col,field in enumerate(plots):
            ax=axes[row,col]
            ax.imshow(field,origin="lower",extent=(0,15,0,15),cmap="Blues",vmin=0,vmax=vmax,interpolation="nearest")
            ax.set_xticks([0,5,10,15]);ax.set_yticks([0,5,10,15] if not col else [])
            if row==0:ax.set_title(("Before · 1×","After · 1×","Fine reference · 4×")[col],loc="left",weight="bold",fontsize=11)
            if not col:ax.set_ylabel(stage.capitalize()+" landing (mm)",weight="bold")
            ax.set_xlabel(f"Donor {field.sum():.2f} model units",fontsize=9)
        ax=axes[row,-1]
        labels=["Averaged","Fine tip","Fine area"]
        y=np.arange(3)
        for j,mode in enumerate(MODES):
            d=scores[mode]["1"]["common_200um"][stage]
            ax.barh(j-.15,d["shape_difference_percent"],height=.27,color="#38758c",label="Shape difference" if j==0 else None)
            ax.barh(j+.15,d["mass_bias_percent"],height=.27,color="#bd7245",label="Amount error" if j==0 else None)
        ax.set_yticks(y,labels,fontsize=9);ax.invert_yaxis();ax.axvline(0,c="#666",lw=.7);ax.set_xlim(-10,6.6);ax.spines[['top','right','left']].set_visible(False)
        ax.set_xlabel("Percent relative to 4×",fontsize=9)
        if row==0:ax.set_title("Coarse versus fine",loc="left",weight="bold",fontsize=11)
        if row==1:ax.legend(loc="upper right",bbox_to_anchor=(1.0,-.26),ncol=2,fontsize=8,frameon=False)
    fig.text(.06,.932,"Where the picked-up paint landed",fontsize=22,weight="bold")
    fig.text(.06,.866,"Each 15 mm coupon is shown at the same 200 µm pitch. A negative amount error means the coarse stroke printed less donor.",fontsize=10.5)
    fig.text(.06,.048,"The fine reference is a simulation on the exact same measured cotton weave.",fontsize=10)
    fig.savefig(OUT/"Two-landings.png",dpi=160);plt.close(fig)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("plate",choices=["donor","lifts","swipes"])
    {"donor":donor,"lifts":lifts,"swipes":swipes}[p.parse_args().plate]()
