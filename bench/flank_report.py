"""Plot the registered oil comparisons and summarize the separate transport checks."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from scan_flanks import COLOR, OUT, Pair, archive, fitted, read, save, smudges, strips


def summarize(rows):
    usable = [r for r in rows if r["registration"]["status"] == "interior"]
    fits = [fit for r in usable for key, fit in r["registration"]["fits"].items() if key != "pooled"]
    summary = dict(marks=[r["mark"] for r in usable],
        held_mae_unregistered=np.mean([f["held_identity_mae"] for f in fits]),
        held_mae_registered=np.mean([f["held_mae"] for f in fits]))
    for band in ("edge", "outer"):
        sides = [s[band] for r in usable for s in r["scan"].values()]
        assert all(s["samples"] for s in sides)
        cuts = {}
        for key in (".05", ".10", ".20"):
            threshold = str(float(key))
            readings = [s["red_controls"][threshold] for s in sides]
            cuts[threshold] = {}
            for metric in ("red_gain_fraction", "blue_change_with_red_gain", "blue_change_quiet_red"):
                values = [v[metric] for v in readings if v[metric] is not None]
                cuts[threshold][metric] = dict(sides=len(values), mean=np.mean(values))
        summary[band] = dict(sides=len(sides), red_controls=cuts,
            positive_blue=sum(s["signed_mean"]["pooled"] > 0 for s in sides),
            signed={k: np.mean([s["signed_mean"][k] for s in sides]) for k in ("identity","pooled","first_half","second_half")},
            absolute=np.mean([s["mean_absolute"]["pooled"] for s in sides]))
    return summary


def figure(raw, rows):
    smudges.ARCHIVE = raw
    ids = (14, 23)
    fig, axes = plt.subplots(2, 5, figsize=(13, 5.5), constrained_layout=True)
    for ax, title in zip(axes[0], ("Blue oil before", "Oil after crossing", "Sampled strips", "Current flat", "Wider flat, same load")):
        ax.set_title(title, fontsize=12)
    with archive() as z:
        for row, mark in enumerate(ids):
            pair = Pair(z, mark, fitted()["source_widths"])
            registration = next(r for r in rows if r["mark"] == mark)["registration"]
            dx, dy = registration["fits"]["pooled"]["shift_xy"]
            before = Image.fromarray(read(z, pair.name+"_before.png", "RGB", pair.size))
            before = before.transform(before.size, Image.Transform.AFFINE, (1,0,dx,0,1,dy),
                                      Image.Resampling.BILINEAR, fillcolor="white")
            bands = strips(pair)
            visible = np.concatenate([s["edge"] for s in bands.values()])
            lo, hi = visible.min(axis=0), visible.max(axis=0)
            centre = (lo+hi)/2
            radius = max((hi-lo).max()/2+12, 36)
            with Image.open(OUT/f"rework/2x/{mark}-crossing.png") as engine, Image.open(OUT/f"wide-receiver-{mark}.png") as revised:
                for ax, image in zip(axes[row], (before, pair.photo, pair.photo, engine, revised)):
                    ax.imshow(image, interpolation="nearest", extent=(0,pair.size[0],pair.size[1],0))
                    ax.set_xlim(centre[0]-radius, centre[0]+radius)
                    ax.set_ylim(centre[1]+radius, centre[1]-radius)
                    ax.set_xticks([])
                    ax.set_yticks([])
                    for spine in ax.spines.values():
                        spine.set_color("#c2c4c4")
            axes[row,0].set_ylabel(f"Stroke {mark}", fontsize=11)
            for name, color in (("outer","#dfab2c"), ("edge","#188c73")):
                for s in bands.values():
                    points = s[name]
                    axes[row,2].scatter(points[:,0], points[:,1], s=1.8, linewidths=0, c=color, alpha=.48)
    fig.suptitle("What changes beside the crossing?", fontsize=18, fontweight="bold")
    fig.supxlabel("Green samples follow the annotated brush sides. Gold samples lie farther out on the same cross-sections.",
                  fontsize=10)
    fig.savefig(OUT/"Scanned-flanks.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    args = p.parse_args()
    rows = json.loads((OUT/"scan-flanks.json").read_text())["rows"]
    save(OUT/"flank-summary.json", summarize(rows))
    figure(args.archive, rows)
