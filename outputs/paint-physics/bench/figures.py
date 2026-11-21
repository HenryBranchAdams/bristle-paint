"""Render the measured and virtual stroke profiles on their respective vertical scales."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


INK, BLUE, COPPER = "#24343e", "#246581", "#a85936"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK,
                     "ytick.color": INK, "axes.edgecolor": "#a6b4b8", "savefig.facecolor": "white"})


def records(path):
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def draw(fig, target):
    fig.savefig(target, dpi=175)
    plt.close(fig)


def profiles(root):
    e = root / "evidence"
    measured = records(e / "ranquet-profiles.csv")
    simulation = records(e / "engine-profiles.csv")
    reports = json.loads((e / "physical-reference.json").read_text())["ranquet"]
    fig, axes = plt.subplots(2, 3, figsize=(12.6, 7.2), sharex=True, sharey="row")
    fig.subplots_adjust(left=.092, bottom=.17, right=.975, top=.77, hspace=.94, wspace=.18)
    fig.text(.033, .937, "What a flat brush leaves behind", fontsize=24, weight="bold")
    fig.text(.034, .884, "Cross-sections sampled every 0.05 mm. Each row has its own vertical units.", fontsize=12)
    fig.text(.034, .813, "Measured  /  Ultramarine formulations on hot-press paper", weight="bold", fontsize=12)
    fig.text(.034, .493, "Simulated  /  One brushload at three distances along a 150 mm stroke", weight="bold", fontsize=12)
    for ax, report, name in zip(axes[0], reports, ("Oil alone", "Protein-coated pigment", "Egg-yolk capillary network")):
        r = [row for row in measured if row["formulation"] == report["formulation"]]
        x = np.asarray([float(t["distance_mm"]) - 15 for t in r])
        y = [float(t["profile_ordinate_um"]) for t in r]
        ax.plot(x, y, color=BLUE, lw=1.1)
        ax.set_title(name, loc="left", fontsize=11, pad=2)
        ax.text(.02, .89, f"Published Rz  {report['reported_Rz_um']} ± {report['Rz_sd_um']} µm",
                fontsize=9, transform=ax.transAxes)
        ax.set_ylim(0, 540)
    for ax, station in zip(axes[1], (10, 75, 140)):
        r = [row for row in simulation if row["seed"] == "2026" and row["pixels_per_unit"] == "4"
             and int(row["along_stroke_mm"]) == station]
        x = [float(t["cross_stroke_mm"]) for t in r]
        y = [float(t["amount_per_area"]) for t in r]
        ax.plot(x, y, color=COPPER, lw=1.1)
        ax.set_ylim(-.04, 2.3)
        ax.set_title(f"{station} mm from the start", loc="left", fontsize=11, pad=3)
        ax.set_xlabel("Transverse position (mm)")
    axes[0, 0].set_ylabel("Profile ordinate (µm)")
    axes[1, 0].set_ylabel("Paint per area\n(engine units)")
    for ax in axes.flat:
        ax.set_xlim(-15, 15)
        ax.set_xticks((-15, -10, -5, 0, 5, 10, 15))
        ax.yaxis.grid(True, alpha=.22)
    fig.text(.034, .068, "Published traces recentered on the midpoint of the plotted axis. Their positions along the laboratory strokes are unreported.", fontsize=9)
    fig.text(.034, .032, "Measured profiles adapted from Ranquet et al. (2023), Fig. 3b, CC BY 4.0. Simulation uses a nominal 15 mm flat and 20 mm/s.", fontsize=9)
    draw(fig, root / "Brushstroke-profiles.png")


def optical(root):
    data = records(root / "evidence/white-pigment-spectra.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.8), sharey=True)
    fig.subplots_adjust(left=.085, right=.975, bottom=.25, top=.69, wspace=.17)
    fig.text(.035, .89, "How much ground shows through white oil paint?", fontsize=19, weight="bold")
    fig.text(.035, .804, "Measured reflectance of unmixed paint on black and white backings", fontsize=11.5)
    for ax, pigment in zip(axes, ("Titanium white", "Chalk white")):
        group = [r for r in data if r["pigment"] == pigment]
        for label, color, style in (("white", BLUE, "-"), ("black", COPPER, "--")):
            rows = [r for r in group if r["backing"] == label]
            ax.plot([float(r["wavelength_nm"]) for r in rows], [float(r["reflectance"]) for r in rows],
                    label=label.capitalize() + " backing", color=color, linestyle=style, lw=2)
        ax.set(xlim=(400, 700), ylim=(0, 1), xlabel="Wavelength (nm)")
        ax.set_title(pigment, loc="left", fontsize=12)
        ax.yaxis.grid(True, alpha=.23)
    axes[0].set_ylabel("Reflectance")
    axes[1].legend(loc="upper right", frameon=False, fontsize=9)
    fig.text(.035, .089, "The archive gives a spectrum for each backing. Film thickness is unspecified.", fontsize=9.5)
    fig.text(.035, .041, "Data from Ruben Wiersma and collaborators, TU Delft Painting Tools and Dataset, OSF PGN28. Resampled at 1 nm. CC BY-NC-SA 4.0.", fontsize=8)
    draw(fig, root / "Paint-and-ground.png")


def topography(root):
    patch = np.load(root / "evidence/ji-center-10mm.npy", allow_pickle=False)
    grid = np.arange(201) * .05
    fig, (ax, section) = plt.subplots(1, 2, figsize=(10.4, 5), gridspec_kw={"width_ratios": [1, 1.35]})
    fig.subplots_adjust(left=.082, right=.965, top=.73, bottom=.25, wspace=.40)
    fig.text(.04, .91, "Ten millimetres of a real oil-painted surface", fontsize=19, weight="bold")
    fig.text(.04, .832, "Center of Ji et al.’s archived painting fgp1, sampled at 50 µm", fontsize=12)
    im = ax.imshow(patch, cmap="cividis", vmin=-200, vmax=300, extent=(-.025, 10.025, 10.025, -.025),
                   interpolation="nearest")
    ax.axhline(5, color="white", lw=1.1, linestyle="--")
    ax.set(xlabel="Across the map (mm)", ylabel="Down the map (mm)", xticks=[0, 5, 10], yticks=[0, 5, 10])
    bar = fig.colorbar(im, ax=ax, fraction=.048, pad=.05)
    bar.ax.set_title("µm", fontsize=9, pad=7)
    section.plot(grid, patch[100], color=BLUE, lw=1.2)
    section.axhline(0, color="#839499", lw=.8)
    section.set(xlim=(0, 10), xlabel="Across the map (mm)", ylabel="Relative surface height (µm)")
    section.set_title("Profile along the dashed line", loc="left", fontsize=11)
    section.yaxis.grid(True, alpha=.23)
    fig.text(.04, .10, "The authors removed large-scale support curvature before encoding the map. Zero is a local surface reference.", fontsize=9)
    fig.text(.04, .048, "Derived from Ji et al. (2021), OSF chj62, height_data/fgp1.png. The original brush path and load are unknown.", fontsize=8.5)
    draw(fig, root / "Real-surface.png")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("project", type=Path)
    root = p.parse_args().project
    profiles(root)
    optical(root)
    topography(root)
