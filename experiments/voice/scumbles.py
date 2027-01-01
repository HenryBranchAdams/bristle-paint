"""Two lean scumbles. Freeze the pose and separate new colour from lifted blue."""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np

from .metrology import _FORMAT, SCALES, average, samples, write

SEEDS = (683037362, 1711725430)


def run(t, scale):
    layers = []

    def see(p):
        def field(tube):
            return np.array(p.surface(tube)).reshape(p.height, p.width)
        layers.append((field("blue"), field("red") + field("white")))

    ledger, (_, _, strip) = t.run(scale, _FORMAT, observe=see)
    ground, first, last = layers
    # Keep both signs. Some blue moved without leaving the canvas.
    maps = dict(ground=ground[0], charge=first[1], excavated=ground[0]-first[0],
                carried=last[1]-first[1], return_blue=first[0]-last[0])
    rows = dict(seed=t.seed, amount=t.amount, tooth=t.tooth, pitch_um=120/scale,
                supply_nl=ledger["supply_ul"]*1000, held_nl=ledger["held_ul"]*1000,
                net_pct=ledger["net_pct"], net2_pct=ledger["second_pct"],
                balance_nl=1000*ledger["balance_ul"])
    return rows, maps, strip


def compare(t, scales):
    reference = None
    for scale in sorted(scales, reverse=True):
        row, maps, gate = run(t, scale)
        if reference is None:
            reference = maps
        nl = row["pitch_um"]**2 / 1e6
        for name, z in maps.items():
            target = average(reference[name], z.shape)
            err = np.abs(z - target)
            row[name+"_nl"] = nl*z.sum(dtype=np.float64)
            row[name+"_total_variation_nl"] = nl*np.abs(z).sum(dtype=np.float64)
            row[name+"_l1_nl"] = nl*err.sum()
            if name == "charge":
                row["strip_nl"] = nl*z[gate].sum(dtype=np.float64)
                row["strip_l1_nl"] = nl*err[gate].sum()
                row["strip_max_error_um"] = np.max(err[gate])
        print(t.seed, t.amount, t.tooth, row["pitch_um"],
              *[round(row[q], 6) for q in ("supply_nl","charge_nl","excavated_nl","excavated_l1_nl",
                                           "strip_nl","strip_l1_nl","strip_max_error_um")], flush=True)
        yield row


def main():
    c = argparse.ArgumentParser(description=__doc__)
    c.add_argument("--out", type=Path, default=Path("work/voice/bench/scumbles.csv"))
    c.add_argument("--scales", type=int, nargs="+", default=(*SCALES, 30))
    a = c.parse_args()
    rows = []
    for t in samples(182770,63):
        if t.seed in SEEDS:
            for case in (t, replace(t, tooth=0), replace(t, amount=.85)):
                rows.extend(compare(case,a.scales))
                write(a.out, rows)


if __name__ == "__main__":
    main()
