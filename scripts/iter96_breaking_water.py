"""The Last Gate of Day. Run at --width 2160 for native 4K."""
import argparse
import hashlib
import json
from time import perf_counter

import numpy as np
from PIL import Image

from iter93_architectural_beacon import (
    Engine, GGXPanelRelighter, PlannerResolution, ROOT, breaking_water_pass,
    check_scanline_periodicity, make_document, paint, rgb_from_engine,
)


def headland(eng, s):
    rng = np.random.default_rng(960)
    rand = rng.uniform

    def drag(path, color, size, opacity=.82, depth=48):
        eng.broad_wash_stroke(np.asarray(path)*s, "#" + color, width_px=max(1, size*s),
                              opacity=opacity, depth_um=depth, bristle_rib_strength=.075,
                              seed=int(rng.integers(2**31)))

    def plane(path, color, depth=60, opacity=.94):
        eng.polygonal_oil_plane(np.asarray(path)*s, "#" + color, depth_um=depth,
                                opacity=opacity, edge_feather_px=1.5*s,
                                texture_strength=.23, seed=int(rng.integers(2**31)))

    # A gap of burning sky beneath the storm front.
    for y, color in enumerate(("1a1c31", "2d2944", "583145", "a14338", "ee5727",
                               "ff892b", "ffcd64", "ffa633", "d34c22")):
        drag([(-330, 75*y), (245, 75*y-20), (865, 75*y)], color, 228)
    for _ in range(265):
        x = rand(-30, 570)
        y = rand(-40, 385) - .32*x
        length = rand(55, 232)
        color = rng.choice(["292334", "161e30", "513244", "311f32", "9b4138"])
        drag([(x-length, y+.34*length), (x, y), (x+length, y-.21*length)],
             color, min(rand(8, 98), length*.44), rand(.24, .85))
    theta = np.linspace(0, 2*np.pi, 96, endpoint=False)
    plane(np.column_stack((311+53*np.cos(theta), 465+53*np.sin(theta))), "fff4aa", 106)
    for _ in range(53):
        x, y = rand(0, 540), rand(320, 560)
        drag([(x-120, y+9), (x, y), (x+64, y-7)], rng.choice(["bc3925", "ffb537"]),
             rand(2, 15), rand(.15, .62))

    for y in range(580, 1060, 54):
        drag([(-365, y+6), (230, y), (900, y-6)], "102635", 149)
    for _ in range(950):
        x, y = rand(-60, 615), rand(518, 995)
        k = (y-530)/440
        length = rand(10, 62)*(.72+k)
        rise = (.26+k)*rand(-15, 36)
        gold = abs(x-311) < rand(8, 48+124*k)
        color = rng.choice(["fc7023", "ffca52", "e53e19", "fff297"] if gold else
                           ["132131", "2e4b58", "644052", "131e2d", "46717b"])
        t = np.linspace(-1, 1, 12)
        wave = rand(2, 6+10*k)*np.sin(4*t + x*.03 + y*.05)
        drag(np.column_stack((x+t*length, y-rise*t+wave)),
             color, rand(2, 12+18*k) * (.55 if gold else 1), rand(.32, .97), 72)

    for _ in range(205):
        y = rand(520, 966)
        x = rng.normal(310, 10+.14*(y-550))
        span = rand(3, 11+.04*(y-520))
        drag([(x-span, y+rand(-2, 10)), (x, y-3), (x+span, y-rand(-4, 12))],
             rng.choice(["ff6023", "ffad3c", "ffdf88"]), rand(2, 9), .87, 96)

    # Two feet of a single wave-cut basalt arch, facing into the light.
    rim = [(-10, 312), (70, 274), (103, 185), (132, 210), (161, 205),
           (204, 284), (258, 306), (304, 301), (330, 326), (377, 307),
           (398, 221), (426, 246), (450, 142), (483, 113), (499, 179),
           (550, 190)]
    rock = np.random.default_rng(446)
    broken = []
    for a, b in zip(rim, rim[1:]):
        for t in np.arange(0, 1, .125):
            p = a + t*np.subtract(b, a)
            broken.append(p + [0, rock.normal(0, 6)])
    plane([*broken, rim[-1], (550, 710), (400, 710), (417, 606), (393, 462),
           (371, 415), (318, 376), (289, 370), (246, 389), (205, 453),
           (173, 572), (192, 728), (16, 728), (-10, 671)], "121320", 105)
    for x, y in broken:
        z = min(rock.uniform(18, 85), (362-y)*.7)
        w = rock.uniform(4, 15)
        plane([(x, y), (x+w, y+15), (x+w*.3, y+z), (x-w*.5, y+z*1.35)],
              rock.choice(["422734", "251b2a", "562832", "171625"]), 10, .28)
    for sign, x0, y0, bottom in [(1, 105, 193, 728), (-1, 475, 131, 710)]:
        for _ in range(120):
            x = x0 + sign*rand(-94, 46)
            y = rand(y0+86, bottom-30)
            length = min(rand(12, 168), bottom-y, y-y0-54, y-322)
            if length < 3:
                continue
            drag([(x-8*sign, y+length), (x, y), (x+rand(-9, 9), y-length)],
                 rng.choice(["231d2a", "111522", "47303b", "101420"]),
                 rand(5, 39), rand(.25, .86))
    for edge in [[(192, 724), (173, 572), (205, 453), (246, 389), (289, 370)],
                 [(400, 710), (417, 606), (393, 462), (371, 415), (318, 376)]]:
        for a, b in zip(edge, edge[1:]):
            for _ in range(18):
                t = rand(.16, .84)
                p = np.array(a) + t*np.subtract(b, a)
                p[0] += rng.normal(0, 5)
                d = np.subtract(b, a)*rand(.03, .16)
                drag([p-d, p, p+d], rng.choice(["ff9a26", "b4371e", "893422"]),
                     rand(1, 8), rand(.4, .96), 88)


