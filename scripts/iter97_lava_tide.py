"""The Ocean Takes the Fire. Native oil study at a volcanic sea cliff."""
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


def paint_cliff(eng, s):
    rng = np.random.default_rng(970)
    uniform, pick, normal = rng.uniform, rng.choice, rng.normal

    def pull(points, color, width, opacity=.85, depth=42):
        eng.broad_wash_stroke(np.asarray(points)*s, "#" + color, width_px=max(1, s*width),
                              opacity=opacity, depth_um=depth, bristle_rib_strength=.13,
                              seed=int(rng.integers(2**31)))

    def plane(points, color, opacity=.9):
        eng.polygonal_oil_plane(np.asarray(points)*s, "#" + color, depth_um=62,
                                edge_feather_px=s*1.4, opacity=opacity,
                                texture_strength=.32, seed=int(rng.integers(2**31)))

    # Wind shears the plume inland, blue at the top and lit from below.
    for i, color in enumerate(("0d1323", "19263b", "373649", "643a45", "a73823",
                               "fd601e", "6b2524", "122639", "0c1a2a", "07101c")):
        y = 110*i
        pull([(-230, y+135), (210, y+10), (800, y-108)], color, 270)
    for _ in range(420):
        y = uniform(-80, 580)
        x = normal(270-.47*(520-y), 148)
        w = uniform(24, 152)
        pull([(x-w, y-w*.76), (x-.4*w, y-w*.14), (x+w, y+w*.3)],
             pick(["111927", "293648", "525463", "77707a"] if y < 280 else
                  ["552738", "f34e20", "241d2c", "ba533d"]), w*uniform(.18, .83),
             uniform(.21, .6))

    # A shelf of fractured basalt with a projecting lip.
    plane([(580, 80), (482, 128), (459, 182), (418, 187), (400, 242), (331, 236),
           (304, 266), (255, 276), (248, 313), (318, 352), (355, 599),
           (409, 676), (570, 721)], "110f18", .99)
    rock = np.random.default_rng(920)
    for _ in range(245):
        x = uniform(333, 585)
        y = uniform(304-.62*(x-335), 584)
        w, h = uniform(3, 36), uniform(16, 149)
        dx = rock.uniform(-.33, .19)*h
        plane([(x, y), (x+w, y-w*rock.uniform(-.8, 1.5)), (x+w*.85+dx, y+h*.57),
               (x+dx, y+h), (x-w*.19, y+h*.34)],
              pick(["100f16", "211b29", "101525", "522128", "321e29"]), uniform(.25, .83))

    # A stream spills over the shelf, breaks into a fan and falls into its own light.
    for _ in range(135):
        v = normal(0, 21)
        u = np.linspace(0, 1, 38)
        ridge = 101+171*u+15*np.sin(5*u)+v*(1.2-u)
        ridge += rock.normal(0, 4, u.size) + 9*np.sin(15*u+v)
        pull(np.column_stack((580-310*u, ridge)),
             pick(["dc2610", "ff5411", "ff9a16", "70231e"]), uniform(3, 22))
    for _ in range(175):
        x = rock.uniform(309, 566)
        u = (580-x)/310
        y = 101+171*u+15*np.sin(5*u)+np.clip(rock.normal(7, 15), -11, 34)
        w = rock.uniform(8, 37)
        eng.broad_wash_stroke(np.array([(x-w, y+w*.47), (x, y), (x+w, y-w*.7)])*s,
                              rock.choice(["#1a1420", "#51131c", "#200f18", "#ff9813"]),
                              width_px=s*rock.uniform(3, 24), opacity=.73, depth_um=55,
                              seed=int(rock.integers(2**31)))
    for _ in range(85):
        x = rock.normal(352, 16)
        y = rock.uniform(270, 420)
        length = rock.exponential(46)+11
        eng.broad_wash_stroke(np.array([(x, y), (x-5, y+length*.4),
                                        (x+7, y+length)])*s,
                              rock.choice(["#ec4112", "#8e1910", "#221620"]),
                              width_px=s*rock.uniform(1, 12), opacity=.44, depth_um=42,
                              seed=int(rock.integers(2**31)))
    t = np.linspace(0, 1, 25)
    for i in range(320):
        offset = np.clip(normal(0, 15 if i < 190 else 11), -27, 29)
        x = 295-129*t + 50*t*t + offset*(.48+1.7*t)
        y = 265+51*t+363*t*t + .28*offset
        x += np.cumsum(normal(0, 2.2, t.size))
        colors = (["7e1714", "b5210a", "ff3509", "ea2408"] if i < 190 else
                  ["ff7106", "ffb40a", "ffd74c", "fff6ac", "ff4803"])
        a = 0 if i < 190 else rng.integers(0, 18)
        b = 25 if i < 190 else min(25, a+rng.integers(3, 13))
        pull(np.column_stack((x, y))[a:b], pick(colors),
             uniform(6, 23) if i < 190 else uniform(3, 13), uniform(.51, .96), 93)

    # Cooling skins buckle and tear across the incandescent core. Keep
    # the hottest exposed slits near the centre of the falling sheet.
    crust = np.random.default_rng(979)
    for _ in range(115):
        y = crust.uniform(278, 536)
        u = (np.sqrt(51**2+4*363*(y-265))-51)/(2*363)
        d = crust.uniform(-1, 1)
        x = 295-129*u+50*u*u+d*(14+34*u)
        for j in range(crust.integers(3, 9)):
            w = crust.uniform(2, 13)
            dx = crust.uniform(-1, 1)*w
            color = crust.choice(["#8a1b0c", "#c72804", "#ff5805"] if abs(d)>.59 else
                                 ["#ffe171", "#ff9410", "#ff5208", "#ffc136"])
            eng.broad_wash_stroke(
                np.array([(x+w, y-w*.7), (x, y), (x+dx, y+w*1.5)])*s,
                color, width_px=s*w*crust.uniform(.45, 1.6), opacity=crust.uniform(.3, .85),
                depth_um=105, seed=int(crust.integers(2**31)))
            x += crust.normal(-1, 4)
            y += crust.uniform(1, 7)

    # Billowing steam undercuts the falling strands. A few sparks escape.
    for _ in range(335):
        x = normal(169, 110)
        y = 655 - abs(normal(0, 63)) - max(0, 193-x)*.4
        w = uniform(12, 68)
        pull([(x-w, y-w), (x, y-.63*w), (x+.46*w, y), (x+.48*w, y+w)],
             pick(["ff6912", "ffbe42", "fff4ab"] if abs(x-220)<80 else
                  ["49283a", "ba5340", "ff8856", "923526"]), w*.64, uniform(.1, .56))
    for _ in range(175):
        x = normal(225, 90)
        y = 628-abs(normal(0, 103))
        pull([(x, y), (x+uniform(-6, 6), y+uniform(3, 18))],
             pick(["ff4f04", "ffbf20", "fff6ac"]), uniform(1, 3), .83, 105)

    plane([(-20, 669), (140, 647), (245, 658), (439, 629), (570, 613),
           (570, 990), (-20, 990)], "0f2030", .99)
    for _ in range(930):
        x, y = uniform(-50, 590), uniform(651, 1030)
        y -= .115*(x-220)
        w = uniform(10, 86)
        rise = uniform(.13, .46)*w
        hot = abs(x-214) < uniform(16, 73+.4*(y-650))
        color = pick(["ff5410", "ff4820", "ffbe18", "a92032"] if hot else
                     ["163343", "3a4a57", "121a2a", "080e19", "692839"])
        pull([(x-w, y+rise), (x, y-uniform(1, 14)), (x+w, y-rise)], color,
             uniform(2, 13 if hot else 29), uniform(.26, .81))


