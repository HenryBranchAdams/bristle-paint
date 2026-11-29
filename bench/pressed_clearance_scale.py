"""Check swept pressed-return pickup across material pitch and on a painting."""

import argparse
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryFile

import numpy as np
from PIL import Image, ImageDraw

from depletion_pressure_order import oil_fast, write_study
from local_return import EXPORT, HOOKS, kernel
from pressed_clearance import (
    DETAIL, REFINEMENT, RULES, TAG_EXPORT, WHOLE, bind_diagnostics, difference,
    hash_arrays, plate, run, snapshot, study,
)
from restart import capture_paint_state, restore_paint_state
from shoreline_contact import read_study
from support_handoff import check_ledger, surface
from wet_tile import Engine, NATIVE_ID, ROOT

RADII = (1.5, 2., 2.5)
PANEL_CASES = (("prepared", "reverse"), ("smooth", "lean"),
               ("prepared", "straight"), ("prepared", "lift"))
PAINTING = ROOT / "paintings/last-tack/revision-30/study.json.gz"
TURN_MS, RESUME_MS = 124, 191
PAINT_CROP = (302, 103, 102, 104)
ACCESS_EXPORT = """
extern "C" void trial_open_current_mark(Engine *e, int tool) {
    if(e->revisit.empty()) e->revisit.resize(e->canvas.size());
    for(size_t i=0;i<e->canvas.size();++i) {
        Cell &c=e->canvas[i];
        if(c.contact!=e->stroke_number || c.pass.amount<=0) continue;
        e->expose(c,e->last_sample_time,c.last_touch,e->brushes[tool].width,false,true);
        e->revisit[i].promoted=true;
    }
}
"""


def magnify(box, scale):
    return tuple(value * scale for value in box)


