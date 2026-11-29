"""Run the straight brayer's material panel and a matched oil-paint passage."""
import argparse
from hashlib import sha256
import json
from math import fsum, isclose, nextafter, tau
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from blade_profiles import document
from brayer_trial import Brayer, SOURCE, fingerprint, native
from engine import ENGINE_ID, NATIVE_ID, Engine, png
from relief_replay import write_archive
from restart import capture_paint_state, restore_paint_state
from texture_replay import f32le


ROLLER = dict(width_px=40, radius_px=64 / tau, sectors=64, capacity=240,
              compliance_um=100, axle_degrees=90)
CROP = (34, 126, 410, 76)
LIGHT = dict(azimuth_deg=315, elevation_deg=24, ambient=.35)


def roll(x0, x1, y, pressure=.64, duration=700):
    return dict(op="brayer_stroke", points=[[0, x0, y, pressure], [duration, x1, y, pressure]])


def charge(color, fill, **options):
    return dict(op="brayer_load", color=color, fill=fill, **options)


def paint_tool(op, tool, **options):
    return dict(op=op, tool=tool, **options)


def panel(set_paint=False):
    doc = document("card", 260, 188)
    doc["tools"]["blade"].update(width=15, depth=8)
    if set_paint is None:
        return doc, [charge("#8c362b", .9, sectors=[8,16], tracer=1),
                     roll(24, 154, 31),
                     dict(op="brayer_stroke", points=[[0,154,31,0], [130,24,83,0]]),
                     roll(24,88,83), roll(24,88,137), dict(op="brayer_wipe")]
    donor = [paint_tool("load", "blade", color="#315b86", amount=.9, tracer=1),
             paint_tool("stroke", "blade", points=[[0,74,22,.85,0],[370,74,84,.85,0]]),
             paint_tool("wipe", "blade")]
    if set_paint:
        donor.append(dict(op="wait", seconds=55))
    return doc, donor + [roll(18, 224, 53, .79), roll(24, 152, 131, .79)]


def painting(tool):
    """Salt on the Tide Gate. Freeze the same native underpainting in each arm."""
    doc = document("card", 480, 260)
    doc["canvas"]["paper"] = "#8c9792"
    doc["brushes"] = dict(flat=67, wall=44, edge=15, detail=6)
    doc["tools"]["blade"].update(width=40, depth=15, capacity=ROLLER["capacity"])
    doc["tools"]["sponge"] = dict(kind="sponge", width=40, depth=15, capacity=ROLLER["capacity"], pattern_seed=1438)
    prefix = []

    def brush(into, name, tint, fill, *paths):
        into.append(dict(op="load", brush=name, color=tint, amount=fill, tip_fraction=1, coat_fraction=.15))
        for path in paths:
            into.append(dict(op="stroke", brush=name, points=[
                [i * 145, x, y, pressure, angle] for i, (x, y, pressure, angle) in enumerate(path)]))

    brush(prefix, "flat", "#9fa9af", .84,
          [(-20,29,.42,90),(137,37,.70,90),(321,25,.59,90),(500,41,.45,90)],
          [(-18,78,.44,90),(140,71,.58,90),(335,71,.58,90),(503,61,.32,90)])
    brush(prefix, "wall", "#b4aca0", .74,
          [(-12,94,.48,90),(188,90,.61,90),(320,92,.62,90),(492,97,.49,90)])
    brush(prefix, "flat", "#51666a", .8,
          [(-20,236,.73,90),(165,238,.68,90),(320,242,.63,90),(500,227,.53,90)],
          [(-29,251,.70,90),(152,250,.66,90),(322,263,.38,90),(509,255,.22,90)])
    brush(prefix, "wall", "#694e49", .82,
          [(-18,126,.75,90),(109,129,.83,90),(267,123,.72,90),(499,134,.65,90)],
          [(-13,161,.83,90),(153,160,.77,90),(323,159,.75,90),(501,166,.74,90)])
    brush(prefix, "wall", "#524f4d", .95,
          [(-14,182,.84,90),(113,186,.82,90),(258,183,.79,90),(499,184,.75,90)],
          [(-12,200,.8,90),(167,193,.69,90),(340,201,.55,90),(504,199,.54,90)])
    brush(prefix, "edge", "#a17b65", .83,
          [(7,139,.63,82),(48,143,.78,79),(109,145,.68,85),(161,145,.23,85)],
          [(166,152,.31,77),(234,153,.76,81),(279,150,.72,87),(307,151,.20,85)],
          [(307,139,.29,85),(353,145,.82,85),(409,146,.78,83),(461,145,.41,85)])
    brush(prefix, "edge", "#967464", .82,
          [(26,155,.81,83),(52,156,.77,87),(113,158,.52,84),(150,160,.17,87)],
          [(190,161,.29,89),(243,168,.6,85),(337,163,.60,84),(376,165,.34,89)])
    prefix.append(dict(op="wait", seconds=55))

    tint, fill = "#d2c7b1", .88
    if tool == "brayer":
        comparison = [charge(tint, fill, tracer=1), roll(-16, 496, 153, .57, 1600), dict(op="brayer_wipe")]
    else:
        comparison = [paint_tool("load", tool, color=tint, amount=fill, tracer=1),
                      paint_tool("stroke", tool, points=[[0,-16,153,.57,90], [1600,496,153,.57,90]]),
                      paint_tool("wipe", tool)]

    suffix = []
    brush(suffix, "edge", "#363d3d", .84,
          [(130,91,.37,0),(128,126,.83,0),(123,182,.84,0),(120,210,.46,0)],
          [(343,84,.44,0),(341,121,.82,0),(340,170,.85,0),(342,217,.64,0)])
    brush(suffix, "detail", "#b8a184", .72,
          [(127,105,.21,0),(125,137,.52,0),(121,160,.42,0),(119,178,.10,0)],
          [(340,97,.26,0),(336,121,.48,0),(335,153,.45,0),(337,182,.29,0)])
    brush(suffix, "detail", "#8a9b98", .61,
          [(17,232,.10,92),(84,227,.41,89),(113,228,.32,92)],
          [(171,226,.13,87),(234,230,.39,87),(288,228,.27,91)],
          [(352,235,.19,92),(401,231,.30,89),(468,233,.14,92)])
    return doc, prefix + comparison + suffix, len(prefix) + 1


