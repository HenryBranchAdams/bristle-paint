"""Place actual native renders and registered details on one comparison sheet."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from render import ROOT, SCALE


WIDTH, MARGIN, GUTTER = 2100, 53, 44
COLUMN = (WIDTH - 2 * MARGIN - GUTTER) // 2
FULL, INTERNAL_GAP = 586, 18
DETAIL = COLUMN - FULL - INTERNAL_GAP
INK, SECONDARY, RULE = "#202525", "#505957", "#c7c8c1"
EVIDENCE = ROOT / "evidence"
FONTS = Path("/System/Library/Fonts")
ROWS = [
    # Material-space view and detail bounds are shared by both engine versions.
    ("Loaded pull", "Blue on paper", "loaded-pull", (37, 58, 364, 214), (152, 107, 222, 149), 292),
    ("Dry tail", "Teal on paper", "dry-tail", (13, 17, 726, 151), (435, 60, 510, 103), 217),
    ("Wet crossing", "Violet across wet yellow on primed canvas", "wet-crossing",
     (54, 0, 452, 211), (244, 82, 315, 128), 315),
]


def typeface(size, style="regular"):
    if style == "serif":
        return ImageFont.truetype(str(FONTS / "Supplemental/Baskerville.ttc"), size)
    return ImageFont.truetype(str(FONTS / "Avenir Next.ttc"), size, index=2 if style == "bold" else 7)


def actual_crop(im, bounds):
    return im.crop(tuple(value * SCALE for value in bounds))


def fit(im, width, height):
    factor = min(width / im.width, height / im.height)
    size = (round(im.width * factor), round(im.height * factor))
    # A magnified crop linearly interpolates the engine pixels, with no extra
    # sharpening. Normal views use area-resampled pixels when reduced.
    method = Image.Resampling.BILINEAR if factor > 1 else Image.Resampling.LANCZOS
    return im.resize(size, method)


def draw_corners(draw, position, size, view, detail):
    vx, vy, right, bottom = view
    left = position[0] + round(size[0] * (detail[0] - vx) / (right - vx))
    top = position[1] + round(size[1] * (detail[1] - vy) / (bottom - vy))
    end = position[0] + round(size[0] * (detail[2] - vx) / (right - vx))
    low = position[1] + round(size[1] * (detail[3] - vy) / (bottom - vy))
    for line in ([(left, top + 12), (left, top), (left + 12, top)],
                 [(end - 12, low), (end, low), (end, low - 12)]):
        draw.line(line, fill="#f5f1e5", width=5)
        draw.line(line, fill="#343b38", width=2)


def main(evidence=EVIDENCE, output=None, title="Color and bristle texture", columns=None):
    y = 215
    height = y + sum(row[-1] + 70 for row in ROWS) + 61
    sheet = Image.new("RGB", (WIDTH, height), "#f8f7f3")
    draw = ImageDraw.Draw(sheet)
    draw.text((MARGIN, 30), title, font=typeface(62, "serif"), fill=INK, anchor="lt")
    if columns is None:
        columns = (("baseline", "Before"), ("revised", "After"))
    for i, (_, label) in enumerate(columns):
        x = MARGIN + i * (COLUMN + GUTTER)
        draw.text((x, 119), label, font=typeface(37, "bold"), fill=INK, anchor="lt")
        draw.line((x, 170, x + COLUMN, 170), fill=INK, width=2)
        draw.text((x, 181), "Full stroke", font=typeface(22), fill=SECONDARY, anchor="lt")
        draw.text((x + FULL + INTERNAL_GAP, 181), "Detail", font=typeface(22), fill=SECONDARY, anchor="lt")

    for title, note, name, view, detail, image_height in ROWS:
        draw.line((MARGIN, y, WIDTH - MARGIN, y), fill=RULE)
        row_label = typeface(32, "bold")
        draw.text((MARGIN, y + 15), title, font=row_label, fill=INK, anchor="lt")
        note_x = MARGIN + round(draw.textlength(title, font=row_label)) + 22
        draw.text((note_x, y + 22), note, font=typeface(23), fill=SECONDARY, anchor="lt")
        top = y + 54
        for i, (version, _) in enumerate(columns):
            x = MARGIN + i * (COLUMN + GUTTER)
            with Image.open(evidence / version / (name + ".png")) as im:
                whole = fit(actual_crop(im, view), FULL, image_height)
                close = fit(actual_crop(im, detail), DETAIL, image_height)
            whole_xy = (x + (FULL - whole.width) // 2, top + (image_height - whole.height) // 2)
            close_xy = (x + FULL + INTERNAL_GAP + (DETAIL - close.width) // 2,
                        top + (image_height - close.height) // 2)
            sheet.paste(whole, whole_xy)
            sheet.paste(close, close_xy)
            draw_corners(draw, whole_xy, whole.size, view, detail)
        y += image_height + 70

    draw.line((MARGIN, y, WIDTH - MARGIN, y), fill=RULE)
    draw.text((MARGIN, y + 18), "Corner marks locate each detail. Both versions use the same gesture, paint load, ground, light and render scale.",
              font=typeface(22), fill=SECONDARY, anchor="lt")
    sheet.save(output or ROOT / "oil-paint-swatch-sheet.png", optimize=True)


if __name__ == "__main__":
    main()
