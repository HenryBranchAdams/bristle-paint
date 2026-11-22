"""Separate microrelief and the ability of an old coat to accept a new tip deposit."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

import counterweight_tooth as painting
from counterweight_tooth_routes import inspect
from coat_pulses import FINE
from coated_material import MECHANISMS, instrument
from lift_gesture_replay import receiver_actions
from material_grid import regrid
from painted_surfaces import SURFACES, act, replay, setup
from wet_tile import Engine, NATIVE_ID, ROOT, save


OUT = ROOT / "outputs/paint-physics/evidence/film-grain"


def panel(images, path):
    width = next(iter(images.values())).shape[1]
    result = Image.new("RGB", (width, 82 * len(images)), "#f8f5ef")
    labels = ImageDraw.Draw(result)
    for i, ((layer, mode), rgb) in enumerate(images.items()):
        y = i * 82
        labels.text((8, y+3), f"{layer} / {MECHANISMS[mode]}", fill="#252321")
        result.paste(Image.fromarray(rgb[20:80]), (0, y+17))
    result.save(path)


def on_underpaint(args):
    from os import fork, waitpid, _exit
    doc, actions, _, roi = painting.document(args.archive, painting.CROP)
    if args.fast_pressure:
        doc["wet_rework"]["pressure_solver"] = "fast"
    with instrument() as lib, painting.engine.Engine(doc) as brush:
        prefix_revision = painting.PASSAGE[0] - 1
        for i, action in enumerate(actions[:prefix_revision], 1):
            brush.apply(action)
            if i % 100 == 0:
                print(f"Replayed {i} common actions", flush=True)
        prefix = painting.sha(painting.image_at(brush, roi))
        rows = {}
        for mode, name in enumerate(MECHANISMS):
            receipt = args.output / f"arm-{mode}.json"
            pid = fork()
            if pid == 0:
                try:
                    measured = painting.arm(lib, brush, str(mode), mode, actions, roi, args.output, "flat15",
                                            observe_stroke=inspect)
                    painting.write_report(receipt, measured)
                except BaseException:
                    import traceback
                    traceback.print_exc()
                    _exit(1)
                _exit(0)
            _, status = waitpid(pid, 0)
            if status:
                raise RuntimeError(f"{name} branch failed ({status})")
            rows[name] = json.loads(receipt.read_text())
            receipt.unlink()
            print(f"Completed {name}", flush=True)
    width, height = roi[2:]
    plate = Image.new("RGB", (width*2+18, (height+24)*2+10), "#eeeae3")
    labels = ImageDraw.Draw(plate)
    for mode, name in enumerate(MECHANISMS):
        x, y = mode%2*(width+6)+6, mode//2*(height+24)+5
        with Image.open(args.output / f"three-pulls-{mode}.png") as image:
            plate.paste(image, (x, y+16))
        labels.text((x, y), name, fill="#252321")
    plate.save(args.output / "underpaint.png")
    save(args.output / "underpaint.json", dict(native=NATIVE_ID, prefix_rgb=prefix, rows=rows,
                                                gesture_sha256=painting.GESTURE_SHA, brush_width_mm=3,
                                                fast_pressure=args.fast_pressure))


def controls(output, fast_pressure):
    reports = []
    doc, load, path, returns, width, span, rect, target = setup("prepared")
    if fast_pressure:
        doc["wet_rework"]["pressure_solver"] = "fast"
    context = (doc, load, path, returns, width, span, rect, target)
    light_path = dict(path, points=[[t, x, y, p*.20/.58, *attitude] for t, x, y, p, *attitude in path["points"]])
    light = (doc, load, light_path, returns, width, span, rect, target)
    fine_doc = regrid(dict(doc, actions=[path, *returns]), doc["canvas"]["pixels_per_unit"]*2)
    fine_path, *fine_returns = fine_doc["actions"]
    fine = (fine_doc, load, fine_path, fine_returns, width*2, [v*2 for v in span], tuple(v*2 for v in rect), target)
    for label, changes in (("stock sampling", ()), ("half movement step", FINE), ("25 µm", ())):
        rows, crossing = [], {}
        with instrument(changes) as lib:
            receiver = json.loads((ROOT/"studies/artist-flat.json").read_text())
            receiver.pop("leveling")
            if fast_pressure:
                receiver["wet_rework"]["pressure_solver"] = "fast"
            if label == "25 µm":
                receiver = regrid(receiver, 8)
            for mode in (0, 2, 3):
                with Engine(receiver) as brush:
                    for action in receiver["actions"][:4]:
                        brush.apply(action)
                    lib.test_relative_tooth(brush.handle, mode)
                    crossing[MECHANISMS[mode]] = [act(brush, action, None)[0] for action in
                                                   (receiver["actions"][4], *receiver_actions(receiver))]
                case_context = fine if label == "25 µm" else context
                for case, wipe in (("bare", "Loaded"), ("thin wet", "Loaded"), ("built filled", "Loaded"),
                                   ("built conforming", "Wipe left")):
                    row, _, _ = replay(case_context, case, mode, wipe=wipe)
                    rows.append(dict(case=case, wipe=wipe, mode=MECHANISMS[mode], **row))
                if label == "stock sampling":
                    row, _, _ = replay(light, "bare", mode, wipe="Even")
                    rows.append(dict(case="bare", wipe="Light even", mode=MECHANISMS[mode], **row))
        reports.append(dict(sampling=label, crossing=crossing, coats=rows))
        print(f"Completed {label}", flush=True)
    save(output / "controls.json", dict(native=NATIVE_ID, reports=reports, fast_pressure=fast_pressure))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--support", nargs="+", default=("prepared", "smooth"), choices=("prepared", "smooth"))
    parser.add_argument("--output", type=Path, default=OUT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--archive", type=Path, help="test the same rule on Counterweight's accumulated paint")
    mode.add_argument("--controls", action="store_true", help="check the loaded brush, wet carry, and sampling")
    parser.add_argument("--fast-pressure", action="store_true", help="use the saved fast pressure profile")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.archive:
        on_underpaint(args)
        return
    if args.controls:
        controls(args.output, args.fast_pressure)
        return
    rows = []
    picks = (0, 1, 2, 3)
    with instrument():
        for support in args.support:
            context = setup(support)
            if args.fast_pressure:
                context[0]["wet_rework"]["pressure_solver"] = "fast"
            images = {}
            for layer in SURFACES:
                for mode in picks:
                    result, rgb, _ = replay(context, layer, mode)
                    rows.append(dict(support=support, layer=layer, mode=MECHANISMS[mode], **result))
                    if layer in ("bare", "thin wet", "built conforming") and mode in (0, 1, 3):
                        images[layer, mode] = rgb
                    first = result["first"]
                    print(support, layer, MECHANISMS[mode], first["total"]["deposited"],
                          first["new_paint"]["late"]["runs"]["median"], flush=True)
            panel(images, args.output / f"{support}.png")
    save(args.output / "comparison.json", dict(native=NATIVE_ID, rows=rows, fast_pressure=args.fast_pressure))


if __name__ == "__main__":
    main()