def edge_metrics(band, slope):
    """Fraction of luma gradient magnitude along the wave or either canvas axis."""
    dy, dx = np.gradient(band @ [.299, .587, .114])
    strength = np.hypot(dx, dy)
    total = max(float(strength.sum()), 1e-9)
    aligned = abs(dx+slope*dy) < .15*strength
    axial = np.minimum(abs(dx), abs(dy)) < .09*strength
    return dict(wave_edge_share=float(strength[aligned].sum()/total),
                axial_edge_share=float(strength[axial].sum()/total))


def render(width, slope):
    h = width*16//9
    res = PlannerResolution(width, h)
    s = res.scale
    out = ROOT / "work/iter97" / str(width)
    out.mkdir(parents=True, exist_ok=True)
    arm = "control" if slope is None else "current"
    start = perf_counter()
    with Engine(make_document(width, h, res)) as eng:
        paint_cliff(eng, s)
        before = perf_counter()
        count = breaking_water_pass(
            eng, np.array([222, 667])*s, 253*s,
            ("#681d1c", "#ff4904", "#fff28a", "#ff8407", "#912623"),
            water_color="#362234", foam_color="#ffcb59", rng_seed=977, reflection_slope=slope,
        )
        end = perf_counter()
        rgb = rgb_from_engine(eng, width, h)
        depth = np.asarray(eng.surface("free_surface_um")).reshape(h, width)
        hero = GGXPanelRelighter(rgb, depth, 170.).render(132., 31.)
    image = Image.fromarray(hero)
    image.save(out / f"{arm}.png")
    image.resize((540, 960), Image.Resampling.LANCZOS).save(out / f"{arm}-preview.png")
    for name, box in [("sky", (40, 54, 168, 165)), ("fall", (150, 325, 315, 510)),
                      ("sea", (120, 662, 310, 834))]:
        image.crop(tuple(round(v*s) for v in box)).save(out / f"{arm}-{name}.png")
    band = hero[round(670*s):round(858*s), round(128*s):round(319*s)].astype(float)
    metrics = dict(block_s=before-start, water_s=end-before, operations=count,
                   warmth=float(np.mean(band[..., 0]-band[..., 2])),
                   **edge_metrics(band, -.30),
                   scanline=check_scanline_periodicity(hero),
                   sha256=hashlib.sha256(hero.tobytes()).hexdigest())
    (out / f"{arm}.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--width", type=int, default=540)
    parser.add_argument("--storm", action="store_true")
    args = parser.parse_args()
    if args.storm:
        out = ROOT / "work/iter97" / str(args.width) / "storm"
        paint(args.width, "architectural", out,
              polygonal_facets=True, breaking_water=True, reflection_slope=-.25,
              iteration=97, title="Storm transfer")
        # Run Iteration 96 with --storm first for the matched control.
        for version in ("iter96", "iter97"):
            path = ROOT / "work" / version / str(args.width) / "storm/painting.png"
            if path.exists():
                box = tuple(round(v*args.width/2160) for v in (1560, 3450, 2000, 3800))
                with Image.open(path) as frame:
                    print(version, edge_metrics(np.asarray(frame.crop(box)), -.25))
    else:
        for slope in [None, -.30]:
            render(args.width, slope)
