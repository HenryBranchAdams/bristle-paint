"""Replay the frozen lift on the first reserved mark at three material-grid scales."""
import argparse
import json
from pathlib import Path

import numpy as np
from lift_inputs import OUT, OLD, experiment, fit, save, smudges, trial


def main(archive):
    protocol = json.loads(OLD.read_text())
    predicted = json.loads((OUT / "predict.json").read_text())
    mark = predicted["rows"][0]["mark"]
    smudges.ARCHIVE = archive
    scales = {}
    with experiment.archive() as z:
        sheet = np.asarray(smudges.read_image(z, protocol["group"] + ".png", "RGB"), dtype=float)
        parameters = fit(z, protocol, sheet)
        for scale in (1, 2, 4):
            row, _ = trial(z, sheet, dict(protocol, scale=scale), parameters, mark,
                           [(1, 0), predicted["selected"]])
            scales[scale] = row["trials"]
    for check, previous in zip(scales[4], predicted["rows"][0]["trials"]):
        assert check["score"] == previous["score"]
    save(OUT / "scales.json", dict(mark=mark, selected=predicted["selected"],
                                   kernel=predicted["kernel"], protocol=predicted["protocol"], scales=scales))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    main(parser.parse_args().archive)
