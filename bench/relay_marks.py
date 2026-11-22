"""Measure visible tracks from a 1 µm exterior pressure-relay cutoff."""
import argparse
import json
from pathlib import Path

from curved_contact import ARMS, CASES, curved_path, draw_plate, first_pull, gesture, prepared_fixture
from contact_delivery import start
from flick_loading import stocks
from PIL import Image
from second_pull import image_at
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    report = {}
    for finer in (False, True):
        spec, paint = prepared_fixture("prepared", finer)
        width = spec["brushes"]["flat"]
        load, command, *receivers = spec["actions"]
        pitch = "25um" if finer else "50um"
        with Engine(spec) as brush:
            brush.apply(dict(load, amount=.36))
            target = stocks(brush).sum()
        rows, plate = {}, []
        for (case, pressure), lean in zip(CASES, (.82, -.82), strict=True):
            action, arc, angles = curved_path(command, width, pressure, ARMS[2], lean)
            scale = None
            rows[case] = {}
            for name, threshold in (('Current', 0.), ('1 µm relay threshold', 1.)):
                doc = dict(spec, wet_rework=dict(spec["wet_rework"], min_conducting_film_um=threshold))
                with Engine(doc) as brush:
                    start(brush, load, case, target)
                    result, first, scale = first_pull(brush, action, arc, angles, paint, scale)
                    images, follow = [], []
                    for receiver in receivers:
                        cy = round(receiver["points"][0][2])
                        pad = round(.82 * width)
                        clip = (0, cy-pad, min(brush.width, round(receiver["points"][-1][1] + .5 * width)), 2*pad)
                        brush.apply(gesture(receiver, pressure))
                        follow.append(dict(brush.stats()["last_stroke"], balance=check_ledger(brush)[1]))
                        images.append(Image.fromarray(image_at(brush,clip)))
                    result["next_pulls"] = follow
                    rows[case][name] = result
                plate.append((case, name, first, *images))
        report[pitch] = rows
        draw_plate(plate, output/f"{pitch}.png")
    (output/"relay-marks.json").write_text(json.dumps(dict(kernel=NATIVE_ID, rows=report), indent=2)+"\n")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