def trial_identity():
    sources = (SOURCE, SOURCE.with_suffix(".py"), Path(__file__))
    return sha256(b"\0".join(path.read_bytes() for path in sources)).hexdigest()


def study(doc, actions):
    return dict(format="bristle-brayer-study/1", engine=ENGINE_ID, roller=ROLLER,
                trial=trial_identity(), setup=doc, actions=actions)


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def run_study(plan, target):
    if (plan["format"], plan["engine"], plan["trial"]) != (
            "bristle-brayer-study/1", ENGINE_ID, trial_identity()):
        raise ValueError("the experimental study requires its recorded engine and bench source")
    visits = []
    passage = None
    with Engine(plan["setup"]) as e, Brayer(e, plan["roller"]) as brayer:
        for index, action in enumerate(plan["actions"], 1):
            measure_pass = index == plan.get("mark_at")
            if measure_pass:
                before = np.asarray(e.surface("amount", CROP)).astype(float)
                tagged_before = np.asarray(e.surface("tracer", CROP)).astype(float)
                incoming = visits[-1]
            if plan.get("capture") and measure_pass:
                capture(e, brayer, action, index, target / "rolling-native")
            else:
                brayer.apply(action)
            visits.append(brayer.ledger())
            if measure_pass:
                after = np.asarray(e.surface("amount", CROP)).astype(float)
                tagged_after = np.asarray(e.surface("tracer", CROP)).astype(float)
                delta = (after - before).reshape(CROP[3], CROP[2])
                tagged = (tagged_after - tagged_before).reshape(CROP[3], CROP[2])
                area = 1 / e.pixels_per_unit**2
                outgoing = visits[-1]
                offered = incoming["donor"]["supplied"]
                deposited = outgoing["donor"]["canvas"] - incoming["donor"]["canvas"]
                thirds = [dict(net_volume=float(piece.sum()) * area,
                               fresh_volume=float(tag.sum()) * area,
                               fresh_sites_above_2um=int(np.sum(tag > .05)), sites=piece.size)
                          for piece, tag in zip(np.array_split(delta, 3, axis=1),
                                                np.array_split(tagged, 3, axis=1), strict=True)]
                passage = dict(fresh_supply=offered, fresh_net_canvas=deposited,
                               fraction_of_supply_on_canvas=deposited / offered, crop_thirds=thirds)
        (target / "native.png").write_bytes(png(e.pixels(albedo=True)))
        (target / "rake.png").write_bytes(png(e.pixels(light=LIGHT)))
        if passage is not None:
            (target / "crop.png").write_bytes(png(e.pixels(CROP, light=LIGHT)))
        return dict(final=fingerprint(e, brayer), visits=visits, passage=passage)


