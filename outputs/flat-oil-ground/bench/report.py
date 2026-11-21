"""Plot matched headless replays, measured ground and the independent linen gap profiles."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter
import numpy as np
from PIL import Image


def load(path):
    return json.loads(path.read_text())


def ground_plate(root, runs):
    record=load(runs/"pulls-4x.json")["pulls"]
    fig=plt.figure(figsize=(13.8,6.6))
    grid=fig.add_gridspec(2,4,left=.032,right=.978,top=.80,bottom=.135,hspace=.37,wspace=.13,
                         height_ratios=[2.6,1.02])
    fig.text(.032,.927,"Where a lightly loaded flat leaves paint",fontsize=21,weight="bold")
    fig.text(.032,.858,"Same 15 mm brush, load, motion and viewing scale. The fabric was measured. The three blue marks are simulations.",
             fontsize=11,color="#3b454e")
    titles=["Measured cotton relief","Procedural ground","Measured ground","Ground turned 90°"]
    for i,name in enumerate(("height","procedural","plain","plain_90")):
        ax=fig.add_subplot(grid[0,i])
        if i==0:
            with np.load(root/"cotton-grounds.npz") as archive:
                ax.imshow(archive["plain_relief_um"],cmap="cividis",vmin=-110,vmax=110,extent=(0,15,0,15))
            ax.plot([.8,3.8],[.8,.8],lw=3,color="white",solid_capstyle="butt")
            ax.text(1.0,1.1,"3 mm",color="white",weight="bold",fontsize=9)
        else:
            with Image.open(runs/f"pull-{name}.png") as im:
                ax.imshow(im,extent=(0,15,0,15))
        ax.set_title(titles[i],loc="left",fontsize=12,weight="bold",pad=7)
        ax.set_axis_off()
    ax=fig.add_subplot(grid[1,:])
    names=["procedural","flat","plain","plain_90"]; x=np.arange(len(names))
    for f,sign,label,color in (("crest_quartile_donor_fraction",-1,"Highest quarter of ground","#21576c"),
                               ("valley_quartile_donor_fraction",1,"Lowest quarter of ground","#ad602c")):
        vals=[record[n][f] for n in names]
        bars=ax.bar(x+sign*.18,vals,.34,label=label,color=color)
        ax.bar_label(bars,labels=[f"{100*v:.1f}%" for v in vals],padding=2,fontsize=9)
    ax.set_xlim(-.52,4.35)
    ax.set_ylim(0,.82)
    ax.set_title("Share of deposited paint within the stroke’s central band",loc="left",fontsize=11,pad=4)
    ax.set_xticks(x,["Procedural","Flat control","Measured","Turned 90°"])
    ax.set_yticks([])
    ax.legend(loc="upper right",frameon=False,fontsize=9)
    ax.spines[["top","left","right"]].set_visible(False)
    fig.text(.032,.025,"4× native grid, 50 µm cells. Colors on the height map span −110 to +110 µm. The two controls are scored against the same cotton coordinates.",
             fontsize=9,color="#3b454e")
    fig.savefig(root/"Ground-and-brush.png",dpi=150,facecolor="white")
    plt.close(fig)


def dry_plate(root, runs):
    reference=load(runs/"linen-paths-4x.json")
    x=(np.arange(10)+.5)/10
    fig,axes=plt.subplots(1,3,figsize=(15,5.5),sharey=True)
    fig.subplots_adjust(left=.057,right=.989,top=.77,bottom=.22,wspace=.15)
    fig.text(.057,.926,"Where do gaps appear as a stroke runs dry?",fontsize=20,weight="bold")
    fig.text(.057,.858,"Real linen marks in a photograph and structured-light scan, beside simulations on measured cotton.",fontsize=11,color="#3b454e")
    left,middle,right=axes
    for key,title,color in (("upper_linen","Upper linen mark","#b55b15"),("lower_linen","Lower linen mark","#703f28")):
        q=reference["actual"][key]["gap_fraction_in_central_60pct"]
        left.plot(x,q["0.35"],marker="o",lw=2.0,color=color,label=title)
    for key,title,color in (("procedural","Procedural ground","#777d83"),("plain","Measured cotton ground","#206a80")):
        q=reference["simulated"][key]["common_image_grid"]["gap_fraction_in_central_60pct"]
        left.plot(x,q["0.35"],marker="s",markersize=3.4,lw=1.7,color=color,label=title)
    left.set_title("Quarter-loaded flat and photographed marks",loc="left",fontsize=11,weight="bold")
    lower=load(root/"linen-photo-and-scan.json")
    photo=lower["photograph"]["lower_linen"]["gap_fraction_in_central_60pct"]
    mesh=lower["projected_scan"]["lower_linen"]
    middle.fill_between(x,photo["0.15"],photo["0.65"],color="#cf9039",alpha=.23,label="Photo, 15–65% cutoffs")
    middle.plot(x,photo["0.35"],marker="o",markersize=3.5,color="#703f28",label="Photo, 35% cutoff")
    fits=np.array([s["gap_fraction"] for s in mesh.values()])
    middle.fill_between(x,fits.min(0),fits.max(0),color="#6d788e",alpha=.32)
    middle.plot(x,mesh["40"]["gap_fraction"],marker="x",color="#46566f",label="Scanned paint mesh")
    middle.set_title("Lower linen mark in both physical records",loc="left",fontsize=11,weight="bold")
    sensitivity=load(runs/"linen-distance-4x.json")
    for charge,color in ((.125,"#93b8bf"),(.25,"#53899c"),(.5,"#1d6682"),(1.,"#153848")):
        profile=sensitivity["simulated"][str(charge)]["profile"]
        q=[d["gap_fraction"]["0.15"] for d in profile["deciles"]]
        right.plot(x*profile["travel_mm"],q,marker="o",markersize=3.4,lw=1.7,color=color,label=f"{100*charge:g}% load")
    right.set_title("Same 149 mm travel at each starting load",loc="left",fontsize=11,weight="bold")
    for ax in (left,middle):
        ax.xaxis.set_major_formatter(PercentFormatter(1,0))
        ax.set_xticks((0,.25,.5,.75,1))
        ax.set_xlabel("Distance along each visible mark",labelpad=6)
    right.set_xticks((0, 50, 100, 150))
    right.set_xlabel("Commanded travel (mm)",labelpad=6)
    for ax in axes:
        ax.yaxis.set_major_formatter(PercentFormatter(1,0))
        ax.set_ylim(-.035,1.055)
        ax.grid(axis="y",alpha=.25)
        ax.spines[["top","right"]].set_visible(False)
        ax.legend(loc="upper left",frameon=True,facecolor="white",edgecolor="none",fontsize=8.5,handlelength=1.6)
    left.set_ylabel("Visible gaps in central band")
    fig.text(.057,.064,"Left uses 35% of early contrast. Center compares color and the projected red mesh footprint. Right uses a fixed 0.15 color difference and 9 mm band. Simulations use 4×.",fontsize=9.3,color="#3b454e")
    fig.text(.057,.025,"Physical records come from Werner et al., Figures 12a and 12c. The individual starting loads, forces and speeds are unknown.",fontsize=9.3,color="#3b454e")
    fig.savefig(root/"Linen-depletion.png",dpi=155,facecolor="white")
    plt.close(fig)


def ridge_plate(root, runs):
    history = {n: load(runs / f"rest-{n}x.json")["rest"] for n in (1, 2, 4)}
    with np.load(root / "cotton-grounds.npz") as data:
        ground = data["plain_relief_um"][:, 37 * 4]
    y = (np.arange(len(ground)) + .5) * .05
    fig, (section, slope) = plt.subplots(1, 2, figsize=(12.4, 4.8), gridspec_kw={"width_ratios":[1.8, 1]})
    fig.subplots_adjust(left=.069, right=.97, top=.74, bottom=.22, wspace=.24)
    fig.text(.069, .924, "How a wet ridge settles between cotton threads", fontsize=19, weight="bold")
    fig.text(.069, .848, "The ground profile is measured. Paint heights and the time course are simulated.", fontsize=11, color="#3b454e")
    section.fill_between(y, -160, ground, color="#d9d1bc", label="Measured ground")
    section.plot(y, ground, lw=.7, color="#806f48")
    for when, style, color, label in ((0, "--", "#548a95", "At release"), (-1, "-", "#17475b", "After 60 s")):
        free = ground + 40 * np.array(history[4][when]["section_depth"])
        section.plot(y, free, linestyle=style, linewidth=1.9, color=color, label=label)
    section.set(xlim=(4.5, 10.5), ylim=(-135, 215), xlabel="Across the stroke (mm)", ylabel="Height above datum (µm)")
    section.set_title("Central 6 mm of a fixed section at 4×", loc="left", fontsize=12, weight="bold")
    section.legend(loc="upper right", frameon=True, edgecolor="none", fontsize=9, ncol=2)
    for n, color in ((1, "#9a7154"), (2, "#678c88"), (4, "#17475b")):
        slope.plot([p["elapsed_rest_s"] for p in history[n]], [p["wet_free_surface_rms_slope"] for p in history[n]],
                   "o-", linewidth=2, color=color, label=f"{n}×")
    slope.set(xlim=(-2, 62), ylim=(0, .6), xlabel="Time after release (s)", ylabel="RMS surface slope")
    slope.set_title("Wet surface over the whole mark", loc="left", fontsize=12, weight="bold")
    slope.legend(frameon=False, ncol=3, loc="upper right", fontsize=9)
    for ax in (section, slope):
        ax.grid(axis="y", alpha=.20)
        ax.spines[["top","right"]].set_visible(False)
    fig.text(.069, .058, "The section lies 7.4 mm along the coupon. Paint heights assume 40 µm per model depth unit. Cell pitch ranges from 200 µm at 1× to 50 µm at 4×.", fontsize=9, color="#3b454e")
    fig.savefig(root / "Ridge-on-cotton.png", dpi=150, facecolor="white")
    plt.close(fig)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence",type=Path)
    a=parser.parse_args()
    ground_plate(a.evidence,a.evidence/"runs")
    ridge_plate(a.evidence,a.evidence/"runs")
    dry_plate(a.evidence,a.evidence/"runs")
