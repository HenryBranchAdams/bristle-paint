"""Compare replay field codecs against trusted, local native tile archives (Python 3.14+)."""
import argparse
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter
import zlib


def shuffle(raw, split):
    depths = raw[split:]
    return raw[:split] + b"".join(depths[i::4] for i in range(4))


def unshuffle(raw, split):
    depths = raw[split:]
    stride = len(depths) // 4
    restored = bytearray(len(depths))
    for i in range(4):
        restored[i::4] = depths[i*stride:(i+1)*stride]
    return raw[:split] + restored


def fields(root):
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["format"] != "bristle-native-tile-replay/1":
        raise ValueError("expected a v1 archive")
    layouts = {}
    for frame in manifest["frames"]:
        for region, field in zip(manifest["regions"], frame["tiles"], strict=True):
            _, _, w, h = region["samples"]
            if field in layouts and layouts[field] != w*h:
                raise ValueError("inconsistent field shape")
            layouts[field] = w*h
    entries = [(entry, layouts[i] * 7, layouts[i] * 3)
               for i, entry in enumerate(manifest["fields"])]
    for key in ("ground_f32le", "restored_ground_f32le"):
        if manifest.get(key):
            w, h = manifest["canvas_wh"]
            entries.append((manifest[key], w*h*4, 0))
    with (root/"fields.bin").open("rb") as f:
        for entry, expected, split in entries:
            f.seek(entry["offset"])
            packed = f.read(entry["size"])
            decoder = zlib.decompressobj()
            raw = decoder.decompress(packed, expected+1)
            if (len(raw) != expected or not decoder.eof or decoder.unused_data or
                    sha256(raw).hexdigest() != entry["sha256"]):
                raise ValueError("field failed length, framing, or checksum check")
            yield raw, split, packed


def run(root, repeats):
    rows = list(fields(root))
    if not rows:
        raise ValueError("archive has no fields")
    for name, encode, decode in [
        ("zlib-1", lambda raw, _: zlib.compress(raw, 1), lambda data, _: zlib.decompress(data)),
        ("zstd-1", lambda raw, _: zstd.compress(raw, level=1), lambda data, _: zstd.decompress(data)),
        ("zstd-1-shuffled", lambda raw, k: zstd.compress(shuffle(raw, k), level=1),
         lambda data, k: unshuffle(zstd.decompress(data), k)),
        ("zstd-3-shuffled", lambda raw, k: zstd.compress(shuffle(raw, k), level=3),
         lambda data, k: unshuffle(zstd.decompress(data), k)),
    ]:
        encoded, decoded = [], []
        for _ in range(repeats):
            start = perf_counter()
            compressed = [encode(raw, k) for raw, k, _ in rows]
            encoded.append(perf_counter() - start)
            start = perf_counter()
            roundtrip = [decode(data, k) for data, (_, k, _) in zip(compressed, rows, strict=True)]
            decoded.append(perf_counter() - start)
            if any(a != raw for a, (raw, _, _) in zip(roundtrip, rows, strict=True)):
                raise ValueError(f"{name} failed losslessness")
        print(root.name, name, len(rows), sum(map(len, compressed)),
              f"{median(encoded)*1000:.3f}ms encode", f"{median(decoded)*1000:.3f}ms decode")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs="+")
    parser.add_argument("--repeats", type=int, default=9)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    for archive in args.archives:
        run(archive, args.repeats)
