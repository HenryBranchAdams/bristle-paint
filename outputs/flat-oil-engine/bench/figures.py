"""Draw the timed native profiles and matched physical/digital comparison plates."""
import argparse
import csv
import json
from pathlib import Path
import sys
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/"pickup-film/bench"))
from plates import registered_crop, specimen_geometry
from smudges import ARCHIVE


def native(root):
    e=root/"evidence"
    profiles={}
    for model in ("legacy","flow"):
        with (e/f"sections-{model}-1x.csv").open() as f:
            for row in csv.DictReader(f):
                profiles.setdefault((model,row["checkpoint"]),[]).append((float(row["offset_mm"]),float(row["paint_per_area"])))
    columns=("Earlier engine · 60 s","Wet flow · release","Wet flow · 60 s","Paint height along the guide")
    fig,axs=plt.subplots(2,4,figsize=(13,6.2),gridspec_kw={"width_ratios":[1,1,1,1.7]})
    fig.subplots_adjust(left=.07,right=.984,top=.79,bottom=.16,wspace=.19,hspace=.23)
    fig.text(.043,.93,"Wet ridges after the brush leaves",size=23,weight="bold")
    fig.text(.044,.863,"Same straight pull and wiped crossing, same lighting. The guide marks the sampled line.",size=11)
    for col,label in enumerate(columns):
        axs[0,col].set_title(label,loc="left",size=11)
    for row,mark in enumerate(("straight","cross")):
        runs=(("legacy",mark+"_60"),("flow",mark+"_release"),("flow",mark+"_60"))
        for col,(mode,checkpoint) in enumerate(runs):
            ax=axs[row,col]
            with Image.open(e/f"{mode}-{checkpoint}.png") as pic:
                ax.imshow(pic.crop((46,61,177,211)))
            ax.axvline(110-46-.5,color="#f4c573",lw=1.1,ls=":")
            ax.set_xticks([]); ax.set_yticks([])
            if col==0:
                ax.set_ylabel(("Straight pull","Crossing")[row],size=11,weight="bold")
            for spine in ax.spines.values(): spine.set_visible(False)
        ax=axs[row,3]
        for run,color,ls,label in zip(runs,("#888480","#216684","#c26034"),("-","--","-"),
                                      ("Earlier · 60 s","Release","60 s")):
            xy=np.array(profiles[run])
            ax.plot(*xy.T,color=color,ls=ls,lw=1.55,label=label)
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(axis="y",alpha=.18)
        ax.set(xlim=(-15,15),ylim=(0,2.15 if row==0 else .8))
        if row==1: ax.set_xlabel("Distance along guide (mm)")
        if row==0: ax.legend(fontsize=8,frameon=False,loc="upper right")
    fig.text(.043,.055,"Height in engine units. The clock and material settings are experimental. Both simulations pin the paint footprint during rest.",size=10)
    fig.savefig(root/"Native-ridge-leveling.png",dpi=160,facecolor="white")
    plt.close(fig)


def lifts(root):
    f=root.parent/"bristle-paint-v4"
    e=f/"evidence"
    src=json.loads((e/"sources.json").read_text())
    fig,axs=plt.subplots(2,4,figsize=(13.2,5.85))
    fig.subplots_adjust(left=.038,right=.99,top=.76,bottom=.19,wspace=.06,hspace=.1)
    fig.text(.04,.91,"Does leveling fix the lift?",size=23,weight="bold")
    fig.text(.041,.835,"Detail at the end of the same gesture, shown at matched nominal brush width.",size=11)
    for row,speed in enumerate(("slow","quick")):
        dataset=src if speed=="slow" else src["quick_crossing"]
        real=dataset["references"]["filmed_oil"]
        sim=dataset["gesture"]
        study=("wet-crossing-canvas" if speed=="slow" else "quick-crossing-canvas")+".json"
        line=np.array(json.loads((f/"studies"/study).read_text())["actions"][-1]["points"])[:,1:3]
        for col,(title,path) in enumerate((("Filmed oil · MoMA",e/real["after"]["file"]),
                   ("Earlier engine",root/"evidence"/f"{speed}-legacy.png"),("With wet flow",root/"evidence"/f"{speed}-flow.png"),
                   ("Bizarro’s digital brush",e/(("" if speed=="slow" else "quick-")+"bizarro.png")))):
            data=real if col==0 else sim
            xx=data["lift_x"]
            if speed == "quick":
                # This registration supplies a measured band across the edge rather than a fitted centerline.
                center_y = data["edge_scan_first_y"] + 14 * data["nominal_width_px"] / 64
            else:
                path_xy = np.array(real["centerline_xy"]) if col == 0 else line
                center_y = np.interp(xx, path_xy[:, 0], path_xy[:, 1])
            center=np.array([xx,center_y])
            if col==0: center-=np.array(real["after"]["source_crop_xyxy"][:2])
            with Image.open(path) as img:
                tile=registered_crop(img,center,np.array([1,0]),np.array([0,1]),data["nominal_width_px"],
                                     (350,172),(-1.32,.72),-.04)
            ax=axs[row,col]; ax.imshow(tile); ax.set_xticks([]); ax.set_yticks([])
            for spine in ax.spines.values(): spine.set_visible(False)
            if row==0: ax.set_title(title,size=11,loc="left")
            if col==0: ax.set_ylabel(speed.capitalize()+" lift",weight="bold")
    fig.text(.042,.092,"The slow filmed rim is dark on 18 of 29 sections. Both native versions produce a dark rim on all 29.",size=10)
    fig.text(.042,.042,"MoMA film at 8:55–9:00. Bizarro’s tool controls its own orientation. Source registrations are preserved from the earlier study.",size=9)
    fig.savefig(root/"Lift-comparison.png",dpi=160,facecolor="white")
    plt.close(fig)


