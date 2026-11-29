"""Relate direct brush transfers to the photographed ending of one registered stroke."""
from dataclasses import replace

import numpy as np

from engine import TRANSFER_FLOATS, TRANSFER_INTS, TRANSFER_KINDS

EVENT = np.dtype([(name, "=f8") for name in TRANSFER_FLOATS] +
                 [(name, "=i4") for name in TRANSFER_INTS])
PICKUP = TRANSFER_KINDS.index("pickup")


def measure_region(events, selected, height_um, cell_area_mm2, volume_unit_mm3):
    local = events[selected[events["y"], events["x"]]]
    route_volumes = np.bincount(local["kind"], weights=local["volume"],
                                minlength=len(TRANSFER_KINDS)) * volume_unit_mm3
    deposits = local[local["kind"] != PICKUP]
    touched = np.zeros(selected.shape, dtype=bool)
    touched[deposits["y"], deposits["x"]] = True
    return dict(
        sites=int(selected.sum()), sites_with_direct_deposit=int(touched.sum()),
        hairs_in_deposit_events=int(np.unique(np.concatenate((deposits["first_hair"], deposits["second_hair"]))).size),
        mean_deposit_time_ms=(float(np.average(deposits["ms"], weights=deposits["volume"])) if len(deposits) else None),
        final_film_mm3=float(height_um[selected].sum(dtype=np.float64) * cell_area_mm2 / 1000),
        transfers_mm3=dict(zip(TRANSFER_KINDS, route_volumes.tolist(), strict=True)),
    )


def trace_lift(flick, threshold):
    window = flick.areas["terminal"]
    y, x = np.nonzero(window)
    crop = (int(x.min()), int(y.min()), int(x.max()-x.min()+1), int(y.max()-y.min()+1))
    blocks = []

    def collect(data):
        records = np.frombuffer(data, dtype=EVENT)
        # The native crop is rectangular. Keep only the tapered scoring window.
        blocks.append(records[window[records["y"], records["x"]]])

    replay = flick.replay(transfer_sink=collect, transfer_crop=crop)
    events = np.concatenate(blocks) if blocks else np.empty(0, dtype=EVENT)
    real = flick.observed > threshold
    native = flick.contrast(replay.color_change) > threshold
    canvas = flick.doc["canvas"]
    pitch = canvas["ground_map"]["mm_per_unit"] / canvas["pixels_per_unit"]
    regions = {"both_painted": real & native, "missed_paint": real & ~native,
               "extra_paint": ~real & native, "both_bare": ~real & ~native}
    terminal_transfers = {
        name: measure_region(events, window & mask, replay.thickness_um, pitch * pitch, replay.volume_unit_mm3)
        for name, mask in regions.items()
    }
    return replace(replay, terminal_transfers=terminal_transfers)
