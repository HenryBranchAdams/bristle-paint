"""Compare four filmed oil flicks with the standard brush at the same positions."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from filmed_mark import ROOT, receiver_actions, registered_path, registered_profile
from engine import Engine, ENGINE_ID

FILM = ROOT / "outputs/paint-physics/evidence/flick-sections"


def read(path):
    return json.loads(path.read_bytes())


def windows(stroke, start, size, width):
    # All four filmed releases travel down the frame. Score half a brush width
    # on either side of the registered path, including the unpainted tail.
    points = np.asarray(stroke["points"])
    release = points[points[:, 0] >= start]
    release = release[np.argsort(release[:, 2], kind="stable")]
    y, x = np.indices(size)
    middle = np.interp(y[:, 0], release[:, 2], release[:, 1])
    first, last = release[0, 2], release[-1, 2]
    boundary = first + (last-first)*2/3
    lane = abs(x-middle[:, None]) < width/2
    return {"body": lane & (y >= first) & (y < boundary),
            "terminal": lane & (y >= boundary) & (y <= last)}


@dataclass(frozen=True)
class LiftReplay:
    """Measurements of the lift and the paint left on the following prints."""

    rgb: np.ndarray
    color_change: np.ndarray
    thickness_um: np.ndarray
    on_canvas_mm3: float
    on_brush_mm3: float
    volume_unit_mm3: float
    next_prints_native: tuple[float, ...]
    split_volume_native: float
    final_volume_residual_native: float
    final_tracer_residual_native: float
    terminal_transfers: dict | None = None

    @property
    def next_prints_mm3(self) -> tuple[float, ...]:
        return tuple(volume * self.volume_unit_mm3 for volume in self.next_prints_native)


def paint(doc, charge, motion, size, receivers, *, transfer_sink=None, transfer_crop=None):
    w, h = size
    rect = (0, 0, w, h)
    with Engine(doc) as brush:
        def rgb():
            light = dict(azimuth_deg=180, elevation_deg=25, ambient=.95)
            return np.frombuffer(brush.pixels(rect, light=light)[2], np.uint8).reshape(h, w, 3)
        bare = rgb()
        brush.apply(charge)
        brush.apply(motion, transfer_sink=transfer_sink, transfer_crop=transfer_crop)
        after = rgb()
        film = np.asarray(brush.surface("amount", rect)).reshape(h,w) * doc["canvas"]["ground_map"]["paint_unit_um"]
        stats = brush.stats()
        unit = brush.volume_unit_mm3
        on_canvas_mm3 = brush.canvas_amount() * unit
        on_brush_mm3 = brush.brush_inventory("flat")["total"]["volume_mm3"]
        carry = []
        for action in receivers:
            before = brush.canvas_amount()
            brush.apply(action)
            carry.append(brush.canvas_amount()-before)
        final = brush.stats()
        residual = final["tracer"]["supplied"] - final["tracer"]["on_brushes"]["flat"] - final["on_paper"]
        assert abs(residual) < .001 and abs(final["balance_error"]) < .001
        return LiftReplay(
            rgb=after, color_change=after.astype(float)-bare, thickness_um=film,
            on_canvas_mm3=on_canvas_mm3, on_brush_mm3=on_brush_mm3, volume_unit_mm3=unit,
            next_prints_native=tuple(carry), split_volume_native=stats["last_stroke"]["release_bead_deposited"],
            final_volume_residual_native=final["balance_error"], final_tracer_residual_native=residual,
        )


@dataclass
class FilmedFlick:
    number: int
    photo: Image.Image
    paper: np.ndarray
    axis: np.ndarray
    observed: np.ndarray
    anchor: tuple
    doc: dict
    charge: dict
    stroke: dict
    start: float
    end: float
    areas: dict
    receivers: list

    def contrast(self, difference):
        return difference @ self.axis / (self.axis @ self.axis)

    def replay(self, *, law=None, load=None, release_exponent=1., transfer_sink=None, transfer_crop=None):
        doc = self.doc if law is None else dict(self.doc, wet_exchange=law)
        charge = self.charge if load is None else dict(self.charge, amount=load)
        stroke = self.stroke
        if release_exponent != 1.:
            points = []
            peak = max(point[3] for point in stroke["points"])
            for t, x, y, p, angle in stroke["points"]:
                if t > self.start:
                    p = peak*(p/peak)**release_exponent
                points.append([t, x, y, p, angle])
            stroke = dict(stroke, points=points)
        return paint(doc, charge, stroke, self.photo.size, self.receivers,
                     transfer_sink=transfer_sink, transfer_crop=transfer_crop)


def registered_flicks():
    """Yield film and replay inputs in one coordinate system, in source order."""
    template = read(ROOT/"studies/studio-oil.json")
    # The filmed replay uses a 50-pixel flat and the original charge and receiver gestures.
    gesture_setup = read(ROOT/"studies/contact-clock-flat.json")
    gesture_setup["brushes"] = {"flat": 50}
    charge = dict(gesture_setup["actions"][3], amount=.86, tracer=1, color="#dfc2b3")
    receivers = receiver_actions(gesture_setup)
    registration = read(FILM.parent/"flick-registration/comparison.json")
    orientations = read(FILM/"orientation.json")["results"]
    with Image.open(FILM.parent/"flick-registration/Registered-film.png") as frames:
        for index, (mark, rotation) in enumerate(zip(registration["marks"], orientations, strict=True)):
            w, h = mark["source_crop"][2:]
            y0 = 18+index*222
            photo = frames.convert("RGB").crop((3,y0,3+w,y0+h))
            paper = np.array(list(bytes.fromhex(mark["paper"][1:])))
            cx = (126,95,134,134)[index]
            anchor = np.s_[43:60, cx-7:cx+7]
            axis = np.median(np.asarray(photo)[anchor], axis=(0,1))-paper
            measured = (np.asarray(photo)-paper) @ axis / (axis @ axis)
            stroke, start, end = registered_path(gesture_setup, mark, "late")
            angles = next(v["angles_deg"] for v in rotation["views"] if v["mode"]=="shaft change")
            stroke["points"] = [[*p[:4], a] for p,a in zip(stroke["points"], angles, strict=True)]
            areas = windows(stroke, start, (h,w), gesture_setup["brushes"]["flat"])
            doc = dict(template, seed=gesture_setup["seed"], brushes=gesture_setup["brushes"],
                       canvas=dict(template["canvas"], paper=mark["paper"]))
            yield FilmedFlick(mark["mark"], photo, paper, axis, measured, anchor, doc,
                              charge, stroke, start, end, areas, receivers)


def compare(out):
    out.mkdir(parents=True, exist_ok=True)
    registration = read(FILM.parent/"flick-registration/comparison.json")
    report = dict(engine=ENGINE_ID, film=registration["source"], marks={})
    sheet = Image.new("RGB", (632, 834), "#eeeae1")
    draw = ImageDraw.Draw(sheet)
    for col, title in enumerate(("Filmed oil", "Previous lift", "New default")):
        draw.text((18+col*207, 12), title, fill="#242922", font_size=18)
    for index, flick in enumerate(registered_flicks()):
        case = report["marks"][flick.number] = {}
        pictures = [flick.photo]
        for law in ("receding_contact", flick.doc["wet_exchange"]):
            replay = flick.replay(law=law)
            # Keep the archived four-lift receipt reproducible as the study gains measurements.
            row = dict(split_volume=replay.split_volume_native, next_prints=list(replay.next_prints_native),
                       final_volume_residual=replay.final_volume_residual_native,
                       final_tracer_residual=replay.final_tracer_residual_native)
            rendered = flick.contrast(replay.color_change)
            for name, mask in flick.areas.items():
                row[name] = dict(filmed_mean=float(flick.observed[mask].mean()), rendered_mean=float(rendered[mask].mean()),
                                 mean_absolute_error=float(abs(rendered[mask]-flick.observed[mask]).mean()),
                                 p90_thickness_um=float(np.percentile(replay.thickness_um[mask],90)))
            if flick.number == 4:
                strips = read(FILM/"sections.json")["windows_y_x0_x1"]
                slide = read(FILM/"closeup.json")["persistence"][-1]["translation_px"]
                sections = [dict(y=y,x0=l,x1=r) for y,l,r in strips]
                row["registered_groove_correlation"] = registered_profile(rendered,sections,slide)
            case[law] = row
            pictures.append(Image.fromarray(replay.rgb))
        for col, pic in enumerate(pictures):
            # Each row retains the camera aspect ratio and has a common magnification.
            pic.thumbnail((194,168))
            sheet.paste(pic, (17+207*col, 47+187*index))
        draw.text((17, 216+187*index), f"Stroke {flick.number}", fill="#3e443d", font_size=12)
    draw.text((17,808), "Nic Thurman, natural-bristle demonstration. Both replays use the same gesture and charge.",
              fill="#3e443d", font_size=12)
    sheet.save(out/"four-lifts.jpg", quality=95, subsampling=0)
    (out/"four-lifts.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    compare(parser.parse_args().output)
