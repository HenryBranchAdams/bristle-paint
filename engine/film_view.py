"""Project two calibrated paint constituents on the original ground under the native relief light."""
import hashlib
import json
import math
from pathlib import Path

from backings import linear
from engine import color, number
from finite_film import Material


class FilmView:
    def __init__(self, engine, palette_path, actions):
        raw = Path(palette_path).read_bytes()
        self.palette_sha256 = hashlib.sha256(raw).hexdigest()
        palette = json.loads(raw)
        if not isinstance(palette, dict):
            raise ValueError("the film palette must be a JSON object")
        if (palette.get("basis") != "linear-sRGB" or palette.get("coefficient_unit") != "per native paint depth unit"
                or palette.get("spectrum_to_linear_srgb") != [[1, 0, 0], [0, 1, 0], [0, 0, 1]]):
            raise ValueError("this render needs three linear RGB bands calibrated per native paint depth unit")
        pair = palette.get("native_pair")
        if (not isinstance(pair, list) or len(pair) != 2
                or any(not isinstance(name, str) for name in pair) or pair[0] == pair[1]):
            raise ValueError("the palette must name its tagged and untagged paints")
        self.paint = Material(palette, *pair)
        if len(self.paint.ground) != 3:
            raise ValueError("the optical calibration needs exactly three bands")
        colors = [color(palette["paints"][name].get("load_color")) for name in reversed(pair)]
        for action in actions:
            if not isinstance(action, dict):
                raise ValueError("an action must be an object")
            if action.get("op") == "load":
                tag = number(action.get("tracer", 0), "tracer", 0, 1)
                if "donor_color" in action:
                    matches = ("tracer" in action and color(action.get("color")) == colors[0]
                               and color(action["donor_color"]) == colors[1])
                else:
                    matches = tag in (0, 1) and color(action.get("color")) == colors[int(tag)]
                if not matches:
                    raise ValueError("the optical palette and donor tags must match the two loaded colors")
        self.engine = engine
        self.surface_light = "light" in engine.config["canvas"]
        self.width, self.height, self.bare = engine.pixels(albedo=self.surface_light)
        self.srgb_linear = tuple(linear(code) for code in range(256))
        engine.record_layers()

    def pixels(self):
        engine = self.engine
        w, h = self.width, self.height
        step = engine.pixels_per_unit
        stack = engine.layers()
        offsets, amount, donor = (stack[key] for key in ("layer_offsets", "layer_amount", "layer_donor"))
        depth = None if self.surface_light else engine.surface("amount")
        output = bytearray(self.bare)
        for pixel in range(w * h):
            start, end = offsets[pixel], offsets[pixel + 1]
            if start == end:
                continue
            pos = 3 * pixel
            rgb = [self.srgb_linear[v] for v in self.bare[pos:pos + 3]]
            for i in range(start, end):
                rgb = self.paint.coat(rgb, min(1., donor[i] / amount[i]), amount[i])
            # The native light samples paint height one material unit away on each side.
            # Neighbor coordinates clamp at the actual canvas boundary.
            shade = 0.
            if depth is not None:
                y, x = divmod(pixel, w)
                low = depth[max(0, y - step) * w + max(0, x - step)]
                high = depth[min(h - 1, y + step) * w + min(w - 1, x + step)]
                low_t = math.exp(-.62 * low) if .62 * low < 8 else 0.
                high_t = math.exp(-.62 * high) if .62 * high < 8 else 0.
                shade = .031 * (low_t - high_t)
            for band, v in enumerate(rgb):
                signal = 12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055
                output[pos + band] = round(255 * min(1., max(0., signal + shade)))
        if self.surface_light:
            output = engine.illuminate(output, engine.config["canvas"]["light"])
        return w, h, output