def render(width):
    h = width * 16 // 9
    res = PlannerResolution(width, h)
    s = res.scale
    out = ROOT / "work/iter96" / str(width)
    out.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    with Engine(make_document(width, h, res)) as eng:
        headland(eng, s)
        metrics = {"block_in_s": perf_counter()-start}
        for arm in ("control", "surge"):
            if arm == "surge":
                start = perf_counter()
                strokes = 0
                for x, y, size, seed in [(104, 728, 176, 961), (475, 710, 150, 971)]:
                    strokes += breaking_water_pass(
                        eng, np.array([x, y])*s, size*s,
                        ("#141523", "#251c29", "#893422")[::1 if x < 300 else -1],
                        water_color="#233b4b", foam_color="#ffcb88", rng_seed=seed,
                        impact_left=x > 300,
                    )
                metrics.update(contact_s=perf_counter()-start, operations=strokes)
            rgb = rgb_from_engine(eng, width, h)
            depth = np.asarray(eng.surface("free_surface_um"), np.float32).reshape(h, width)
            hero = GGXPanelRelighter(rgb, depth, 170.).render(132., 31.)
            image = Image.fromarray(hero)
            image.save(out / f"{arm}.png")
            image.resize((540, 960), Image.Resampling.LANCZOS).save(out / f"{arm}-preview.png")
            for name, box in [("sky", (150, 42, 305, 166)), ("foot", (14, 650, 209, 835)),
                              ("sun", (220, 350, 405, 555))]:
                image.crop(tuple(round(v*s) for v in box)).save(out / f"{arm}-{name}.png")
            # Follow both original, straight rock cutoffs. Compare the two
            # strips just above and below each edge, avoiding the corners.
            jumps = []
            aligned = []
            for x0, x1, y in [(29, 179, 728), (409, 529, 710)]:
                band = hero[round((y-3)*s):round((y+3)*s), round(x0*s):round(x1*s)]
                upper, lower = np.array_split(band @ [.299, .587, .114], 2)
                jumps.extend(abs(upper.mean(0)-lower.mean(0)))
                # A bright oblique crest also raises contrast. Check how often
                # the strongest vertical gradient still falls on the straight cut.
                radius = round(12*s)
                mid = round(y*s)
                patch = hero[mid-radius:mid+radius, round(x0*s):round(x1*s)]
                gradient = abs(np.diff(patch @ [.299, .587, .114], axis=0))
                aligned.extend((abs(gradient.argmax(0)+1-radius) <= s) &
                               (gradient.max(0) > 1))
            metrics[arm] = dict(seam_luma=float(np.mean(jumps)),
                                aligned_fraction=float(np.mean(aligned)),
                                sha256=hashlib.sha256(hero.tobytes()).hexdigest(),
                                scanline=check_scanline_periodicity(hero))
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(metrics)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--storm", action="store_true", help="apply to the Iter 95 control")
    args = parser.parse_args()
    if args.storm:
        paint(args.width, "architectural", ROOT / "work/iter96" / str(args.width) / "storm",
              polygonal_facets=True, breaking_water=True, iteration=96, title="Storm transfer")
    else:
        render(args.width)
