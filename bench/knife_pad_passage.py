"""Paint and verify the native knife/pad passage, Cutbank at Dusk."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

from engine import Engine, png
from paint import Session, new_session, read, session_binding

DETAIL = (302, 141, 287, 147)
LIGHT = dict(azimuth_deg=318, elevation_deg=26, ambient=.55)


def passage():
    doc = read(ROOT / "studies" / "artist-flat.json")
    doc.pop("leveling")
    doc["canvas"]["paper"] = "#b7b4a9"
    doc["canvas"]["ground_map"].update(tip_transfer="local_relief", surface_response="local_relief")
    doc["brush_feed"]["light_contact"] = "local"
    doc["wet_rework"]["pressure_solver"] = "fast"
    doc["open_seconds"] = 18
    doc["brushes"] = dict(flat=118, plane=62, small=21, rigger=8)
    doc["tools"] = dict(knife=dict(kind="knife", width=76, depth=48, capacity=270),
                        rag=dict(kind="pad", width=64, depth=35, capacity=145))
    actions, labels = [], {}

    def add(op, target, **parameters):
        kind = "tool" if target in doc["tools"] else "brush"
        actions.append(dict(op=op, **{kind: target}, **parameters))

    def load(target, tint, donor=0, amount=.95):
        if target in doc["tools"]:
            add("load", target, color=tint, tracer=donor, amount=amount)
        else:
            add("load", target, color=tint, tracer=donor, amount=amount, tip_fraction=1, coat_fraction=.33)

    def stroke(target, *points):
        add("stroke", target, points=[list(point) for point in points])

    def note(label):
        labels[len(actions)] = label

    # A broad cool ceiling and one opening near the left horizon.
    load("flat", "#595e76")
    stroke("flat", (0,-35,18,.83,90), (190,170,-4,.78,103), (440,415,10,.79,85), (665,635,67,.74,110))
    stroke("flat", (0,667,2,.78,90), (250,421,3,.78,96), (470,230,21,.51,61), (590,124,35,0,72))
    load("flat", "#909098")
    stroke("flat", (0,-45,102,.72,76), (185,120,74,.77,77), (380,277,43,.68,49), (504,356,33,0,61))
    load("flat", "#cba88e")
    stroke("flat", (0,-42,137,.70,90), (210,101,109,.81,96), (401,246,99,.67,115), (521,328,118,0,112))
    load("plane", "#867985")
    stroke("plane", (0,615,114,.78,89), (190,480,83,.7,98), (340,349,76,.51,52), (575,238,92,0,50))
    load("plane", "#9d8f96")
    stroke("plane", (0,630,133,.78,90), (135,520,107,.72,103), (350,349,121,.66,90), (510,220,117,0,70))
    load("plane", "#918e95", amount=.61)
    stroke("plane", (0,132,62,0,58), (141,193,64,.29,52), (272,253,74,.33,62), (391,326,81,0,87))
    load("plane", "#dbc4a6")
    stroke("plane", (0,-24,146,.63,89), (100,75,125,.71,79), (250,183,116,.64,99), (357,268,124,0,102))

    # Water is a separate cool mass. A sloping tidal shelf cuts across it.
    load("flat", "#375360")
    stroke("flat", (0,-57,229,.83,95), (180,128,199,.87,92), (425,348,209,.80,105), (680,653,230,.82,105))
    load("flat", "#30444f")
    stroke("flat", (0,628,310,.88,88), (228,411,290,.78,70), (452,166,314,.84,78), (650,-37,263,.90,100))
    load("plane", "#586d75")
    stroke("plane", (0,-38,162,.7,92), (170,137,157,.78,88), (350,300,156,.76,84), (540,473,159,.69,91), (683,633,144,.7,119))
    load("flat", "#3d383a")
    stroke("flat", (0,639,244,.88,65), (117,552,226,.69,79), (255,474,225,.57,69), (400,395,243,.63,64),
           (520,308,271,.88,61), (680,224,325,.86,44))
    stroke("flat", (0,392,331,.83,69), (153,499,279,.85,52), (323,653,269,.86,54))
    load("plane", "#654a45")
    stroke("plane", (0,622,213,.63,76), (166,512,213,.53,101), (300,433,231,.65,49), (432,350,263,.7,43), (490,304,302,0,41))
    stroke("plane", (0,453,307,.73,51), (196,541,246,.82,44), (294,640,228,.79,82))
    load("small", "#808a85")
    stroke("small", (0,-15,199,.5,91), (148,76,194,.68,100), (331,199,181,.58,78), (477,298,175,0,100))
    note("block-in")

    # The established shelf gives the fresh warm layer real underpaint to reveal.
    actions.append(dict(op="wait", seconds=227))
    load("knife", "#c08d68", 1)
    stroke("knife", (0,632,205,.76,83,0), (155,555,192,.78,94,.05),
           (350,469,209,.75,62,.07), (490,424,226,.54,51,.18), (575,397,241,0,49,.32))
    note("first-knife-spread")
    load("knife", "#ac7958", 1, amount=.72)
    stroke("knife", (0,484,292,.51,51,.38), (190,551,254,.82,55,.09), (360,615,252,.74,74,.05), (463,644,252,0,80,.21))
    load("knife", "#d9b58b", 1, amount=.66)
    stroke("knife", (0,595,194,.5,84,.16), (90,550,199,.78,72,0), (240,498,205,.62,96,.18),
           (362,465,224,0,50,.48))
    add("wipe", "knife", fraction=1)
    stroke("knife", (0,382,252,.94,46,-.92), (120,413,235,.97,68,-.96),
           (253,472,220,.97,76,-.94), (410,552,211,.96,82,-.88), (477,591,204,0,75,-.89))
    note("knife-scrape")
    stroke("knife", (0,543,281,.69,54,.2), (149,585,269,.73,79,0), (260,633,270,0,81,.32))
    note("knife-carry")

    # Lay a fresh grey veil over the painted tide line. Reduce the vein with
    # a clean rag, then use the brush for the two small reflected highlights.
    load("plane", "#4b6170", 1, amount=.83)
    stroke("plane", (0,-28,186,.69,93), (178,96,178,.62,78), (310,179,171,.58,103),
           (465,263,176,.52,75), (575,329,178,0,55))
    note("wet-veil")
    stroke("rag", (0,98,175,0,20,.10), (65,117,175,.65,15,.08),
           (153,154,174,.81,10,.05), (247,190,173,.69,12,.18), (320,226,172,0,25,.32))
    note("rag-wipe")
    add("wipe", "rag", fraction=1)
    stroke("rag", (0,96,180,.49,21,-.2), (120,102,180,.57,25,-.15), (165,109,179,0,17,-.17))
    note("rag-blot")
    load("rigger", "#b1a696", amount=.58)
    stroke("rigger", (0,130,175,0,16), (60,151,174,.36,16), (146,184,173,.38,8), (207,207,174,0,14))
    stroke("rigger", (0,79,180,0,12), (62,95,177,.24,12), (150,130,175,0,19))
    load("rigger", "#6d8385", amount=.68)
    stroke("rigger", (0,252,242,0,16), (100,305,222,.40,21), (227,366,217,.37,12), (331,399,212,0,17))
    stroke("rigger", (0,-17,246,.39,17), (115,40,240,.33,10), (223,109,233,0,12))
    stroke("rigger", (0,163,199,0,8), (93,187,198,.34,11), (197,244,196,0,7))
    note("finish")

    doc["actions"] = actions
    return doc, labels


def state(engine):
    return (sha256(engine.pixels(albedo=True)[2]).hexdigest(),
            sha256(engine.surface("free_surface_um").tobytes()).hexdigest(),
            sha256(engine.surface("amount").tobytes()).hexdigest(),
            sha256(engine.surface("tracer").tobytes()).hexdigest())


def run(destination, block_in=False):
    destination.mkdir(parents=True, exist_ok=True)
    doc, labels = passage()
    if block_in:
        end = next(rev for rev, label in labels.items() if label == "block-in")
        doc.pop("tools")
        doc["actions"] = doc["actions"][:end]
    session_binding()
    stats = {}
    highest_balance = 0.
    highest_donor_error = 0.
    scale = doc["canvas"]["pixels_per_unit"]**2
    with Engine(doc) as engine:
        for revision, action in enumerate(doc["actions"], 1):
            engine.apply(action)
            reading = engine.stats()
            highest_balance = max(highest_balance, abs(reading["balance_error"]))
            if revision in labels:
                label = labels[revision]
                (destination/f"{label}.png").write_bytes(png(engine.pixels()))
                tracer = reading.get("tracer", {})
                if tracer:
                    canvas_donor = math.fsum(engine.surface("tracer"))/scale
                    held_donor = sum(tracer.get("on_tools", {}).values()) + sum(tracer["on_brushes"].values())
                    highest_donor_error = max(highest_donor_error,
                                              abs(tracer["supplied"]-tracer["wiped"]-held_donor-canvas_donor))
                stats[label] = dict(revision=revision, **reading)
        if block_in:
            return
        (destination/"native-detail.png").write_bytes(png(engine.pixels(DETAIL, light=LIGHT)))
        expected = state(engine)
    (destination/"study.json").write_text(json.dumps(doc, indent=2)+"\n")
    journal = destination/"painting.sqlite"
    new_session(journal, doc)
    with closing(Session(journal, checkpoint_budget=64*1024**2)) as session:
        session.handle(dict(op="observe"))
        assert state(session.engine) == expected
        primary = session.engine.stats()
        checkpoint = session.checkpoint()
    with closing(Session(journal, checkpoint_budget=64*1024**2)) as session:
        session.handle(dict(op="inventory", tool="rag"))
        assert session.checkpoint_status["status"] == "restored", session.checkpoint_status
        assert state(session.engine) == expected
        assert session.engine.stats() == primary
    # Single-precision brush stores contribute drift over a long painting.
    volume_tolerance = max(.001, primary["supplied"] * 1e-7)
    donor_tolerance = max(.001, primary["tracer"]["supplied"] * 1e-6)
    assert highest_balance < volume_tolerance, highest_balance
    assert highest_donor_error < donor_tolerance, highest_donor_error
    out = dict(snapshots=stats, peak_balance_error=highest_balance, peak_donor_error=highest_donor_error,
               volume_tolerance=volume_tolerance, donor_tolerance=donor_tolerance,
               hashes=dict(zip(("albedo","height","amount","donor"), expected)), checkpoint=checkpoint)
    (destination/"measurements.json").write_text(json.dumps(out, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--block-in", action="store_true")
    args = parser.parse_args()
    run(args.output, args.block_in)
