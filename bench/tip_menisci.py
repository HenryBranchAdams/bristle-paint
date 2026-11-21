"""Test mechanical attraction between nearby wet tips without changing paint exchange."""

import ctypes as ct
from copy import deepcopy
import json

import numpy as np
from PIL import Image, ImageDraw

from contact_delivery import extend_body, gesture, start
from flick_loading import stocks
from relief_displacement import kernel
from second_pull import study
from track_takeover import OUT as CONTROL, traced_pull, travel
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/tip-menisci"
MODES = ("Stock", "Ferrule neighbors", "Moving neighbors")
TRIAL = r"""
    static void tip_menisci(Brush &brush, int mode, float dt, bool pressed) {
        auto &hairs = brush.hairs;
        size_t n = hairs.size();
        auto &links = brush.meniscus_links;
        links.resize(n*n);
        std::vector<std::pair<float,float>> pull(n);
        for (size_t i=0; i<n; ++i) {
            Hair &a=hairs[i];
            for (size_t j=i+1; j<n; ++j) {
                Hair &b=hairs[j];
                float dx=b.x-a.x, dy=b.y-a.y;
                float span=std::hypot(dx,dy), width=a.radius+b.radius;
                auto &attached=links[i*n+j];
                bool eligible=pressed && a.supported() && b.supported() && a.outer>0 && b.outer>0;
                // The numbers are experimental and in effective footprint
                // radii. Resolved x/y locations have no measured 3D fiber gap.
                attached=eligible && (mode==1 ? j==i+1 : span <= (attached ? 1.25f : .90f)*width);
                if (!attached || span<=.42f*width)
                    continue;
                float pull_fraction=.4f*std::sqrt(a.outer*b.outer)*
                    std::min(span-.42f*width,.6f*width)/span;
                pull[i].first+=dx*pull_fraction;
                pull[i].second+=dy*pull_fraction;
                pull[j].first-=dx*pull_fraction;
                pull[j].second-=dy*pull_fraction;
            }
        }
        float response=-std::expm1(-dt/.024f);
        for (size_t i=0; i<n; ++i) {
            Hair &a=hairs[i];
            a.meniscus_x=pressed && a.supported() ? blend(a.meniscus_x,pull[i].first,response) : 0.f;
            a.meniscus_y=pressed && a.supported() ? blend(a.meniscus_y,pull[i].second,response) : 0.f;
        }
    }
"""
HOOKS = [
    ("struct Engine {", "struct Engine {\n    int meniscus_trial=0;"),
    ("    Paint lateral_in;", "    float meniscus_x=0, meniscus_y=0;\n    Paint lateral_in;"),
    ("    std::vector<Hair> hairs;", "    std::vector<Hair> hairs;\n    std::vector<unsigned char> meniscus_links;"),
    ("    void wet_bundles(Brush &b,", TRIAL + "\n    void wet_bundles(Brush &b,"),
    ("        b.exterior_fill = exterior / capacity;", """        if (meniscus_trial)
            tip_menisci(b,meniscus_trial,dt,airborne_seconds<0 && p.pressure>0);
        b.exterior_fill = exterior / capacity;"""),
    ("            float target_x = float(p.x) + cs * cross - sn * depth,\n"
     "                  target_y = float(p.y) + sn * cross + cs * depth;",
     """            float target_x = float(p.x) + cs * cross - sn * depth,
                  target_y = float(p.y) + sn * cross + cs * depth;
            if (meniscus_trial) {
                target_x+=a.meniscus_x;
                target_y+=a.meniscus_y;
            }"""),
]
ABI = r"""
extern "C" void set_tip_menisci(Engine *e,int mode) { e->meniscus_trial=mode; }
extern "C" int pair_switch() {
    Brush b{};
    b.hairs.resize(3);
    for (auto &a:b.hairs) {
        a.radius=.5f;
        a.y=0;
        a.down=a.mechanical_contact=true;
        a.outer=.6f;
    }
    b.hairs[0].x=0;
    b.hairs[1].x=.62f;
    b.hairs[2].x=2.f;
    Engine::tip_menisci(b,2,.024f,true);
    if (!b.meniscus_links[1] || b.meniscus_links[2] || b.meniscus_links[5]) return 1;
    if (!(b.hairs[0].meniscus_x>0 && b.hairs[1].meniscus_x<0)) return 2;
    b.hairs[1].x=1.05f;
    Engine::tip_menisci(b,2,.024f,true);
    if (!b.meniscus_links[1] || b.meniscus_links[5]) return 3;
    b.hairs[1].x=1.5f;
    b.hairs[2].x=.7f;
    Engine::tip_menisci(b,2,.024f,true);
    if (b.meniscus_links[1] || !b.meniscus_links[2] || !b.meniscus_links[5]) return 4;
    float net=b.hairs[0].meniscus_x+b.hairs[1].meniscus_x+b.hairs[2].meniscus_x;
    if (std::abs(net)>1.e-6f) return 5;
    Engine::tip_menisci(b,2,.024f,false);
    if (b.meniscus_links[1] || b.meniscus_links[2] || b.meniscus_links[5]) return 6;
    return 0;
}
"""


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = json.loads((CONTROL / "tracks-1.json").read_text())
    assert baseline["kernel"] == NATIVE_ID
    rows = []
    with kernel(ABI, HOOKS) as lib:
        lib.set_tip_menisci.argtypes = [ct.c_void_p, ct.c_int]
        lib.set_tip_menisci.restype = None
        lib.pair_switch.argtypes = []
        lib.pair_switch.restype = ct.c_int
        assert lib.pair_switch() == 0
        for support in ("prepared", "smooth"):
            doc, _ = study(.86, support)
            load = doc["actions"][0]
            prints = deepcopy(doc["actions"][2:4])
            extend_body(doc)
            path = doc["actions"][1]
            extent = round(path["points"][-1][1]) + 26
            with Engine(doc) as brush:
                brush.apply(dict(load, amount=.2))
                target = stocks(brush).sum()
            cases = (("Even", .20), ("Wipe left", .58), ("Loaded", .58))
            plate = Image.new("RGB", (extent, 118 * len(cases) * len(MODES)), "#faf8f4")
            draw = ImageDraw.Draw(plate)
            for j, (wipe, peak) in enumerate(cases):
                for mode, name in enumerate(MODES):
                    with Engine(doc) as brush:
                        lib.set_tip_menisci(brush.handle, mode)
                        start(brush, load, wipe, target)
                        first, image = traced_pull(brush, travel(path, peak, "straight", 1), 0, True, extent)
                        prints_out = [traced_pull(brush, gesture(p, peak), n, False, 300)[0]
                                      for n, p in enumerate(prints, 1)]
                    if mode == 0:
                        expected = next(r for r in baseline["rows"]
                                        if (r["support"], r["wipe"], r["arm"]) == (support, wipe, "straight"))
                        assert first == expected["first"] and prints_out == expected["landings"]
                    rows.append(dict(support=support, wipe=wipe, mode=name, first=first, prints=prints_out))
                    y = 118 * (j * len(MODES) + mode)
                    draw.text((4, y + 3), f"{wipe}  /  {name}", fill="black")
                    plate.paste(image, (0, y + 17))
                    print(support, wipe, name, flush=True)
            plate.save(OUT / f"{support}.png")
    save(OUT / "comparison.json", dict(kernel=NATIVE_ID, pair_switch="passed", rows=rows))


if __name__ == "__main__":
    run()