def panel(lib, pitch, refined, out):
    rows = {}
    for support, gesture in PANEL_CASES:
        doc = oil_fast(study(support))
        radii = RADII if gesture in ("reverse", "lean") else (2.,)
        base, frames = run(lib, doc, gesture, "bare", RULES["starter"], grid=200 // pitch)
        controls = {"starter": base}
        views = {"Oil-fast": frames}
        for radius in radii:
            row, probe = run(lib, doc, gesture, "bare", RULES["swept and pinned"],
                             grid=200 // pitch, guard_scale=radius)
            assert row["prefix_sha256"] == base["prefix_sha256"]
            row["whole"] = difference(probe[0], frames[0], magnify(WHOLE, 50 // pitch))
            row["turn_crop"] = difference(probe[0], frames[0], magnify(DETAIL, 50 // pitch))
            controls[str(radius)] = row
            if pitch == 50 and not refined and gesture == "reverse":
                views[f"Guard radius {radius:g}x"] = probe
        if gesture == "straight":
            assert all(row["trail_pickup"] == 0 and row["clean_prints"] == [0, 0]
                       for row in controls.values())
        rows[f"{support}-{gesture}"] = controls
        if len(views) > 1:
            image = plate(views, "1 mm pressed reversal on prepared ground",
                          legend="Native RGB and relief. Black = 0, white = 100 micrometres above local ground.")
            image.save(out / "panel-return.png")
        print(pitch, refined, gesture, [round(v["trail_pickup"], 3) for v in controls.values()], flush=True)
    return rows


def painting_document():
    original = read_study(PAINTING)
    actions = original["actions"][:32]
    assert all("donor_color" not in action for action in actions)
    isolated = [{k: v for k, v in action.items() if k != "tracer"} for action in actions]
    mark = isolated[29]
    assert mark["op"] == "stroke" and mark["points"][3][:4] == [124, 378, 131, .32]
    mark["points"] = mark["points"][:4] + [
        [RESUME_MS, 372, 149, .45, 67, 0],
        *[[time + 92, *pose] for time, *pose in mark["points"][4:]],
    ]
    return original, dict(original, actions=isolated)


def painted_turn(lib, brush, stroke, following, mode):
    lib.trial_arrivals(brush.handle, False)
    lib.trial_guard_scale(brush.handle, 2.)
    lib.trial_guard_parts(brush.handle, RULES["swept and pinned"][1])
    lib.trial_return(brush.handle, False, True, -1)
    brush.tracer_in_use = True
    assert check_ledger(brush, "plane")[0] == 0
    turn_prefix = []
    at_resume = []

    def observe(ms):
        if ms == TURN_MS:
            prefix = hash_arrays(*snapshot(brush), surface(brush, "amount"), brush.hair_states("plane"))
            tag = lib.trial_tag_active_pass(brush.handle)
            assert tag > 0 and check_ledger(brush, "plane")[0] == 0
            assert prefix == hash_arrays(*snapshot(brush), surface(brush, "amount"), brush.hair_states("plane"))
            turn_prefix.append((prefix, tag))
            lib.trial_return(brush.handle, mode == "swept", True, -1)
            if mode == "open":
                lib.trial_open_current_mark(brush.handle, brush.brushes["plane"])
        if ms == RESUME_MS:
            stages = (ct.c_double * 10)()
            lib.trial_read_access(brush.handle, stages)
            at_resume.append(dict(zip(("tested", "older_coat", "reachable", "pickup_footprint", "room", "picked"),
                                      map(int, stages[:6]), strict=True)))
            lib.trial_return(brush.handle, False, True, -1)

    brush.apply(stroke, observer=observe, interval_ms=.1)
    [(prefix, tag)] = turn_prefix
    held, residual = check_ledger(brush, "plane")
    stats = brush.stats()["tracer"]
    marks = [snapshot(brush)]
    later = []
    for action in following:
        brush.apply(action)
        left, error = check_ledger(brush, "plane")
        transport = brush.stats()["tracer"]
        later.append(transport["last_deposited"] - transport["last_picked_up"])
        assert abs(held - left - sum(later)) < .001
        residual = max(residual, error)
        marks.append(snapshot(brush))
    counts = (ct.c_size_t * 16)()
    lib.trial_read_clearance(brush.handle, counts)
    return dict(turn_prefix=prefix, tagged_at_turn=tag, pickup=stats["last_picked_up"], held=held,
                later_net_tag=later, promotions=lib.trial_promotions(brush.handle), access=at_resume[0],
                clearance_evaluations=list(counts), error=residual), marks


def painting_run(lib, original, doc, out, refined):
    actions = doc["actions"]
    with Engine(original) as brush:
        for action in original["actions"][:29]:
            brush.apply(action)
        expected = hash_arrays(*snapshot(brush), surface(brush, "amount"))
    rows, frames = {}, {}
    with TemporaryFile() as checkpoint, Engine(doc) as prefix:
        for action in actions[:29]:
            prefix.apply(action)
        assert expected == hash_arrays(*snapshot(prefix), surface(prefix, "amount"))
        tracer = capture_paint_state(prefix, checkpoint)
        for label in ("starter", "swept", "open"):
            with Engine(doc) as brush:
                checkpoint.seek(0)
                restore_paint_state(brush, checkpoint, tracer)
                rows[label], frames[label] = painted_turn(lib, brush, actions[29], actions[30:], label)
    assert len({row["turn_prefix"] for row in rows.values()}) == 1
    x, y, w, h = PAINT_CROP
    box = (x, y, x + w, y + h)
    rows["appearance"] = dict(
        whole=difference(frames["swept"][-1], frames["starter"][-1], (0, 0, 600, 300)),
        native=difference(frames["swept"][-1], frames["starter"][-1], box),
    )
    rows["stock_rgb"] = sha256(frames["starter"][-1][0]).hexdigest()
    rows["stock_height"] = hash_arrays(frames["starter"][-1][1])
    if not refined:
        sheet = Image.new("RGB", (600, 328), "#f3ecdd")
        draw = ImageDraw.Draw(sheet)
        for index, label in enumerate(("starter", "swept")):
            rgb, height = frames[label][-1]
            px = index * 300
            draw.text((px + 8, 6), "Oil-fast" if label == "starter" else "Swept clearance trial", fill="black")
            sheet.paste(Image.fromarray(rgb).resize((300, 150), Image.Resampling.BOX), (px, 26))
            sheet.paste(Image.fromarray(rgb[y:y+h, x:x+w]), (px + 35, 206))
            relief = np.rint(255 * np.clip(height[y:y+h, x:x+w] / 100, 0, 1)).astype(np.uint8)
            sheet.paste(Image.fromarray(relief), (px + 151, 206))
        draw.text((9, 184), "Native color and paint height at the sail. Relief uses 0 to 100 micrometres.", fill="black")
        sheet.save(out / "last-tack-return.png")
    return rows


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    original, doc = painting_document()
    report = {"kernel": NATIVE_ID, "panel": {}, "painting": {}}
    for refined in (False, True):
        name = "half-step" if refined else "stock-step"
        with kernel(EXPORT + TAG_EXPORT + ACCESS_EXPORT, HOOKS + (REFINEMENT if refined else ())) as lib:
            bind_diagnostics(lib)
            lib.trial_open_current_mark.argtypes = [ct.c_void_p, ct.c_int]
            lib.trial_open_current_mark.restype = None
            report["panel"][name] = {str(pitch): panel(lib, pitch, refined, out) for pitch in (50, 25)}
            report["painting"][name] = painting_run(lib, original, doc, out, refined)
    path = out / "last-tack-return.json"
    png = out / "last-tack-stock.png"
    write_study(path, doc)
    subprocess.run([sys.executable, ROOT / "paint.py", "render", path, png],
                   check=True, stdout=subprocess.DEVNULL)
    with Image.open(png) as render:
        assert sha256(render.convert("RGB").tobytes()).hexdigest() == report["painting"]["stock-step"]["stock_rgb"]
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output.resolve())
