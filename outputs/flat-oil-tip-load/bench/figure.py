"""Show the deposited depth and rest dependence for the same partly filled digital flat."""
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"evidence"
sys.path.insert(0,str(ROOT/"agent"))
import engine


def main():
    doc=json.loads((OUT/"joined/4x/straight.json").read_text())
    result=json.loads((OUT/"placement.json").read_text())["charges"]
    fig=plt.figure(figsize=(10,6.4),constrained_layout=True)
    grid=fig.add_gridspec(2,3,width_ratios=[1,1,.045],height_ratios=[1,1.05])
    fig.suptitle("One 13.5 mg load, distributed two ways",x=.075,ha="left",fontsize=19)
    for col,(name,share) in enumerate((("Distributed by capacity",None),("Loaded toward the tips",1.))):
        with engine.Engine(doc) as b:
            dose=dict(doc["actions"][0])
            if share is None:
                dose.pop("tip_fraction")
            b.apply(dose)
            b.apply(doc["actions"][1])
            ground=doc["canvas"]["ground_map"]
            thickness=np.asarray(b.surface("amount")).reshape(b.height,b.width) * ground["paint_unit_um"]
        ax=fig.add_subplot(grid[0,col])
        im=ax.imshow(thickness,extent=[0,15,15,0],cmap="Blues",vmin=0,vmax=6.5,interpolation="nearest")
        ax.set_ylim(12,3)
        ax.set_title(name,loc="left",fontsize=13)
        ax.set_xlabel("Along the pull (mm)")
        if not col:
            ax.set_ylabel("Across the flat (mm)")
    bar=fig.colorbar(im,cax=fig.add_subplot(grid[0,2]))
    bar.set_label("Wet depth (µm)")
    ax=fig.add_subplot(grid[1,:2])
    for share,style,label in [(1.,"#1f5267","Tips first"),(.5,"#43869a","Aim for 50% at tips"),
                              (.25,"#a1683c","Aim for 25% at tips"),(None,"#66615e","By capacity")]:
        series=[r for r in result if r["requested_tip_fraction"]==share and r["scale"]==4 and r["surface"]=="analytic"]
        ax.plot([r["pause_s"] for r in series],[r["deposited_mg"] for r in series],
                "o-",label=label,color=style,lw=2,ms=5)
    ax.set(xlabel="Time from loading to contact (seconds)",ylabel="Paint deposited (mg)",xticks=[0,.16,.64])
    ax.spines[["top","right"]].set_visible(False)
    ax.legend(frameon=False,loc="upper right",ncols=2)
    ax.grid(axis="y",alpha=.17)
    fig.text(.08,-.028,"Synthetic 15 mm flat and registered height field. Same pressure, travel, wet charge and time in contact.",fontsize=10)
    fig.savefig(ROOT/"Tip-loading.png",dpi=150,bbox_inches="tight",pad_inches=.18)
    plt.close(fig)


if __name__=="__main__":
    main()
