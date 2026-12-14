"""Choose a panel and brush kit for a blank oil journal."""
from base64 import b64decode, b64encode

from .engine import DAY, fields, number

MAX_PANEL_SIDE = 4096
MAX_PANEL_CELLS = 8_388_608


def mirrored_heightmap(ground, width, height, *, origin=(0, 0)):
    """Extend or crop the saved grid while preserving its native cell pitch."""
    source_width, source_height = ground["width"], ground["height"]
    source = b64decode(ground["height_um_f32le"])

    def reflected(index, size):
        offset = index % (2 * size)
        return min(offset, 2 * size - offset - 1)

    left, top = origin
    columns = [4 * reflected(x, source_width) for x in range(left, left + width)]
    row_bytes = 4 * source_width
    rows = []
    for y in range(source_height):
        row = source[y * row_bytes:(y + 1) * row_bytes]
        rows.append(b"".join(row[x:x + 4] for x in columns))
    return b64encode(b"".join(rows[reflected(y, source_height)] for y in range(top, top + height))).decode("ascii")


def apply_setup(document, setup):
    """Customize a fresh studio document, keeping the physical spacing of its cotton scan."""
    settings = ("palette", "brushes", "brush_profiles", "brush_heads", "brush_blend", "brush_tint", "tools",
                "oil_film_response", "coat_extinction", "optical_depth_scale")
    fields(setup, ("canvas", "wet_rework", *settings), "studio setup")
    panel = setup.get("canvas", {})
    fields(panel, ("width", "height", "paper", "origin", "preserve_physical_size", "smooth_ground", "resolution_scale"), "studio canvas")
    canvas = document["canvas"]
    width = number(panel.get("width", canvas["width"]), "canvas width", 1, MAX_PANEL_SIDE, True)
    height = number(panel.get("height", canvas["height"]), "canvas height", 1, MAX_PANEL_SIDE, True)
    if width * height > MAX_PANEL_CELLS:
        raise ValueError("canvas exceeds 8,388,608 pixels")
    origin = panel.get("origin", [0, 0])
    if not isinstance(origin, list) or len(origin) != 2 or any(type(i) is not int for i in origin):
        raise ValueError("canvas origin needs two integer pixel coordinates on the ground sample")
    ground = canvas["ground_map"]
    for flag in ("smooth_ground", "preserve_physical_size"):
        if flag in panel and not isinstance(panel[flag], bool):
            raise ValueError(f"{flag} must be a boolean")
    res_scale = number(panel.get("resolution_scale", 1.0), "resolution_scale", 0.25, 4.0)
    if panel.get("preserve_physical_size") and res_scale == 1.0 and canvas["width"] > 0:
        res_scale = width / float(canvas["width"])
    if panel.get("smooth_ground"):
        zeros = bytes(4 * width * height)
        ground.update(width=width, height=height, height_um_f32le=b64encode(zeros).decode("ascii"),
                      sample_id=f"Smooth gessoed museum panel (0 um) / {width}x{height}")
        canvas.update(width=width, height=height)
    elif (width, height) != (canvas["width"], canvas["height"]) or origin != [0, 0]:
        data = mirrored_heightmap(ground, width, height, origin=origin)
        ground.update(width=width, height=height, height_um_f32le=data,
                      sample_id=f"{ground['sample_id']} / {width}x{height} from ({origin[0]}, {origin[1]}), mirrored at edges")
        canvas.update(width=width, height=height)
    if res_scale != 1.0:
        if "pitch_mm" in ground:
            ground["pitch_mm"] = [p / res_scale for p in ground["pitch_mm"]]
        if "mm_per_unit" in ground:
            ground["mm_per_unit"] = ground["mm_per_unit"] / res_scale
    if "paper" in panel:
        canvas["paper"] = panel["paper"]
    for key in settings:
        if key in setup:
            document[key] = setup[key]
    if "wet_rework" in setup:
        if not isinstance(setup["wet_rework"], dict):
            raise ValueError("wet_rework must be an object")
        merged = dict(document.get("wet_rework", {}))
        merged.update(setup["wet_rework"])
        document["wet_rework"] = merged
        if merged.get("drying_clock") == "oil":
            document["open_seconds"] = DAY
    heads = document.get("brush_heads", {})
    feed = document.get("brush_feed")
    if isinstance(heads, dict) and "fan-v1" in heads.values() and feed and "by_brush" not in feed:
        brushes = document.get("brushes", {})
        if isinstance(brushes, dict):
            # Keep the starter's feed on its other brushes. A fan uses the
            # metering built into its saved head version.
            legacy_feed = {name: feed for name in brushes if heads.get(name) != "fan-v1"}
            if legacy_feed:
                document["brush_feed"] = {"by_brush": legacy_feed}
            else:
                del document["brush_feed"]
