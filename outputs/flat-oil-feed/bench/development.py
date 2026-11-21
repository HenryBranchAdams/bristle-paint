"""Select material delivery settings on the eight development donors before replaying the crossings."""
import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np

from experiment import (DESIGN, OUT, Pair, archive, donor_profile, engine, fitted,
                        registered_frame, save, sha, smudges, study)


def run(raw):
    if raw:
        smudges.ARCHIVE = raw
    fit = fitted()
    assert DESIGN["development_ids"] == fit["training_ids"]
    options = [None] + [dict(wet_length_widths=l, recharge_seconds=t) for l,t in
                        product(DESIGN["wet_length_widths"], DESIGN["recharge_seconds"])]
    rows = [dict(feed=opt, by_mark={}) for opt in options]
    with archive() as z:
        for index in fit["training_ids"]:
            pair = Pair(z, index, fit["source_widths"])
            prof, target = donor_profile(pair, pair.photo)
            for row in rows:
                doc = study(pair, fit, 2, row["feed"])
                with engine.Engine(doc) as brush:
                    for action in doc["actions"][:2]:
                        brush.apply(action)
                    rgb = registered_frame(brush, pair, 2)
                    assert abs(brush.stats()["balance_error"]) < 4e-6*brush.stats()["supplied"]
                row["by_mark"][index] = float(np.mean((prof(rgb) - target)**2))
    for row in rows:
        row["mse"] = float(np.mean(list(row["by_mark"].values())))
    best = min(rows[1:], key=lambda r:r["mse"])
    correction = Path(__file__).with_name("exterior-control.json")
    frozen = json.loads(correction.read_text())["frozen_feed"]
    picked = next(row for row in rows if row["feed"] == frozen)
    save(OUT / "development.json", dict(kernel=engine.NATIVE_ID, protocol_sha256=sha(Path(__file__).with_name("protocol.json")),
         exterior_control_sha256=sha(correction),ids=fit["training_ids"], selected=frozen, best_on_current_grid=best["feed"],
         original_rms=float(np.sqrt(rows[0]["mse"])), selected_rms=float(np.sqrt(picked["mse"])), options=rows))
    print(frozen, np.sqrt(rows[0]["mse"]), np.sqrt(picked["mse"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    run(parser.parse_args().archive)
