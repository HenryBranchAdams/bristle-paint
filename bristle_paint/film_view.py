"""View the painted surface under its lamp, optionally with a calibrated two-paint film."""
import hashlib
import json
import math
from pathlib import Path

from .backings import linear, luminance
from .engine import color, number
from .finite_film import Material, PHYSICAL_UNIT, depth_in_micrometres


def turned_light(lamp, degrees: float):
    """Turn the lamp and its shadow together without changing the painting."""
    if not number(degrees, "light_turn", -360, 360) % 360:
        return lamp
    if lamp is None:
        raise ValueError("light_turn requires a painting with surface lighting")
    result = dict(lamp, azimuth_deg=(lamp["azimuth_deg"] + degrees) % 360)
    if shadow := lamp.get("cast_shadow"):
        result["cast_shadow"] = dict(shadow, azimuth_deg=(shadow["azimuth_deg"] + degrees) % 360)
    return result


class FilmView:
    def __init__(self, engine, palette_path, actions, *, diffuse_crop=None):
        if "palette" in engine.config:
            raise ValueError("the two-color film view requires RGB loads. Omit film_palette for a tube palette.")
        raw = palette_path if isinstance(palette_path, bytes) else Path(palette_path).read_bytes()
        self.palette_sha256 = hashlib.sha256(raw).hexdigest()
        palette = json.loads(raw)
        if not isinstance(palette, dict):
            raise ValueError("the film palette must be a JSON object")
        if (palette.get("basis") != "linear-sRGB" or palette.get("coefficient_unit") not in ("per native paint depth unit", PHYSICAL_UNIT)
                or palette.get("spectrum_to_linear_srgb") != [[1, 0, 0], [0, 1, 0], [0, 0, 1]]):
            raise ValueError("this render needs three linear RGB bands calibrated per native paint depth unit or per micrometre")
        pair = palette.get("native_pair")
        if (not isinstance(pair, list) or len(pair) != 2
                or any(not isinstance(name, str) for name in pair) or pair[0] == pair[1]):
            raise ValueError("the palette must name its tagged and untagged paints")
        scale = 1.
        if palette["coefficient_unit"] == PHYSICAL_UNIT:
            scale = depth_in_micrometres(engine.config["canvas"].get("ground_map", {}),
                                         engine.config.get("charge_calibration", {}))
        self.paint_unit_um = scale if palette["coefficient_unit"] == PHYSICAL_UNIT else None
        self.paint = Material(palette, *pair, depth_scale=scale)
        if len(self.paint.ground) != 3:
            raise ValueError("the optical calibration needs exactly three bands")
        colors = [color(palette["paints"][name].get("load_color")) for name in reversed(pair)]
        self.glazed = False
        for action in actions:
            if not isinstance(action, dict):
                raise ValueError("an action must be an object")
            if action.get("op") == "glaze":
                self.glazed = True
            if self.glazed and action.get("set_glaze"):
                raise ValueError("the two-color film view cannot separate a dried glaze. Omit film_palette.")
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
        self.crop = diffuse_crop
        self.surface_light = engine.current_light() if diffuse_crop is None else None
        self.diffuse = diffuse_crop is not None or self.surface_light is not None or palette["coefficient_unit"] == PHYSICAL_UNIT
        self.width, self.height, self.bare = engine.pixels(diffuse_crop, albedo=self.diffuse)
        self.srgb_linear = tuple(linear(code) for code in range(256))
        engine.record_layers(diffuse_crop)

    def pixels(self, *, light=None, albedo=False):
        lamp = self.surface_light if light is None else light
        return self._pixels(None, None if albedo else lamp)

    def diffuse_reading(self):
        """Return the diffuse RGB preview and unquantized linear luminance of its film."""
        if self.crop is None:
            raise ValueError("select a diffuse measurement region")
        signal = luminance(self.bare)
        return self._pixels(signal), signal

    def _pixels(self, signal_plane, light=None):
        engine = self.engine
        w, h = self.width, self.height
        step = engine.pixels_per_unit
        stack = engine.layers(self.crop, separate_glaze=self.glazed)
        offsets, amount, donor = (stack[key] for key in ("layer_offsets", "layer_amount", "layer_donor"))
        depth = None if self.diffuse else engine.surface("amount")
        tint = [engine.surface("glaze_abs_" + c, self.crop) for c in "rgb"] if self.glazed else None
        output = bytearray(self.bare)
        for pixel in range(w * h):
            start, end = offsets[pixel], offsets[pixel + 1]
            if start == end and (not tint or not any(channel[pixel] for channel in tint)):
                continue
            pos = 3 * pixel
            rgb = [self.srgb_linear[v] for v in self.bare[pos:pos + 3]]
            for i in range(start, end):
                rgb = self.paint.coat(rgb, min(1., donor[i] / amount[i]), amount[i])
            if tint:
                rgb = [v * math.exp(-2 * channel[pixel]) for v, channel in zip(rgb, tint)]
            if signal_plane is not None:
                signal_plane[pixel] = .2126*rgb[0] + .7152*rgb[1] + .0722*rgb[2]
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
        if light is not None:
            output = engine.illuminate(output, light)
        return w, h, output
