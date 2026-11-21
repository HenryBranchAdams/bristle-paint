"""Replay both documented lifts against the original oil footage and Bizarro captures."""
import json
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from interchange import ROOT, engine, save

FIXTURE=ROOT.parent/"bristle-paint-v4"
sys.path.insert(1,str(FIXTURE/"analysis"))
from measure_lift import checked_sources
from measure_edge import edge_reading
sys.path.insert(1,str(ROOT.parent/"pickup-film/bench"))
from plates import registered_crop


def run():
    evidence=FIXTURE/"evidence"
    source=checked_sources(evidence)
    out=ROOT/"evidence/current/lifts"
    out.mkdir(parents=True,exist_ok=True)
    settings=json.loads((ROOT/"agent/studies/ridge-crossing.json").read_text())["leveling"]
    reports={}
    fig,axes=plt.subplots(2,4,figsize=(13,6.2))
    fig.subplots_adjust(left=.045,right=.988,top=.79,bottom=.14,wspace=.055,hspace=.13)
    for row,(speed,name) in enumerate((("slow","wet-crossing-canvas"),("quick","quick-crossing-canvas"))):
        study=json.loads((FIXTURE/"studies"/(name+".json")).read_text())
        study["leveling"]=settings
        data=source if speed=="slow" else source["quick_crossing"]
        real=data["references"]["filmed_oil"]
        line=np.array(study["actions"][-1]["points"])[:,1:3]
        cases=[("Filmed oil · MoMA","filmed_oil",evidence/real["after"]["file"])]
        for mode,title in (("center","Earlier engine"),("cell_integral","Integrated contact")):
            with engine.Engine(dict(study,footprint=mode)) as brush:
                for action in study["actions"]:
                    brush.apply(action)
                target=out/f"{speed}-{mode}.png"
                target.write_bytes(engine.png(brush.pixels()))
            cases.append((title,"after",target))
        cases.append(("Bizarro’s digital brush","bizarro",evidence/(("" if speed=="slow" else "quick-")+"bizarro.png")))
        reports[speed]={}
        for col,(title,case,path) in enumerate(cases):
            g=real if case=="filmed_oil" else data["gesture"]
            x=g["lift_x"]
            if speed=="quick":
                y=g["edge_scan_first_y"]+14*g["nominal_width_px"]/64
            else:
                xy=np.array(real["centerline_xy"]) if case=="filmed_oil" else line
                y=np.interp(x,xy[:,0],xy[:,1])
            center=np.array([x,y],dtype=float)
            if case=="filmed_oil": center-=real["after"]["source_crop_xyxy"][:2]
            with Image.open(path) as image:
                crop=registered_crop(image,center,np.array([1,0]),np.array([0,1]),
                                     g["nominal_width_px"],(350,172),(-1.32,.72),-.04)
            ax=axes[row,col];ax.imshow(crop);ax.set_xticks([]);ax.set_yticks([])
            if not row: ax.set_title(title,loc="left",size=12)
            if not col: ax.set_ylabel(speed.capitalize()+" lift",weight="bold")
            for spine in ax.spines.values(): spine.set_visible(False)
            reading=edge_reading(evidence,case,path if case=="after" else None,quick=speed=="quick",cutoff=.15)
            profiles=reading["profiles"]
            reports[speed][title]=dict(eligible=len(profiles),dark_rim_rows=sum(p["difference_pp"]>=10 for p in profiles),
                                       median_rim_contrast_pp=reading["median_difference_pp"])
    fig.text(.045,.925,"The end of the wet crossing",size=21,weight="bold")
    fig.text(.045,.855,"The two replays use the same gesture and paint settings. Each crop is registered to its own nominal brush width.",size=11)
    fig.text(.046,.065,"Physical frames from MoMA at 8:57 and 9:00. Bizarro’s browser brush is a digital comparison. Source files and crop coordinates are archived.",size=9)
    fig.savefig(ROOT/"evidence/Filmed-lift.png",dpi=165);plt.close(fig)
    save(out/"rim-measurements.json",dict(kernel=engine.NATIVE_ID,contrast_cutoff=.15,dark_rim_pp=10,gestures=reports))


if __name__=="__main__":
    run()