def pickup(root):
    e=root/"evidence"
    fig,axs=plt.subplots(2,3,figsize=(10.8,5.7))
    fig.subplots_adjust(left=.055,right=.99,top=.755,bottom=.16,wspace=.07,hspace=.17)
    fig.text(.043,.915,"Two wet pickup marks",size=23,weight="bold")
    fig.text(.044,.83,"A strong smear and a weak swipe from the Princeton RealBrush scans.",size=11)
    with zipfile.ZipFile(ARCHIVE) as archive:
        for row,idx in enumerate((4,8)):
            for col,(mode,label) in enumerate((("scan","Scanned oil"),("legacy-smudge","Earlier engine"),("flow-smudge","With wet flow"))):
                with Image.open(e/f"{mode}-{idx}.png") as im:
                    geom=specimen_geometry(archive,idx,im.size)
                    tile=registered_crop(im,*geom,(410,168),(-.43,1.6))
                ax=axs[row,col]; ax.imshow(tile); ax.set_xticks([]); ax.set_yticks([])
                for sp in ax.spines.values(): sp.set_visible(False)
                if row==0: ax.set_title(label,loc="left",size=11)
                if col==0: ax.set_ylabel(f"Mark {idx:02d}",weight="bold")
    fig.text(.045,.060,"At 12% contrast, the weak scan spans 0.40 brush widths. Both engine versions span 0.78 at release.",size=10)
    fig.savefig(root/"Pickup-comparison.png",dpi=160,facecolor="white")
    plt.close(fig)


def weak_swipe(root):
    path = root / "evidence"
    report = json.loads((path / "depth-visibility.json").read_text())["cases"]["8"]
    with np.load(path / "weak-swipe-samples.npz") as grid:
        along, across, valid = (grid[k] for k in ("distance_bw", "across_bw", "valid"))
        depth = grid["depth"]
        observed, rendered = grid["observed"] >= .12, grid["native"] >= .12
    cutoff = depth >= report["threshold_from_other_eleven"]
    def classes(prediction):
        code = np.where(observed, 1, 0)
        code[prediction & ~observed] = 2
        code[~prediction & observed] = 3
        return np.where(valid, code, 4)
    step_x, step_y = np.median(np.diff(along)), np.median(np.diff(across))
    extent = (along[0] - step_x/2, along[-1] + step_x/2, across[0] - step_y/2, across[-1] + step_y/2)
    colors = ["#f6f2e8", "#284e86", "#df8c45", "#8b478d", "#b9babe"]
    discrete = ListedColormap(colors)
    fig, axs = plt.subplots(1, 4, figsize=(12.2, 6.3), sharex=True, sharey=True)
    fig.subplots_adjust(left=.073, right=.955, top=.785, bottom=.29, wspace=.17)
    fig.text(.046, .922, "Where the weak swipe gets too wide", size=22, weight="bold")
    fig.text(.047, .853, "The same registered points on RealBrush mark 08, from one-eighth to one brush width beyond the donor.", size=10.5)
    for i, title in enumerate(("Blue visible in scan", "Simulated donor depth", "Current engine", "Cutoff from 11 other scans")):
        ax = axs[i]
        ax.set_title(title, size=10.5, loc="left", pad=8)
        if i == 1:
            palette = plt.get_cmap("Blues").copy()
            palette.set_bad(colors[4])
            limit = float(np.percentile(depth[valid], 99))
            field = np.ma.array(depth, mask=~valid)
            img = ax.imshow(field.T, extent=extent, origin="lower", vmin=0, vmax=limit,
                            cmap=palette, interpolation="nearest")
            key = ax.inset_axes([.03, -.175, .91, .031])
            cb = fig.colorbar(img, cax=key, orientation="horizontal", ticks=(0, limit/2, limit), extend="max", format="%.2f")
            cb.ax.tick_params(labelsize=7, pad=1)
            cb.set_label("Paint per area, engine units", fontsize=8, labelpad=1)
        else:
            mask = observed if i == 0 else rendered if i == 2 else cutoff
            ax.imshow(classes(mask).T, extent=extent, origin="lower", cmap=discrete, vmin=0, vmax=4,
                      interpolation="nearest")
        ax.set_xticks([.25,.5,.75,1])
        ax.tick_params(labelsize=8)
        ax.spines[["top","right"]].set_visible(False)
    axs[0].set_ylabel("Across the brush (brush widths)", fontsize=9)
    axs[2].set_xlabel("Distance after crossing (brush widths)", fontsize=9)
    labels = ("Clear", "Visible blue", "Extra visible blue", "Missed visible blue", "Outside common sample")
    fig.legend(handles=[Patch(color=c, label=t) for c,t in zip(colors,labels)],
               loc="lower left", bbox_to_anchor=(.038,.077), ncol=5, frameon=False, fontsize=9)
    fp = report["current_renderer"]["false_visible"]
    revised = report["other_eleven"]["false_visible"]
    hits = report["observed_visible"]
    fig.text(.044, .041, f"The engine detects all {hits} visibly painted samples but adds {fp}. The depth cutoff retains the {hits} and adds {revised}.", size=10)
    fig.savefig(root / "Weak-swipe-diagnostic.png", dpi=160, facecolor="white")
    plt.close(fig)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    root=p.parse_args().root.resolve()
    native(root)
    lifts(root)
    pickup(root)
    weak_swipe(root)
