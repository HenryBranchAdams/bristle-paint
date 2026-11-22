"""Measure an exact field-predictive checkpoint without writing a payload."""

from argparse import ArgumentParser
from contextlib import closing, contextmanager
from ctypes import c_int, c_uint32, c_uint64, c_void_p
from hashlib import sha256
import json
from pathlib import Path
import resource
import shutil
import sqlite3
from struct import unpack_from
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
import zlib

import numpy as np

import restart_probe
from counterweight_journal import digest as paint_fingerprint
from engine import ENGINE_ID, NATIVE_ID, atomic_write
import paint
from paint import Session
from restart_codec import BLOCK, CELL_BYTES, CURING_BYTES, HEADER, RECORDS, CompactWriter, decode_block, engine_geometry, probe_geometry


BRIDGE = Path(__file__).with_name("restart_predictive_probe.cpp")
GROUND_BYTES = 28
MAX_GROUND_BYTES = 192 << 20


@contextmanager
def bridge():
    with TemporaryDirectory(prefix="bristle-predictive-") as folder:
        root = Path(folder)
        combined = (restart_probe.HERE / "restart_probe.cpp").read_bytes() + b"\n" + BRIDGE.read_bytes()
        (root / "restart_probe.cpp").write_bytes(combined)
        with patch.object(restart_probe, "HERE", root), restart_probe.native():
            yield


def seeded_ground(engine):
    cfg = engine.config["canvas"]
    cells = cfg["width"] * cfg["height"]
    if cells * GROUND_BYTES > MAX_GROUND_BYTES:
        raise ValueError("prepared-ground predictor exceeds the benchmark memory budget")
    ground = np.empty((cells, GROUND_BYTES), dtype=np.uint8)
    capture = engine.lib.bp_probe_empty_ground
    capture.argtypes = (c_void_p, c_void_p, c_uint64)
    capture.restype = c_int
    if not capture(engine.handle, ground.ctypes.data, cells):
        raise ValueError("could not read the untouched prepared ground")
    return ground


def columns(values, offset, dtype, count=1):
    width = np.dtype(dtype).itemsize * count
    return np.ascontiguousarray(values[:, offset:offset + width]).view(dtype).ravel()


def set_columns(output, offset, values):
    output[:, offset:offset + values.dtype.itemsize] = values.view(np.uint8).reshape(len(output), -1)


def predict_curing(cells, width):
    prediction = np.zeros((len(cells), width), dtype=np.uint8)
    set_columns(prediction, 8, columns(cells, 80, "=f4").astype("=f8"))
    set_columns(prediction, 16, columns(cells, 104, "=f4").astype("=f8"))
    # Cell and the curing record store age and paint separately. Predict the
    # held values from the cell and encode the exact, potentially nonzero delta.
    for i, (amount, color, cutoff, clock, roundoff) in enumerate((
        (128, 132, 148, 152, 160), (16, 20, 36, 64, 112), (40, 44, 60, 68, 120),
    )):
        offset = 24 + i * 80
        wet = columns(cells, amount, "=f4").astype("=f8")
        total = wet + columns(cells, roundoff, "=f8")
        prediction[:, offset + 32:offset + 48] = cells[:, color:color + 16]
        set_columns(prediction, offset + 64, np.where(wet > 0, total, -1.0))
        prediction[:, offset + 72:offset + 76] = cells[:, clock:clock + 4]
        prediction[:, offset + 76:offset + 80] = cells[:, cutoff:cutoff + 4]
    return prediction


class CountOnly:
    def __init__(self):
        self.size = 0

    def write(self, data):
        self.size += len(data)


