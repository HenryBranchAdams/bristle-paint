"""Follow material present in a canvas region at one revision through later actions."""
import ctypes
import math
import struct

from engine import ENGINE_ID, NATIVE_ID, TRANSFER_FLOATS, TRANSFER_INTS, TRANSFER_KINDS, Engine, number


TRANSFER = struct.Struct(f"={len(TRANSFER_FLOATS)}d{len(TRANSFER_INTS)}i")
FIELDS = TRANSFER_FLOATS + TRANSFER_INTS
TAG, KIND = FIELDS.index("donor"), FIELDS.index("kind")


def balances(brush, receiver, stroke):
    # Supply, wipes and stroke exchanges are shared; inventory is per brush.
    counters = (ctypes.c_double * 8)()
    held = {}
    stores = {}
    for name, tool in brush.brushes.items():
        brush.lib.bp_transport_stats(brush.handle, tool, counters)
        held[name] = counters[2]
        stores[name] = {key: record["native_donor_volume"]
                        for key, record in brush.brush_inventory(name)["stores"].items()}
    canvas = brush.lib.bp_canvas_donor(brush.handle)
    values = dict(marked=counters[0], on_canvas=canvas, wiped=counters[1],
                  balance_error=counters[0] - canvas - counters[1] - math.fsum(held.values()))
    if receiver is not None:
        values["in_receiver"] = math.fsum(brush.surface("tracer", receiver)) / brush.pixels_per_unit**2
    if stroke:
        values.update(deposited=counters[3], picked_up=counters[4])
    return values, held, stores


def apply_with_routes(brush, action):
    totals = [0.] * len(TRANSFER_KINDS)

    def collect(block):
        for event in TRANSFER.iter_unpack(block):
            totals[event[KIND]] += event[TAG]
    brush.apply(action, transfer_sink=collect)
    return dict(zip(TRANSFER_KINDS, totals))


def follow(document, after, at=None, source=None, receiver=None, *, routes=False):
    """Use one passive label for all marked paint and a second for its tagged pigment."""
    if not isinstance(routes, bool):
        raise ValueError("routes must be a boolean")
    actions = document.get("actions", [])
    if not isinstance(actions, list):
        raise ValueError("study actions must be an array")
    after = number(after, "source revision", 0, len(actions), True)
    stop = number(at if at is not None else len(actions), "last revision", after, len(actions), True)
    series = []
    for pigment_only in (False, True):
        with Engine(document) as brush:
            rect = brush.rectangle(source)
            target = brush.rectangle(receiver) if receiver is not None else None
            for action in actions[:after]:
                brush.apply(action)
            if not brush.lib.bp_begin_origin(brush.handle, *rect, pigment_only):
                raise ValueError("cannot start canvas-origin measurement")
            steps = [(*balances(brush, target, False), {})]
            for action in actions[after:stop]:
                stroke = isinstance(action, dict) and action.get("op") == "stroke"
                exchanges = {}
                if routes and stroke:
                    exchanges = apply_with_routes(brush, action)
                else:
                    brush.apply(action)
                steps.append((*balances(brush, target, stroke), exchanges))
            series.append(steps)

    charge = brush.charge
    ground = brush.config["canvas"].get("ground_map")
    volume = None
    if charge:
        volume = brush.volume_unit_mm3
    elif ground:
        volume = ground["mm_per_unit"]**2 * ground["paint_unit_um"] / 1000

    def quantity(total, tagged):
        record = dict(native_volume=total, native_tagged_volume=tagged)
        if volume is not None:
            record["volume_mm3"] = total * volume
        if charge:
            record["mass_mg"] = volume * (tagged * charge["donor_density_mg_per_mm3"] +
                                          (total - tagged) * charge["base_density_mg_per_mm3"])
        return record

    stages = []
    for revision, (volume_reading, pigment_reading) in enumerate(zip(*series), after):
        values, held, stores, exchanges = volume_reading
        tags, pigments, store_pigments, channels = pigment_reading
        stage = dict(revision=revision, op="mark" if revision == after else actions[revision-1]["op"])
        stage.update({key: quantity(value, tags[key]) for key, value in values.items()})
        stage["on_brushes"] = {name: quantity(value, pigments[name]) for name, value in held.items()}
        stage["brush_stores"] = {
            name: {key: quantity(value, store_pigments[name][key]) for key, value in stock.items()}
            for name, stock in stores.items()
        }
        if exchanges:
            stage["routes"] = {key: quantity(value, channels[key]) for key, value in exchanges.items()}
        stages.append(stage)
    return dict(engine=ENGINE_ID, kernel=NATIVE_ID, after=after, revision=stop,
                source_xywh=rect, receiver_xywh=target, stages=stages)
