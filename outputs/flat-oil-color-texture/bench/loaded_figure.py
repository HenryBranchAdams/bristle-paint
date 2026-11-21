"""Historical comparison plate. Plot a prespecified crossing and registered wake profiles from all 13 reserved pairs."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
from PIL import Image

from loaded_reference import OUT, PROTOCOL, Pair, archive, fitted
from loaded_results import arrays, clean_window


def profiles():
    fit = fitted()
    edges = np.linspace(.125, 2., 16)
    curves = {key: [] for key in ("Scanned oil", "Earlier engine", "Preferred colors")}
    for i in fit["reserved_ids"]:
        ref = arrays(OUT / "photographs" / f"{i:02d}.npz")
        sims = {k: arrays(OUT / k / "2x" / f"{i:02d}.npz") for k in ("before", "after")}
        for k in ("before", "after"):
            for s in ([1,4] if i in PROTOCOL["first_registration_examples"] else [1]):
                sims[f"{k}-{s}x"] = arrays(OUT / k / f"{s}x" / f"{i:02d}.npz")
        totals = {k: [] for k in curves}
        signals = dict(zip(curves, [ref["wake"], sims["before"]["wake"], sims["after"]["wake"]]))
        for low, high in zip(edges[:-1], edges[1:]):
            mask, _ = clean_window(ref, sims, low, high, .04)
            for k, sig in signals.items():
                totals[k].append(float(np.clip(sig[mask], 0, 1).mean()))
        for k in curves:
            curves[k].append(totals[k])
    return .5 * (edges[:-1] + edges[1:]), {k: np.asarray(v) for k,v in curves.items()}


def main():
    index = PROTOCOL["first_registration_examples"][0]
    fit = fitted()
    with archive() as z:
        pair = Pair(z, index, fit["source_widths"])
    track = pair.wake_xy[(pair.distance >= -.8) & (pair.distance <= 1.7)]
    x0, y0 = np.floor(track.min(axis=(0,1)) - 2).astype(int)
    x1, y1 = np.ceil(track.max(axis=(0,1)) + 2).astype(int)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(pair.size[0],x1), min(pair.size[1],y1)
    fig = plt.figure(figsize=(13.0, 9.2), facecolor="#faf9f5")
    grid = fig.add_gridspec(3, 4, height_ratios=[2.3, 1.18, 1.35],
                            left=.065, right=.97, bottom=.1, top=.89, wspace=.13, hspace=.24)
    fig.text(.065,.955,"A loaded red brush crosses wet blue",size=22,weight="bold",ha="left")
    fig.text(.065,.918,"Princeton RealBrush oil overlap 14   ·   Same annotated paths in all four views",
             size=12,color="#51595a",ha="left")
    columns = [("Scanned oil","photographs"),("Earlier engine","before/2x"),
               ("Preferred colors","after/2x"),("Bizarro’s brush","bizarro")]
    for col,(title, folder) in enumerate(columns):
        frame = np.asarray(Image.open(OUT / folder / f"{index:02d}-crossing.png").convert("RGB"))
        assert frame.shape[:2] == pair.size[::-1]
        ax = fig.add_subplot(grid[0,col])
        ax.imshow(frame, interpolation="nearest")
        ax.add_patch(Rectangle((x0,y0),x1-x0,y1-y0,fill=False,lw=1.2,edgecolor="#535957"))
        ax.set_title(title, fontsize=12, pad=7)
        ax.axis("off")
        detail = fig.add_subplot(grid[1,col])
        detail.imshow(frame[y0:y1,x0:x1],interpolation="bilinear")
        detail.axis("off")
    x, curves = profiles()
    ax = fig.add_subplot(grid[2,:3], facecolor="none")
    colors = ["#222626","#8f7855","#285aaa"]
    for (label, values), color in zip(curves.items(), colors):
        ax.plot(x,values.mean(axis=0),color=color,lw=2.2,label=label)
    ax.set(xlabel="Distance past the blue stripe in receiver brush widths", ylabel="Blue color signal",ylim=(0,.55))
    ax.grid(axis="y",lw=.6,color="#cfcec7")
    ax.spines[["top","right"]].set_visible(False)
    ax.legend(loc="lower left",ncol=3,frameon=False,fontsize=9)
    legend = fig.add_subplot(grid[2,3])
    legend.axis("off")
    legend.text(0,.99,"All 13 reserved crossings",va="top",size=11,weight="bold",transform=legend.transAxes)
    legend.text(0,.78,"The lines average only\nlocations where the ground\nwas clear before the crossing.\n\nThe color scale assigns 0 to\npaper and unblended red,\nand 1 to the blue donor.",va="top",size=10,
                color="#454b4c",linespacing=1.35,transform=legend.transAxes)
    fig.savefig(OUT / "Loaded-oil-crossing.png", dpi=165, facecolor=fig.get_facecolor())
    plt.close(fig)


if __name__ == "__main__":
    main()
