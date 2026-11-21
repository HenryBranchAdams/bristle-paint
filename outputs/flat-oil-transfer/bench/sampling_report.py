"""Compare how a receiving stroke depends on input sample rate at three canvas resolutions."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import ScalarFormatter
import numpy as np


def load_comparisons(folder):
    modes = {"ordinary": "extended", "prepared_120hz": "clock120"}
    comparisons = {"regular": {}, "irregular": {}}
    for mode, directory in modes.items():
        for gesture in comparisons:
            by_scale = {}
            for scale in (1, 2, 4):
                if gesture == "regular":
                    report = json.loads((folder / directory / f"sampling-{scale}x.json").read_text())
                    trials, frequency = report["trials"], "rate_hz"
                    if report["reference_hz"] != 3840:
                        raise ValueError("The regular sweep must include the 3840 Hz reference")
                else:
                    report = json.loads((folder / f"irregular-{scale}x.json").read_text())
                    trials, frequency = report["results"][mode], "nominal_input_hz"
                by_scale[str(scale)] = [
                    {"input_hz": trial[frequency],
                     "material_difference_pct": 100 * trial["relative_downstream_material_l1"],
                     "visible_edge_disagreement_pct": 100 * trial["four_count_edge_disagreement"]}
                    for trial in trials]
            comparisons[gesture][mode] = by_scale
    return comparisons


def draw(folder, comparisons):
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 5.0), sharey=True)
    fig.subplots_adjust(left=.086, right=.978, bottom=.24, top=.73, wspace=.13)
    fig.text(.086, .925, "How much does sampling the gesture change the paint?",
             fontsize=17, weight="semibold")
    fig.text(.086, .854, "Difference in deposited donor paint, compared with a 3,840 Hz recording of the same motion.",
             fontsize=10.3, color="#364353")
    styles = (("ordinary", "Original samples", "#8d402b", "o"),
              ("prepared_120hz", "Prepared at 120 Hz", "#176779", "s"))
    for ax, gesture, title in zip(axes, ("regular", "irregular"),
                                  ("Regularly sampled crossing", "Second crossing with jitter and dropped samples")):
        ax.set_title(title, loc="left", fontsize=11, weight="semibold", pad=11)
        for mode, label, color, marker in styles:
            by_scale = comparisons[gesture][mode]
            hz = [item["input_hz"] for item in by_scale["2"]]
            values = np.array([[item["material_difference_pct"] for item in by_scale[n]] for n in ("1", "2", "4")])
            ax.fill_between(hz, values.min(axis=0), values.max(axis=0), color=color, alpha=.15, lw=0)
            ax.plot(hz, values[1], label=label, color=color, marker=marker, markersize=4.4, lw=2)
        ax.set_xscale("log")
        ax.set_xticks((15, 60, 240, 960, 3840) if gesture == "regular" else (73, 137, 257, 413))
        ax.xaxis.set_major_formatter(ScalarFormatter())
        ax.minorticks_off()
        ax.set_ylim(-.28, 11)
        ax.set_xlabel("Input samples per second", labelpad=7)
        ax.grid(axis="y", color="#d8dfe4", lw=.8)
        ax.set_axisbelow(True)
        ax.spines[["right", "top"]].set_visible(False)
    axes[0].set_ylabel("Donor paint difference (%)", labelpad=8)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower left", bbox_to_anchor=(.075,.065),
               ncol=2, fontsize=9.5, frameon=False)
    fig.text(.086, .048, "Lines show the 2× canvas. Shaded bands span 1×, 2× and 4×. Each replay mode has its own high-rate reference.",
             color="#364353", fontsize=9)
    fig.savefig(folder / "Gesture-sampling.png", dpi=160, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    comparisons = load_comparisons(folder)
    draw(folder, comparisons)
    summary = dict(reference_hz=3840, scales=[1, 2, 4],
                   metric="Sum of absolute cell-by-cell donor differences in the receiving region, divided by reference donor there.",
                   comparisons=comparisons)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