def capture(e, brayer, action, index, destination):
    size = [e.width, e.height]
    ground = e.config["canvas"]["ground_map"]
    interval = 90
    duration = action["points"][-1][0]

    def record(writer):
        next_ms = interval

        def frame(revision, ms, phase):
            writer.frame(e.pixels(albedo=True)[2], f32le(e.surface("free_surface_um")),
                         dict(revision=revision, phase=phase, local_ms=ms, native_ms=ms))

        def sample(ms):
            nonlocal next_ms
            if ms >= next_ms and ms < duration:
                frame(index, ms, "stroke")
                next_ms += interval

        frame(index - 1, 0, "start")
        brayer.roll(action["points"], sample)
        frame(index, duration, "stroke-end")
        history = dict(start_revision=index-1, end_revision=index, history_engine=ENGINE_ID,
                       start_revision_id=None, end_revision_id=None)
        rect = [0, 0, *size]
        return dict(source=dict(engine=ENGINE_ID, kernel=NATIVE_ID, history=history,
                                experiment=trial_identity()), source_canvas_wh=size,
                    capture_xywh=rect, view_xywh=rect, revision=index,
                    datum_um=ground["datum_um"], pitch_um=1000 * ground["mm_per_unit"] / e.pixels_per_unit,
                    start_time_ms=0, interval_ms=interval)

    write_archive(destination, size, record)


def phase_checks(out):
    doc, actions = panel(None)
    with Engine(doc) as engine, Brayer(engine, ROLLER) as brayer:
        for action in actions[:2]:
            brayer.apply(action)
        first = fingerprint(engine, brayer)
        initial_tagged = brayer.ledger()["last_stroke"]["printed_donor"]
        assert 0 < initial_tagged < brayer.ledger()["donor"]["supplied"]
        tagged = np.asarray(engine.surface("tracer", [0, 20, 260, 22])).reshape(22, 260)
        tagged_columns = np.flatnonzero(np.any(tagged > 0, axis=0)).tolist()
        assert tagged_columns == [*range(32,40), *range(96,104)], tagged_columns
        phase, fields = brayer.snapshot()
        assert isclose(phase, 2, abs_tol=1e-9)
        # Retain the supported native snapshot plus the prototype's own state.
        with (out / "lift-native.bin").open("wb") as stream:
            traced = capture_paint_state(engine, stream)
        np.save(out / "lift-roller.npy", fields, allow_pickle=False)
        save(out / "lift.json", dict(phase_px=phase, tracer_in_use=traced))
        brayer.apply(actions[2])
        assert brayer.phase == phase and np.array_equal(brayer.snapshot()[1], fields)
        prints = []
        for action in actions[3:5]:
            brayer.apply(action)
            prints.append(brayer.ledger()["last_stroke"]["printed_donor"])
        assert initial_tagged > prints[0] > prints[1] > 0, prints
        brayer.apply(actions[5])
        final = fingerprint(engine, brayer)
        assert final["ledger"]["paint"]["brayer"] == 0
        assert final["ledger"]["paint"]["discarded"] > 0
    with Engine(doc) as engine, Brayer(engine, ROLLER) as brayer:
        with (out / "lift-native.bin").open("rb") as stream:
            saved = json.loads((out / "lift.json").read_bytes())
            restore_paint_state(engine, stream, saved["tracer_in_use"])
        brayer.restore(saved["phase_px"], np.load(out / "lift-roller.npy", allow_pickle=False))
        assert fingerprint(engine, brayer) == first
        for action in actions[2:]:
            brayer.apply(action)
        assert fingerprint(engine, brayer) == final

    # Introduce equally timed points, preserving path, pressure and duration.
    a, b = actions[1]["points"]
    split = [a, *[[x + (y-x)*u for x,y in zip(a,b)] for u in (.25,.5,.75)], b]
    # y must be an integer native axle position in the narrow trial.
    split = [[t,x,int(y),p] for t,x,y,p in split]
    with Engine(doc) as engine, Brayer(engine, ROLLER) as brayer:
        brayer.apply(actions[0])
        brayer.apply(dict(actions[1], points=split))
        assert fingerprint(engine, brayer) == first
        unmodified = fingerprint(engine, brayer)
        try:
            brayer.apply(dict(actions[1], points=[a, [b[0],b[1],b[2]+1,b[3]]]))
        except ValueError as exc:
            assert "sideways" in str(exc)
        else:
            raise AssertionError("sideways motion was accepted")
        assert fingerprint(engine, brayer) == unmodified

    # At half-site boundaries, fractional interior vertices used to shift the
    # marked bands a full column despite equal pressure, speed and phase.
    fingerprints = []
    for positions in ([24.5, 154.5], [24.5, 25.1, 31.7, 154.5]):
        with Engine(doc) as engine, Brayer(engine, ROLLER) as brayer:
            brayer.apply(actions[0])
            points = [[(x - positions[0]) * 5, x, 31, .64] for x in positions]
            brayer.apply(dict(actions[1], points=points))
            tagged = np.asarray(engine.surface("tracer", [0, 20, 260, 22])).reshape(22, 260)
            assert np.flatnonzero(np.any(tagged > 0, axis=0)).tolist() == tagged_columns
            fingerprints.append(fingerprint(engine, brayer))
    assert fingerprints[0] == fingerprints[1]

    with Engine(doc) as engine, Brayer(engine, ROLLER) as brayer:
        brayer.apply(roll(1., nextafter(1., 0.), 31))
        reverse_phase, fields = brayer.snapshot()
        assert reverse_phase == nextafter(brayer.circumference, 0.)
        brayer.restore(reverse_phase, fields)
        assert brayer.phase == reverse_phase

    return dict(tagged_columns=tagged_columns, first=first, final=final,
                later_prints=prints, split_matches=True, fractional_split_matches=True,
                reverse_phase_px=reverse_phase, restart_matches=True)


