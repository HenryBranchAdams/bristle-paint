"""Test direct exterior release under sufficient local contact."""
from copy import deepcopy
import ctypes as ct
import hashlib
import json

import numpy as np

from contact_delivery import extend_body, gesture, start
from dwell_delivery import OUT as DWELL, intervention
from flick_loading import stocks
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/exterior-contact"
HOOKS = [
    ("struct Engine {", "struct Engine {\n    float local_exterior_gain=-1.f;"),
    ("                expose(c, t, distance, width);\n                float exposed_tooth",
     """                float local_exterior=0;
                if (local_exterior_gain>=0 && full_indent_um>0 && shape>0) {
                    // At the native pitch the contact sample is the cell's actual
                    // ground and paint height. Keep the original contact shape.
                    float overlap_um=float(a.nominal_approach*full_indent_um+free_surface_um(c));
                    local_exterior=ease((overlap_um-12.5f)/37.5f);
                }
                expose(c, t, distance, width);
                float exposed_tooth"""),
    ("                float demand = wanted * shape * contact_grain * (1.f - .97f * peel) * cell_area;",
     """                float demand = wanted * shape * contact_grain * (1.f - .97f * peel) * cell_area;
                float exterior_request=0;
                if (local_exterior_gain>=0)
                    exterior_request=wanted*shape*local_exterior*(1.f-.97f*peel)*cell_area;"""),
    ("                    demand *= blend(1.f, free, crown_contact);",
     """                    demand *= blend(1.f, free, crown_contact);
                    exterior_request *= blend(1.f, free, crown_contact);"""),
    ("                qs += std::min(skin_left - qs, uncovered);\n                qs *= 1.f - flank;",
     """                const float exterior_fallback=std::min(skin_left-qs,uncovered);
                if (local_exterior_gain>=0 && full_indent_um>0) {
                    const float preferred=exterior_request*coat_share*local_exterior_gain;
                    qs=std::min(skin_left,preferred+exterior_fallback);
                } else {
                    qs+=exterior_fallback;
                }
                qs *= 1.f - flank;"""),
]
ABI = """
extern "C" void set_local_exterior(Engine *e,float gain) { e->local_exterior_gain=gain; }
"""


def calibrate(doc, load, wipe, target, action, gross):
    def dose(gain):
        with Engine(doc) as brush:
            start(brush, load, wipe, target)
            brush.lib.set_local_exterior(brush.handle, gain)
            brush.apply(action)
            return brush.stats()["last_stroke"]["deposited"]
    fixed = dose(1.)
    low, high = (0.,1.) if fixed>gross else (1.,4.)
    qlo, qhi = (dose(low),fixed) if fixed>gross else (fixed,dose(high))
    if not qlo<=gross<=qhi:
        return None
    for _ in range(8):
        # Interpolate in the bracket to avoid multiple near-identical full pulls.
        gain=low+(gross-qlo)/(qhi-qlo)*(high-low)
        q=dose(gain)
        if abs(q-gross)<.001*max(1.,gross):
            return gain
        if q>gross:
            high,qhi=gain,q
        else:
            low,qlo=gain,q
    return gain


def pull(brush, action, rect):
    fragments=[]
    brush.apply(action,transfer_sink=lambda b:fragments.append(bytes(b)))
    tape=np.frombuffer(b"".join(fragments),EVENT)
    stats=brush.stats()
    gross=stats["last_stroke"]["deposited"]
    direct=float(tape["volume"][tape["kind"]==1].sum())
    np.testing.assert_allclose(tape["volume"][tape["kind"]>0].sum(),gross,atol=.001,rtol=0)
    _,balance=check_ledger(brush)
    if rect is None:
        return dict(gross=gross,direct=direct,balance=balance,picked=stats["tracer"]["last_picked_up"],
                    printed=stats["tracer"]["last_deposited"],displaced=stats["last_stroke"]["displaced_volume"])
    _,_,width,height=rect
    depth=np.asarray(brush.surface("amount",rect)).reshape(height,width)*brush.config["canvas"]["ground_map"]["paint_unit_um"]
    areas={"body":depth[14:86,84:width-70],"late":depth[14:86,width-218:width-88]}
    scores={k:dict(mean_um=float(v.mean()),p95_um=float(np.quantile(v,.95)),
                   above_1=float((v>=1.).mean()),above_5=float((v>=5.).mean()),
                   bare=float((v==0.).mean())) for k,v in areas.items()}
    rgb=image_at(brush,rect).tobytes()
    return dict(gross=gross,direct=direct,balance=balance,scores=scores,rgb_sha256=hashlib.sha256(rgb).hexdigest(),
                occupied_contacts=len(set(zip(tape["x"][tape["kind"]==1],tape["y"][tape["kind"]==1]))))


