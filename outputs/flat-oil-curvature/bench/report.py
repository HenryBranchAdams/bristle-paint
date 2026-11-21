"""Draw the timed physical holdouts and the matched 50 µm cotton replay."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/"evidence"
OLD=ROOT.parent/"flat-oil-ground/evidence/runs"
INK="#202a32"
TEAL="#087f79"
RUST="#c15a32"
BLUE="#416594"
GREY="#767b82"
plt.rcParams.update({"font.family":"DejaVu Sans","axes.spines.top":False,"axes.spines.right":False,
                     "font.size":10,"axes.labelcolor":INK,"axes.titlecolor":INK,"text.color":INK})


def read(path):
    return json.loads(path.read_text())


def clean(ax):
    ax.set_axisbelow(True)
    ax.grid(axis="y",color="#d9dfe1",linewidth=.6)


def coatings():
    report=read(E/"timed-coatings.json")["refined"]
    wavelengths=read(E/"wavelength-predictions.json")
    short=wavelengths["refined"]["holdouts"]
    with (E/"wang-timed-coatings.csv").open() as stream:
        errors={(r["coating"],float(r["seconds_since_application"])):float(r["resolved_waviness_sd_um"])
                for r in csv.DictReader(stream) if r["resolved_waviness_sd_um"]}
    fig,axes=plt.subplots(2,2,figsize=(12,7.7),gridspec_kw={"height_ratios":[1.3,1]})
    fig.subplots_adjust(left=.080,right=.975,top=.77,bottom=.12,wspace=.23,hspace=.58)
    fig.text(.035,.938,"How much of a wet ridge survives?",fontsize=22,weight="bold")
    fig.text(.037,.888,"Physical drawdowns on acrylic panels. Both coatings received the same nominal 3.7 mm spiral spacing.",fontsize=11)
    handles=[Line2D([],[],marker="o",markerfacecolor="white",color=INK,linestyle="none",label="Measured waviness"),
             Line2D([],[],color=GREY,ls=":",label="Fixed viscosity and thickness"),
             Line2D([],[],color=BLUE,ls="--",label="Measured material histories"),
             Line2D([],[],color=TEAL,label="Measured histories + fitted yield")]
    fig.legend(handles=handles,loc="center left",bbox_to_anchor=(.032,.84),frameon=False,ncol=4,fontsize=9)
    def draw(ax,key):
        record=report[key]
        t=np.asarray(record["time_s"])
        for case,color,ls in (("fixed_material",GREY,":"),("measured_material",BLUE,"--"),("with_yield",TEAL,"-")):
            ax.plot(t,record["curves"][case]["predicted_um"],color=color,linestyle=ls,lw=2)
        whiskers=[(sec,val,errors[key,sec]) for sec,val in zip(t,record["measured_um"]) if (key,sec) in errors]
        if whiskers:
            x,y,sd=np.array(whiskers).T
            ax.errorbar(x,y,yerr=sd,fmt="none",ecolor=INK,linewidth=.85,capsize=2.3,zorder=3)
        ax.scatter(t,record["measured_um"],s=23,facecolors="white",edgecolors=INK,linewidth=1.4,zorder=4)
        ax.set_xlabel("Seconds after application")
        ax.set_ylabel("Waviness Wa (µm)")
        clean(ax)
    left,right=axes[0]
    draw(left,"model_S2")
    left.axvspan(9.95,44.76,color="#ddddd7",alpha=.55,zorder=0)
    left.text(50,7.6,"Parameters frozen at 45 s",size=9)
    left.set_title("Model coating S2",loc="left",weight="bold")
    right.set_title("Commercial coating, parameters carried over",loc="left",weight="bold")
    draw(right,"commercial_AF")
    right.set_ylim(-.5,20)
    zoom,spacing=axes[1]
    draw(zoom,"model_S2")
    zoom.set_xlim(50,390); zoom.set_ylim(.9,1.7)
    zoom.set_title("Later S2 measurements",loc="left",weight="bold")
    wave_mm=[2.,1.]
    observed=[short[str(w)]["measured_um"][-1] for w in wave_mm]
    predicted=[short[str(w)]["predicted_um"][-1] for w in wave_mm]
    centers=np.arange(2)
    deeper=[wavelengths["finite_depth_no_slip"]["holdouts"][str(w)]["predicted_um"][-1] for w in wave_mm]
    spacing.barh(centers-.22,observed,height=.18,color=INK,label="Measured")
    spacing.barh(centers,predicted,height=.18,color=BLUE,label="Shallow film")
    spacing.barh(centers+.22,deeper,height=.18,color=RUST,label="Finite depth")
    for rows,dy in ((observed,-.22),(predicted,0),(deeper,.22)):
        for j,val in enumerate(rows):
            spacing.text(max(val+.10,.10),j+dy,"<0.01" if val<.01 else f"{val:.1f}",va="center",fontsize=9)
    spacing.set_yticks(centers,["2 mm","1 mm"]); spacing.invert_yaxis()
    spacing.set_xlim(0,max(observed)*1.3)
    spacing.set_xlabel("Waviness at 68 s (µm)")
    spacing.legend(frameon=False,loc="lower right",fontsize=8)
    spacing.set_title("Separate S1 test with shorter ridge spacing",loc="left",weight="bold")
    fig.text(.037,.032,"Measurements from X. Wang’s DTU thesis, figures 7.8 and 7.5. Whiskers show replicate standard deviations where both caps are visible.",fontsize=9,color="#46515a")
    fig.savefig(E/"Timed-coatings.png",dpi=170)
    plt.close(fig)


def cotton():
    section=37*4
    old,new=[np.load(E/folder/"rest-4x.npz") for folder in ("small-peak","graph-faces")]
    depths=[d["amount_60"]*40 for d in (old,new)]
    diff=depths[1]-depths[0]
    fig=plt.figure(figsize=(13.0,8.4))
    grid=fig.add_gridspec(2,3,left=.07,right=.96,bottom=.13,top=.82,hspace=.52,wspace=.30,height_ratios=[1,.70])
    fig.text(.04,.942,"One flat pull, two ways of calculating ridge curvature",size=21,weight="bold")
    fig.text(.041,.888,"A measured 15 mm cotton square, a 50 µm grid and the same simulated brushload. The maps show paint depth after 60 s.",size=11)
    axes=[fig.add_subplot(grid[0,j]) for j in range(3)]
    for ax,data,title in zip(axes,[*depths,diff],["Earlier small-slope model","Full surface curvature","Depth change between models"]):
        difference=ax==axes[-1]
        im=ax.imshow(data,extent=(0,15,15,0),interpolation="nearest",cmap="RdBu_r" if difference else "Blues",
                     vmin=-25 if difference else 0,vmax=25 if difference else 140)
        ax.axvline((section+.5)*.05,color=RUST if not difference else "#202a32",alpha=.75,ls=":",lw=1)
        ax.set_title(title,size=12,loc="left",weight="bold")
        ax.set_xlabel("Distance along stroke (mm)")
        ax.set_yticks((0,5,10,15))
        if ax==axes[0]: ax.set_ylabel("Across stroke (mm)")
        cb=fig.colorbar(im,ax=ax,fraction=.047,pad=.025,extend="both" if difference else "max")
        cb.ax.tick_params(labelsize=8)
        cb.set_label("Depth difference (µm)" if difference else "Depth (µm)",fontsize=8)
    cross=fig.add_subplot(grid[1,:2])
    bed=new["ground_um"][:,section]
    y=(np.arange(len(bed))+.5)*.05
    cross.fill_between(y,bed,float(bed.min())-30,color="#ddd9d1",label="Measured bare thread")
    cross.plot(y,bed+depths[0][:,section],color=RUST,lw=1.8,ls="--",label="Earlier surface")
    cross.plot(y,bed+depths[1][:,section],color=TEAL,lw=1.9,label="New surface")
    region=(y>=6)&(y<=8)
    cross.set_xlim(6,8); cross.set_ylim(bed[region].min()-9,max((bed+v[:,section])[region].max() for v in depths)+48)
    cross.set_title("A 2 mm section through the marked column",loc="left",weight="bold")
    cross.set_xlabel("Across stroke (mm)"); cross.set_ylabel("Height (µm)")
    cross.legend(loc="upper left",fontsize=8,ncol=3,frameon=False); clean(cross)
    data_ax=fig.add_subplot(grid[1,2]);data_ax.axis("off")
    data_ax.set_title("Donor reaching two fresh landings",loc="left",size=12,weight="bold")
    results=[read(p/"landings-4x.json")["cases"] for p in (OLD,E/"graph-faces")]
    entries=[]
    for case,lab in (("wet","Wet stripe"),("skim","Thin coat")):
        for key,which in (("first_landing","1st"),("second_landing","2nd")):
            entries.append([f"{lab}, {which}",*(f"{d[case][-1][key]:.2f}" for d in results)])
    table=data_ax.table(cellText=entries,colLabels=["Crossing","Earlier","New"],loc="upper left",cellLoc="right",
                        colWidths=[.50,.25,.23],bbox=[0,.20,.99,.73])
    table.auto_set_font_size(False);table.set_fontsize(9)
    for (i,j),cell in table.get_celld().items():
        cell.set_edgecolor("white")
        cell.set_facecolor("#dde8e9" if i==0 else ("#f2f5f4" if i%2 else "white"))
        if j==0: cell._text.set_ha("left")
    data_ax.text(0,.04,"Amounts in engine volume units.",fontsize=9)
    fig.text(.041,.036,"Cotton relief was measured by Matusiak and Kosiuk. The 40 µm paint-depth scale is assumed. Both paint maps and all landing amounts are predictions.",size=9,color="#46515a")
    fig.savefig(E/"Ridges-and-pickup.png",dpi=170)
    plt.close(fig)
    old.close(); new.close()


def pickup():
    result=read(E/"pickup-shape.json")["landings"]
    fig,axes=plt.subplots(2,3,figsize=(11.8,8.0))
    fig.subplots_adjust(left=.06,right=.90,top=.83,bottom=.13,wspace=.25,hspace=.30)
    fig.text(.035,.942,"Where the brush prints the paint it picked up",fontsize=21,weight="bold")
    fig.text(.036,.895,"A wiped flat crosses a wet stripe, then touches two fresh cotton squares. Each map is normalized to its landing’s total donor.",fontsize=10.5)
    for row,which in enumerate(("first","second")):
        fields={}
        for geom,scale in (("small",4),("graph",4),("graph",1)):
            with np.load(E/f"donor-{geom}-{scale}x.npz") as f:
                a=f[which].astype(float)
            fields[geom,scale]=100*a/a.sum()/(.2/scale)**2
        fine=fields["graph",4]
        coarse=fine.reshape(75,4,75,4).mean(axis=(1,3))
        delta=fine-fields["small",4]
        change=coarse-fields["graph",1]
        r=result[which]
        percentages=[None,100*r["curvature_and_clock_at_native_pitch"]["4"]["shape_total_variation"],
                     100*r["grid_comparison_at_coarser_pitch"]["graph-1x-vs-4x"]["shape_total_variation"]]
        for j,map_ in enumerate((fine,delta,change)):
            ax=axes[row,j]
            obj=ax.imshow(map_,extent=[0,15,15,0],interpolation="nearest",cmap="RdBu_r" if j else "Blues",
                          vmin=-.5 if j else 0,vmax=.5 if j else 3)
            if not j and not row: depth_im=obj
            if j and not row: difference_im=obj
            if row==0:
                ax.set_title(("New 50 µm replay","New minus earlier model","50 µm minus 200 µm grid")[j],loc="left",size=11.5,weight="bold")
            ax.set_xticks([0,5,10,15]);ax.set_yticks([0,5,10,15])
            if j==0: ax.set_ylabel(("First" if row==0 else "Second")+" landing (mm)")
            if row: ax.set_xlabel("Along stroke (mm)")
            if j:
                ax.text(.03,.95,f"{percentages[j]:.1f}% of donor redistributed",transform=ax.transAxes,
                        va="top",fontsize=8.5,bbox=dict(facecolor="white",alpha=.9,edgecolor="none",pad=2))
    c1=fig.colorbar(depth_im,cax=fig.add_axes([.916,.53,.012,.21]),extend="max")
    c1.ax.tick_params(labelsize=8);c1.set_label("% of donor / mm²",size=8)
    c2=fig.colorbar(difference_im,cax=fig.add_axes([.916,.20,.012,.21]),extend="both")
    c2.ax.tick_params(labelsize=8);c2.set_label("Difference, % of donor / mm²",size=8)
    fig.text(.037,.042,"The right column uses the same 200 µm cell areas for both replays. Red denotes more donor and blue denotes less. All marks are simulations.",fontsize=9,color="#46515a")
    fig.savefig(E/"Donor-after-crossing.png",dpi=170)
    plt.close(fig)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plot",choices=("cotton","coatings","pickup"))
    args=p.parse_args()
    {"cotton":cotton,"coatings":coatings,"pickup":pickup}[args.plot]()
