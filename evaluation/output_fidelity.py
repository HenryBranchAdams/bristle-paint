"""Separate color transfer, still metadata, and sample footprint on a registered test chart."""

import argparse
from dataclasses import replace
import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image

import evaluate as ev
from native_surface import decode, encode
from studio_lighting import VIEWER, difference, fframes, frozen_replay, rgb
from visual_cases import render

GRAY = [0, 16, 32, 64, 96, 128, 160, 188, 224, 255]
CROP = [154, 154, 27, 29]


def png_chunks(path):
    png = path.read_bytes()
    pos = 8
    kinds = []
    while pos < len(png):
        size, kind = struct.unpack_from(">I4s", png, pos)
        kinds.append(kind.decode("ascii"))
        pos += size + 12
    if pos != len(png) or kinds[-1] != "IEND":
        raise ValueError("incomplete PNG container")
    return sorted(set(kinds))


def verify(source, output):
    output.mkdir(parents=True)
    old = decode(source.read_bytes())
    if old.layout.view != (0, 0, 600, 300) or old.layout.canvas != (600, 300):
        raise ValueError("use the full registered 600 by 300 Cutbank snapshot")
    color = np.zeros((300, 600, 3), dtype=np.uint8)
    for i, gray in enumerate(GRAY):
        color[:100, 60 * i:60 * (i + 1)] = gray
    color[100:200, 159:] = 255
    color[200:, :160] = [0, 128, 64]
    color[200:, 160:] = [192, 24, 224]
    known = replace(
        old, rgb=color.tobytes(), height=bytes(600 * 300 * 4),
        layout=replace(old.layout, painting=ev.sha(b"synthetic output chart v1"), epoch="output-proof-v1"),
        stamp=replace(old.stamp, sequence=0, revision=0, native_ms=0, digest=ev.sha(color.tobytes())),
    )
    chart, wire, bundle = (output / name for name in ("native.png", "chart.brsl", "capture"))
    Image.fromarray(color).save(chart)
    wire.write_bytes(encode(known))
    frozen_replay(bundle, known)

    settings = ["--cpu", "--flat", "--profile", "neutral-v1"]
    detail = dict()
    for size in (300, 600, 1200):
        stem = f"relief-{size}"
        path = output / f"{stem}.png"
        receipt = fframes(["still", bundle, path, *settings, "--long-edge", str(size)], output, stem)
        pixels = rgb(path)
        scale = size / 600
        gray = [pixels[round(50 * scale), round((30 + 60 * i) * scale)].tolist() for i in range(10)]
        if gray != [[v, v, v] for v in GRAY]:
            raise ValueError(f"neutral transfer changed the interiors at {size}px")
        x = int(159 * scale)
        edge = pixels[int(150 * scale), x - 3:x + 4, 0].tolist()
        if edge != sorted(edge) or edge[0] != 0 or edge[-1] != 255:
            raise ValueError(f"edge has a gap or reversal at {size}px")
        detail[stem] = dict(receipt=receipt, gray=gray, edge=edge, png_chunks=png_chunks(path))

    if "sRGB" not in png_chunks(output / "relief-600.png"):
        raise ValueError("the default relit still needs an sRGB tag")
    for profile in ("legacy-v1", "srgb-still-v1", "native-grid-v1"):
        path = output / f"{profile}.png"
        report = fframes(["still", bundle, path, *settings, "--output-profile", profile], output, profile)
        expected = chart if profile == "native-grid-v1" else output / "relief-600.png"
        delta = difference(expected, path)
        chunks = png_chunks(path)
        if delta["changed_pixels"] or ("sRGB" in chunks) != (profile != "legacy-v1"):
            raise ValueError(f"unexpected color tag or decoded change for {profile}")
        detail[profile] = dict(receipt=report, decoded_delta=delta, png_chunks=chunks)
    cropped = output / "native-offset-crop.png"
    report = fframes(["still", bundle, cropped, "--profile", "neutral-v1",
                      "--output-profile", "native-grid-v1", "--crop", *map(str, CROP)],
                     output, "native-offset-crop")
    x, y, w, h = CROP
    if not np.array_equal(rgb(cropped), color[y:y + h, x:x + w]):
        raise ValueError("native export does not preserve an offset crop across tile borders")
    detail["native-offset-crop"] = report

    web = output / "web-neutral.png"
    browser = render(VIEWER, [dict(wire=str(wire), png=str(web), appearance="neutral-v1",
                                   flat=True, camera=dict(tilt=0, azimuth=90, zoom=1))],
                     output, "neutral-browser")
    scale = 640 / (1.18 * 600)
    web_pixels = rgb(web)
    values = [web_pixels[round(180 - 100 * scale), round(320 + (30 + 60 * i - 300) * scale)].tolist()
              for i in range(10)]
    if values != [[v, v, v] for v in GRAY]:
        raise ValueError("browser neutral transfer changed the interiors")
    detail["browser"] = dict(gray=values, metadata=browser, png_chunks=png_chunks(web))
    ev.save(output / "result.json", dict(source="synthetic output chart v1", native_rgb_sha256=ev.sha(known.rgb),
                                       native_height_sha256=ev.sha(known.height), checks=detail))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cutbank", type=Path, help="visual-corpus visual-cutbank/51.brsl input")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    verify(args.cutbank.resolve(), args.output.resolve())
