"""Draw spatial comparisons on common physical or brush-relative coordinates."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

E=Path(__file__).resolve().parents[1]/"evidence"


def marks():
    fig,axes=plt.subplots(3,3,figsize=(11.8,7.55))
    fig.subplots_adjust(left=.09,right=.89,top=.85,bottom=.12,hspace=.32,wspace=.15)
    for row,mark in enumerate((4,8,11)):
        with np.load(E/f"current/smudges/registered-{mark:02d}-1x.npz") as z:
            x=z["distance"]; y=z["across"]
            selected=(x>=0)&(x<=1.5)
            for col,key in enumerate(("scan","center","cell_integral")):
                ax=axes[row,col]
                xx=x[selected]; dx=np.median(np.diff(xx)); dy=np.median(np.diff(y))
                im=ax.imshow(z[key][selected].T,origin="lower",aspect="auto",interpolation="nearest",
                       extent=(xx[0]-dx/2,xx[-1]+dx/2,y[0]-dy/2,y[-1]+dy/2),
                       cmap="Blues",vmin=0,vmax=1)
                ax.contour(xx,y,z[key][selected].T,levels=[.12],colors=["#a45221"],linewidths=.65)
                ax.set_xticks([0,.5,1,1.5]); ax.set_yticks([-.5,0,.5])
                if row<2: ax.set_xticklabels([])
                if col: ax.set_yticklabels([])
                else: ax.set_ylabel(f"Mark {mark:02d}\nAcross flat")
                if row==0:
                    ax.set_title(("Real oil scan","Earlier engine","Integrated contact")[col],loc="left",size=13)
    cb=fig.colorbar(im,cax=fig.add_axes([.92,.22,.014,.52]))
    cb.set_label("Normalized color change",size=9)
    fig.text(.09,.947,"What changed on the real oil smudges?",size=19,weight="bold")
    fig.text(.09,.902,"Registered to each recorded path. Copper traces the same 12% visibility threshold in all columns.",size=10)
    fig.text(.49,.058,"Distance past donor stripe in nominal brush widths",ha="center",size=11)
    fig.text(.09,.018,"White gaps within a panel can include masked donor pixels. Source photographs from Princeton RealBrush.",size=8,color="#454b50")
    fig.savefig(E/"Real-oil-smudges.png",dpi=170);plt.close(fig)


def landings():
    info=json.loads((E/"attribution.json").read_text())
    with np.load(E/"registered-distributions.npz") as data:
        fig,axes=plt.subplots(2,4,figsize=(14,7.4),gridspec_kw={"width_ratios":[1,1,1,1.07]})
        fig.subplots_adjust(left=.061,right=.975,top=.80,bottom=.25,wspace=.30,hspace=.64)
        def unit(a): return a/a.sum()
        peak=max(np.max(unit(data[f"area_{s}_4x"])) for s in ("first","second"))
        differences={(s,p):100*(unit(data[f"{p}_{s}_1x"])-unit(data[f"{p}_{s}_4x"]))
                     for s in ("first","second") for p in ("center","area")}
        diffscale=max(np.abs(value).max() for value in differences.values())
        stage_names=("Crossing","First\nlanding","Second\nlanding")
        for row,s in enumerate(("first","second")):
            for col,key in enumerate(("mass","center","area")):
                ax=axes[row,col]
                if key=="mass":
                    img=ax.imshow(100*unit(data[f"area_{s}_4x"]),cmap="Blues",vmin=0,vmax=peak*100,
                                  origin="lower",extent=(0,15,0,15),interpolation="nearest",aspect="auto")
                else:
                    delta=ax.imshow(differences[s,key],cmap="RdBu_r",vmin=-diffscale,vmax=diffscale,
                                 origin="lower",extent=(0,15,0,15),interpolation="nearest",aspect="auto")
                ax.set(xlim=(0,15),ylim=(1,14),xticks=[0,5,10,15],yticks=[2,7,12])
                if col: ax.set_yticklabels([])
                if col==0: ax.set_ylabel(("First landing","Second landing")[row]+"\ny (mm)")
                if row==0:
                    ax.set_title(("Fine-grid deposit","Earlier grid difference","New grid difference")[col],
                                 loc="left",size=12)
                if row==1: ax.set_xlabel("Along landing (mm)")
            ax=axes[row,3]
            old=info["center"][s];new=info["cell_integral"][s]
            m=len(old["shares_of_net_difference"])
            y=np.arange(m)
            ax.barh(y+.15,100*np.array(old["signed_contributions_to_net_variation"]),height=.28,color="#a76241")
            ax.barh(y-.15,100*np.array(new["signed_contributions_to_net_variation"]),height=.28,color="#3279a0")
            ax.set_yticks(y,stage_names[:m],fontsize=8);ax.invert_yaxis();ax.grid(axis="x",alpha=.2)
            ax.spines[["top","right","left"]].set_visible(False)
            ax.axvline(0,color="#6f7780",lw=.6)
            if row==0: ax.set_title("Where it arose",loc="left",size=12)
            if row==1: ax.set_xlabel("Contribution (points)",size=9)
        fig.text(.061,.932,"Where the picked-up paint lands",size=20,weight="bold")
        fig.text(.061,.882,"Same wiped flat, same wet crossing, two fresh cotton coupons. All images use 200 µm cells and equal total donor per mark.",size=10)
        cb1=fig.colorbar(img,cax=fig.add_axes([.07,.112,.19,.018]),orientation="horizontal")
        cb1.set_label("Percent of landing donor per cell",size=8);cb1.ax.tick_params(labelsize=8)
        cb2=fig.colorbar(delta,cax=fig.add_axes([.32,.112,.32,.018]),orientation="horizontal")
        cb2.set_label("Coarse minus fine (% of landing donor per cell)",size=8);cb2.ax.tick_params(labelsize=8)
        fig.text(.715,.137,"Earlier contact",color="#a76241",weight="bold",size=9)
        fig.text(.824,.137,"Integrated contact",color="#3279a0",weight="bold",size=9)
        fig.text(.715,.091,"Each bar averages all orders of replacing\na coarse stage with a fine one.",size=8,color="#454b50")
        fig.text(.061,.024,"The photographed oil marks are compared separately. These images measure numerical differences on a digitized cotton weave.",size=8,color="#454b50")
        fig.savefig(E/"Where-donor-moves.png",dpi=170);plt.close(fig)


if __name__=="__main__":
    marks()
    landings()