def wet_test(lib, gain):
    stock=json.loads((ROOT/"studies/artist-flat.json").read_text())
    results=[]
    for mode in (-1.,gain):
        with Engine(stock) as brush:
            for action in stock["actions"][:4]:
                brush.apply(action)
            results.append(dict(gain=mode,crossing=pull(brush,stock["actions"][4],None),receivers=[]))
            lib.set_local_exterior(brush.handle,mode)
            for action in receiver_actions(stock):
                results[-1]["receivers"].append(pull(brush,action,None))
    assert results[0]["crossing"]==results[1]["crossing"]
    return results


def main():
    ref=json.loads((DWELL/"comparison.json").read_text())
    assert ref["kernel"]==NATIVE_ID
    rows=[]
    with kernel(ABI,HOOKS) as lib:
        lib.set_local_exterior.argtypes=[ct.c_void_p,ct.c_float]
        lib.set_local_exterior.restype=None
        for support in ("prepared","smooth"):
            doc,_=study(.86,support)
            load=doc["actions"][0]
            next_pulls=deepcopy(doc["actions"][2:4])
            extend_body(doc)
            stroke=doc["actions"][1]
            extent=round(stroke["points"][-1][1])+26
            with Engine(doc) as b:
                b.apply(dict(load,amount=.2))
                target=stocks(b).sum()
            for wipe,pressure in (("Even",.20),("Wipe left",.58)):
                command=intervention(stroke,pressure,"unchanged")[0]
                gross=next(x["gross"] for x in ref["rows"] if (x["support"],x["wipe"],x["intervention"])==
                           (support,wipe,"unchanged"))
                fitted=calibrate(doc,load,wipe,target,command,gross) if wipe=="Even" else None
                cases=[("stock",-1.),("gain 1",1.)]
                if fitted is not None:
                    cases.append(("matched first",fitted))
                for name,gain in cases:
                    with Engine(doc) as b:
                        start(b,load,wipe,target)
                        lib.set_local_exterior(b.handle,gain)
                        first=pull(b,command,(0,0,extent,100))
                        if name=="stock":
                            assert first["gross"]==gross
                        elif name=="matched first":
                            np.testing.assert_allclose(first["gross"],gross,atol=.002,rtol=.003)
                        later=[]
                        for p in next_pulls:
                            b.apply(gesture(p,pressure))
                            later.append(b.stats()["last_stroke"]["deposited"])
                            check_ledger(b)
                        rows.append(dict(support=support,wipe=wipe,pressure=pressure,name=name,gain=gain,first=first,later=later))
                        print(support,wipe,name,round(gain,4),round(first["gross"],3),first["scores"]["body"],flush=True)
        prepared_gain=next((row["gain"] for row in rows if (row["support"],row["wipe"],row["name"])==
                            ("prepared","Even","matched first")),1.)
        wet=wet_test(lib,prepared_gain)
    save(OUT / "local-gate.json", dict(kernel=NATIVE_ID,
        method="Local normal overlap uses the simulated per-cell ground plus film height before direct transfer. "
               "The preferred direct exterior demand replaces the existing grain multiplier with a smooth gate "
               "from 12.5 to 50 um. Crown control, fallback, footprint, tip demand and finite skin stock remain. "
               "Changed canvas or brush states can feed back into subsequent ordinary contact. At the 50 um "
               "native pitch these are per-cell values and do not resolve subcell contact.",
        rows=rows,wet=wet))


if __name__ == "__main__":
    main()
