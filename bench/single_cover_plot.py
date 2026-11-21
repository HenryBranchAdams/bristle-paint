"""Plot signed donor exchange on an uncovered film beside the whole-stroke check."""
import json

import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
import numpy as np

from single_cover import OUT


def main():
    fields = np.load(OUT / "net-pickup-mg.npz")
    crossings = json.loads((OUT / "crossings.json").read_text())["rows"]
    fig = plt.figure(figsize=(10.3, 4.9), layout="constrained")
    grid = fig.add_gridspec(1, 3, width_ratios=[1, 1, 1.65])
    maps = [fig.add_subplot(grid[0, i]) for i in (0, 1)]
    norm = TwoSlopeNorm(vmin=-.12, vcenter=0, vmax=.95)
    for ax, mode, title in zip(maps, (False, True), ("Previous pickup", "Workable layers")):
        data = fields[f"empty_x4_{mode}"] * 1000
        image = ax.imshow(data, cmap="RdBu", norm=norm, origin="lower",
                          extent=[0, 55, 0, 15], interpolation="nearest")
        ax.set(xlim=(4, 10), ylim=(3.2, 15), xlabel="Across (mm)", title=title)
        ax.set_yticks([4.8, 10, 14])
        for y in (4.8, 10):
            ax.axhline(y, linestyle=":", color=".4", linewidth=.9)
    maps[0].set_ylabel("Along stroke (mm)")
    bar = fig.colorbar(image, ax=maps, location="bottom", shrink=.86, ticks=[-.12, 0, .25, .5, .95])
    bar.set_label("Net blue removed (µg per 0.2 mm square)")
    ax = fig.add_subplot(grid[0, 2])
    for i, color in enumerate(("#18588e", "#a34828")):
        for mode, style in ((False, "--"), (True, "-")):
            wet = sorted((r for r in crossings if r["case"]=="wet" and r["workable"]==mode),
                         key=lambda r: r["scale"])
            ax.plot([r["scale"] for r in wet], [1000*r["prints_mg"][i] for r in wet],
                    style, color=color, marker="o", label=f"Print {i+1}, {'workable' if mode else 'previous'}")
    ax.set(title="Two prints after overpainting", xlabel="Replay grid", ylabel="Blue on clean print (µg)",
           xticks=[1, 2, 4], xticklabels=["1×", "2×", "4×"], ylim=(0, 5.2))
    ax.grid(axis="y", alpha=.2)
    ax.legend(frameon=False, fontsize=8)
    fig.savefig(OUT / "Blue-pickup.png", dpi=170)
    plt.close(fig)


def profile_plot():
    data = json.loads((OUT / "stripe-depth.json").read_text())
    section = data["section"]
    fig, (profile, pickup) = plt.subplots(1, 2, figsize=(9.3, 3.6),
                                           width_ratios=(2, 1), layout="constrained")
    for key, label, color in (("fine", "0.05 mm cells", "#174f78"),
                              ("fine_averaged_0.2_mm", "Same film averaged over 0.2 mm squares", "#cb7136")):
        profile.step(section["x_mm"], section["thickness_um"][key], where="mid",
                     color=color, lw=1.5, label=label)
    profile.set(xlabel="Across the blue stroke (mm)", ylabel="Mobile blue thickness (µm)",
                title="Section at 7.525 mm along the pull")
    profile.legend(loc="lower center", bbox_to_anchor=(.5, 1.13), frameon=False, fontsize=8)
    rows = {r["profile"]: r for r in data["matched_mass_replays"]}
    keys = ["fine", "fine_averaged_0.2_mm", "coarse"]
    bars = pickup.bar(["Fine", "Averaged", "Coarse"], [rows[k]["removed_mg"] for k in keys],
                      color=["#174f78", "#cb7136", "#747b80"])
    pickup.bar_label(bars, fmt="%.3f", padding=3)
    pickup.set(title="Blue carried away", ylabel="Donor on red brush (mg)", ylim=(0, 1.65))
    fig.savefig(OUT / "Stripe-depth.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    main()
    profile_plot()
