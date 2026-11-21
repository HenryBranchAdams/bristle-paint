"""Plot the three numerical displacement controls independently of the scanned RGB comparison."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from live_squeeze import OUT


def figure():
    fig,axes=plt.subplots(1,3,figsize=(12.8,4.2),layout="constrained")
    with np.load(OUT/"enabled-fields.npz") as arrays:
        # First coupon spans 15 mm at 2x. Remove all recorded brush exchange.
        delta=arrays["mid_residual"][0,:,:150]*40
    limit=max(abs(np.quantile(delta,[.005,.995])))
    ax=axes[0]
    im=ax.imshow(delta,extent=(0,15,15,0),cmap="RdBu_r",vmin=-limit,vmax=limit,interpolation="nearest")
    ax.set_title("Paint pushed across the coupon",fontsize=12)
    ax.set_xticks([0,5,10,15]);ax.set_xlabel("Distance along stroke (mm)")
    ax.set_ylabel("Across stroke (mm)")
    bar=fig.colorbar(im,ax=ax,shrink=.84,extend="both")
    bar.set_label("Height change (µm)")
    ax=axes[1]
    depth=json.loads((OUT/"crossing-2x.json").read_text())["rows"]
    staged=[r for r in depth if r["case"]=="deep" and not r["leveling"]]
    for name,value,color in (("Squeeze off",0,"#728399"),("Squeeze on",.25,"#145e82")):
        row=next(r for r in staged if r["depth"]==value)
        shift=-.16 if value==0 else .16
        bars=ax.bar(np.arange(2)+shift,row["prints_blue_ug"],.29,label=name,color=color)
        ax.bar_label(bars,fmt="%.2f",fontsize=9,padding=2)
    ax.set_ylim(0,4.9);ax.set_xticks([0,1],["First print","Second print"])
    ax.set_title("Blue left on two clean prints",fontsize=12);ax.set_ylabel("Simulated donor (µg)")
    ax.legend(frameon=False,fontsize=9,loc="upper right")
    ax=axes[2]
    records=[json.loads((OUT/f"margins-{s}x.json").read_text())[1] for s in (1,2,4)]
    for key,label,color in (("front","Ahead","#175b81"),("side_low","Side A","#c26a32"),("side_high","Side B","#828a75")):
        values=[r["residual"]["at_crossing"]["regions"][key]["volume_mm3"]*1000 for r in records]
        ax.plot([1,2,4],values,"o-",label=label,color=color)
    ax.set_xticks([1,2,4],["1×","2×","4×"]);ax.set_ylim(bottom=0)
    ax.set_title("Paint piled outside the tuft",fontsize=12);ax.set_ylabel("Net gain in each 1 mm band (nL)")
    ax.set_xlabel("Render scale");ax.legend(frameon=False,fontsize=9)
    for ax in [axes[1],axes[2]]:
        ax.spines[["top","right"]].set_visible(False)
    fig.suptitle("Wet paint under a moving flat brush",fontsize=18,fontweight="bold")
    fig.savefig(OUT/"Wet-displacement.png",dpi=155)
    plt.close(fig)


if __name__=="__main__":
    figure()