class PredictiveScore(CompactWriter):
    def __init__(self, engine, geometry, ground):
        super().__init__(CountOnly(), geometry)
        self.engine = engine
        self.ground = ground
        self.current = 0
        self.roundtrip = sha256()
        self.region = np.empty((RECORDS, CELL_BYTES), dtype=np.uint8)
        self.gather = engine.lib.bp_probe_indexed_cells
        self.gather.argtypes = (c_void_p, c_void_p, c_uint32, c_void_p)
        self.gather.restype = c_int
        self.packed = {"fixed": [], "cells": [], "curing": []}
        self.baseline = HEADER.size
        self.verified = 0

    def _ground_columns(self, data, span):
        data[:, :16] ^= self.ground[span, :16]
        data[:, 76:80] ^= self.ground[span, 16:20]
        data[:, 84:92] ^= self.ground[span, 20:28]

    def _curing_prediction(self, values):
        index = columns(values, 0, "=u8")
        rows = len(index)
        target = self.region[:rows]
        if not self.gather(self.engine.handle, index.ctypes.data, rows, target.ctypes.data):
            raise ValueError("curing block refers outside its canvas")
        return predict_curing(target, CURING_BYTES)

    def _write_block(self, width, records):
        source = bytes(self.pending)
        raw = np.frombuffer(source, np.uint8).reshape(records, width)
        if width == CELL_BYTES:
            name = "cells"
            span = slice(self.current, self.current + records)
            encoded = raw.copy()
            self._ground_columns(encoded, span)
            self.current += records
        elif width == CURING_BYTES:
            name = "curing"
            encoded = raw ^ self._curing_prediction(raw)
        else:
            name = "fixed"
            encoded = raw
        payload = zlib.compress(encoded.T.tobytes(), 1)
        decoded = decode_block(payload, width, records)
        if width == CELL_BYTES:
            data = np.frombuffer(decoded, np.uint8).reshape(records, width).copy()
            self._ground_columns(data, span)
            decoded = data.tobytes()
        elif width == CURING_BYTES:
            data = np.frombuffer(decoded, np.uint8).reshape(records, width)
            decoded = (data ^ self._curing_prediction(data)).tobytes()
        if decoded != source:
            raise ValueError("predictive checkpoint block changed native bytes")
        self.roundtrip.update(decoded)
        self.verified += 1
        self.baseline += BLOCK.size + len(zlib.compress(raw.T.tobytes(), 1))
        frame_bytes = BLOCK.size + len(payload)
        self.packed[name].append(frame_bytes)
        # No payload is retained or passed to a file.
        self.pending.clear()
        self.block = next(self.blocks, None)

    def sampled(self, count):
        measured = HEADER.size + sum(self.packed["fixed"])
        for name in ("cells", "curing"):
            frames = self.packed[name]
            if not frames:
                continue
            measured += frames[-1]
            full = frames[:-1]
            samples = min(count, len(full))
            for i in range(samples):
                lo, hi = len(full) * i // samples, len(full) * (i + 1) // samples
                measured += full[(lo + hi) // 2] * (hi - lo)
        return measured

    def finish(self):
        counts = super().finish()
        if self.roundtrip.digest() != self.raw.digest():
            raise ValueError("predictive stream differs from original native state")
        pieces = {name: sum(data) for name, data in self.packed.items()}
        total = self.destination.size + sum(pieces.values())
        return dict(counts, reference_indexed_bytes=self.baseline, predictive_indexed_bytes=total,
                    predictive_bytes_by_section=pieces, verified_blocks=self.verified,
                    storage_estimate_bytes={count: self.sampled(count) for count in (8, 32, 64)})


@contextmanager
def read_session(database):
    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as connection:
        connection.row_factory = sqlite3.Row
        with patch.object(paint, "connect", return_value=connection):
            session = Session(database)
        with closing(session):
            yield session


def run(database, reference, output, temp, reserve):
    expected = json.loads(reference.read_text())
    if (expected["engine"], expected["native"]) != (ENGINE_ID, NATIVE_ID):
        raise ValueError("reference belongs to another engine build")
    report = dict(engine=ENGINE_ID, kernel=NATIVE_ID, journal=database.name, canvas=expected["canvas"],
                  initial_disk_free_bytes=shutil.disk_usage(temp).free, reserve_bytes=reserve)
    with bridge(), read_session(database) as live:
        start = perf_counter()
        ground = seeded_ground(live.engine)
        report.update(ground_capture_seconds=perf_counter() - start, ground_predictor_bytes=ground.nbytes)
        start = perf_counter()
        for event in live.pending_events():
            live.engine.apply(json.loads(event["action"]))
            live.revision, live.digest = event["rev"], event["digest"]
            if live.revision % 50 == 0:
                print(f"Replayed {live.revision} of {expected['revision']} in {perf_counter() - start:.1f} s", flush=True)
        report["replay_seconds"] = perf_counter() - start
        assert live.revision == expected["revision"] and paint_fingerprint(live, expected["roi"]) == expected["final"]
        rgb = sha256(live.engine.pixels()[2]).hexdigest()
        assert rgb == expected["full"]["decoded_rgb_sha256"]
        print("Matched independently saved full RGB and material. Scoring predictive bytes.", flush=True)
        geometry = engine_geometry(live.engine)
        scorer = PredictiveScore(live.engine, geometry, ground)
        start = perf_counter()
        sections = restart_probe.native_stream(live.engine, scorer, True)
        assert geometry == probe_geometry(live.config["canvas"], sections)
        report.update(scorer.finish(), score_seconds=perf_counter() - start, native_sections=sections,
                      revision=live.revision, revision_id=live.digest, full_rgb_sha256=rgb, checkpoint_file_bytes=0)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    free = shutil.disk_usage(temp).free
    actual = report["predictive_indexed_bytes"]
    report.update(peak_rss_bytes=peak if sys.platform == "darwin" else peak * 1024,
                  ending_disk_free_bytes=free, required_disk_with_reserve_bytes=actual + reserve,
                  would_fit_measured_disk_budget=actual + reserve <= free)
    result = json.dumps(report, indent=2) + "\n"
    atomic_write(output, result.encode())
    print(result, end="", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--temp", type=Path, default=Path("/private/tmp"))
    parser.add_argument("--reserve-mib", type=int, default=256)
    args = parser.parse_args()
    if args.reserve_mib < 0:
        parser.error("reserve cannot be negative")
    run(args.database, args.reference, args.output, args.temp, args.reserve_mib << 20)
