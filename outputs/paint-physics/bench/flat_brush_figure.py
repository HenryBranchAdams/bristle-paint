"""Plot the held-out Kuge condition means against predictions fitted to the earlier paper."""
import json
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

OUT = Path(__file__).resolve().parents[1]/"evidence/flat-brush-trials"


def main():
    rows=json.loads((OUT/"kuge-held-out.json").read_text())["held_rows"]
    groups=[("same_precoat","Same brush, 100 µm precoat","#15665c","o"),
            ("thinner_precoat","Same brush, 20–60 µm","#aa6413","s"),
            ("shortened_hair","Shortened bristles, 100 µm","#81548d","^")]
    fig,axes=plt.subplots(1,3,figsize=(10.5,4.35))
    fig.patch.set_facecolor("#faf9f5")
    fig.subplots_adjust(left=.074,right=.984,bottom=.20,top=.70,wspace=.34)
    fig.text(.047,.932,"What transfers between two flat-brush experiments?",fontsize=19,weight="bold",color="#24282b")
    fig.text(.047,.86,"Each marker is one published condition. Predictions use coefficients fitted to the earlier, unpigmented fluids.",
             fontsize=9.4,color="#485057")
    labels=[("film_um","Wet film","µm"),("drag_N","Drag","N"),("normal_N","Normal force","N")]
    for ax,(metric,title,unit) in zip(axes,labels):
        values=[r[s][metric] for r in rows for s in ("observed","proportional")]
        pad=(max(values)-min(values))*.09
        bounds=[min(values)-pad,max(values)+pad]
        ax.set_facecolor("#faf9f5")
        ax.plot(bounds,bounds,color="#8a8a85",lw=1,ls="--",zorder=0)
        for key,_,color,marker in groups:
            subset=[r for r in rows if r["group"]==key]
            ax.scatter([r["observed"][metric] for r in subset],[r["proportional"][metric] for r in subset],
                       color=color,s=28,marker=marker,alpha=.87,edgecolor="white",linewidth=.35,zorder=3)
        ax.set(xlim=bounds,ylim=bounds,title=title,xlabel=f"Measured ({unit})",ylabel=f"Predicted ({unit})")
        ax.set_aspect("equal",adjustable="box")
        ax.tick_params(labelsize=8)
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(alpha=.13)
    handles=[Line2D([0],[0],marker=m,color=c,linestyle="none",label=t) for _,t,c,m in groups]
    fig.legend(handles=handles,loc="lower center",bbox_to_anchor=(.5,.024),ncol=3,frameon=False,fontsize=8.9)
    fig.savefig(OUT/"Flat-brush-force.png",dpi=190,facecolor=fig.get_facecolor())
    plt.close(fig)


def depletion():
    with (OUT/"robot-lane-profiles.csv").open() as file:
        rows=list(csv.DictReader(file))
    palette={"conventional":"#13796b","HX3":"#a65c1e"}
    fig,axes=plt.subplots(1,4,figsize=(11,3.9),sharey=True)
    fig.patch.set_facecolor("#faf9f5")
    fig.subplots_adjust(left=.083,right=.982,top=.72,bottom=.23,wspace=.18)
    fig.text(.045,.925,"How far one brushload lasts",fontsize=19,weight="bold",color="#24282b")
    fig.text(.045,.85,"Four alternating 750 mm pulls. Contrast is relative to the first 10% of each brush’s first mark.",
             fontsize=10,color="#485057")
    for lane,ax in enumerate(axes,1):
        ax.set_facecolor("#faf9f5")
        for head,color in palette.items():
            part=[r for r in rows if r["head"]==head and int(r["lane"])==lane]
            x=[(float(r["from_fraction"])+float(r["to_fraction"]))*375 for r in part]
            ax.fill_between(x,[float(r["registration_min"]) for r in part],[float(r["registration_max"]) for r in part],
                            color=color,alpha=.15,linewidth=0)
            ax.plot(x,[float(r["printed_contrast"]) for r in part],color=color,lw=1.7)
        ax.plot(x,[float(r["native_contrast"]) for r in part],color="#222933",lw=2.,ls="--")
        ax.set(title=f"Pull {lane}",xlim=(0,750),xticks=(0,375,750))
        ax.spines[["top","right"]].set_visible(False)
        ax.tick_params(labelsize=8)
        ax.grid(axis="y",alpha=.15)
    axes[0].set_ylabel("Relative contrast")
    fig.text(.53,.12,"Distance from the start of each pull (nominal mm)",ha="center",fontsize=9)
    handles=[Line2D([0],[0],color=c,label=t) for c,t in (("#13796b","Conventional flat"),("#a65c1e","HX3 flat"))]
    handles.append(Line2D([0],[0],color="#222933",ls="--",label="Native flat, fixed settings"))
    fig.legend(handles=handles,loc="lower center",bbox_to_anchor=(.52,-.002),ncol=3,frameon=False,fontsize=9)
    fig.savefig(OUT/"Four-pull-depletion.png",dpi=180,facecolor=fig.get_facecolor())
    plt.close(fig)


if __name__=="__main__":
    main()
    if (OUT/"robot-lane-profiles.csv").exists():
        depletion()