def compare_painting(directory):
    plate = Image.new("RGB", (920, 880), "#ebebe4")
    draw = ImageDraw.Draw(plate)
    draw.text((10, 8), "Salt on the Tide Gate / same painted prefix, swept path and offered dose", fill="#243034")
    for i,(name,label) in enumerate((("brayer", "Cylinder"), ("blade", "Card"), ("sponge", "Sponge"))):
        y = 31 + i * 281
        with Image.open(directory / name / "native.png") as whole, Image.open(directory / name / "crop.png") as crop:
            plate.paste(whole, (10, y + 18))
            plate.paste(crop, (500, y + 45))
        draw.text((10, y), f"{label} / unlit native whole", fill="#243034")
        draw.text((500, y + 25), "Same native crop, 24-degree rake", fill="#243034")
    plate.save(directory / "matched-passage.png")


def fixed_source_check():
    doc, actions = panel(True)
    with Engine(doc) as e, Brayer(e, ROLLER) as brayer:
        for action in actions[:-2]:
            brayer.apply(action)
        before = fingerprint(e, brayer)
        for action in actions[-2:]:
            brayer.apply(action)
        after = fingerprint(e, brayer)
    observed = ("color_sha256", "height_sha256", "donor_sha256", "inventory_sha256")
    assert all(before[field] == after[field] for field in observed)
    return {field: after[field] for field in observed}


def wet_return_check():
    doc, actions = panel()
    # The narrow source is centered on x=74. Leave wider windows around
    # x=138 and x=202 to include its entire first and second returns.
    windows = [(124,33,32,40), (188,33,32,40)]
    with Engine(doc) as e, Brayer(e, ROLLER) as brayer:
        for action in actions[:-2]:
            brayer.apply(action)
        assert all(fsum(e.surface("tracer", window)) == 0 for window in windows)
        brayer.apply(actions[-2])
        transferred = [fsum(e.surface("tracer", window)) / e.pixels_per_unit**2 for window in windows]
        assert transferred[0] > transferred[1] > 0
    return dict(windows_xywh=windows, tagged_volume=transferred)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replay", type=Path, help="reopen one recorded experimental study")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    with native():
        if args.replay:
            plan = json.loads(args.replay.read_bytes())
            save(args.output / "measurements.json", run_study(plan, args.output))
            return
        report = dict(engine=ENGINE_ID, kernel=NATIVE_ID, trial=trial_identity(),
                      phase_checks=phase_checks(args.output), set_fields=fixed_source_check(),
                      continuous_wet_returns=wet_return_check(), cases={})
        cases = {"phase": (*panel(None), None), "wet": (*panel(), None), "set": (*panel(True), None)}
        cases.update({tool: painting(tool) for tool in ("brayer", "blade", "sponge")})
        for name,(doc,actions,after_charge) in cases.items():
            folder = args.output / name
            folder.mkdir()
            plan = study(doc, actions)
            plan["mark_at"] = after_charge + 1 if after_charge is not None else None
            plan["capture"] = name == "brayer"
            save(folder / "study.json", plan)
            result = run_study(json.loads((folder / "study.json").read_bytes()), folder)
            save(folder / "measurements.json", result)
            report["cases"][name] = result["final"]
            if name in ("wet", "set"):
                crossing, receiver = [row["last_stroke"] for row in result["visits"][-2:]]
                if name == "wet":
                    assert crossing["picked_donor"] > 0 and crossing["printed_donor"] > 0
                    assert receiver["printed_donor"] > 0
                else:
                    assert crossing["pickup"] == receiver["deposit"] == 0
                report["cases"][name].update(crossing=crossing, receiver=receiver)
            elif after_charge is not None:
                report["cases"][name]["pass"] = result["visits"][after_charge]["last_stroke"]
                report["cases"][name]["pass"].update(result["passage"])
        assert report["phase_checks"]["final"] == report["cases"]["phase"]
        compare_painting(args.output)
        save(args.output / "report.json", report)


if __name__ == "__main__":
    main()
