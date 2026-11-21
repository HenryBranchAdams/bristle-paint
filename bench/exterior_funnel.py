"""Trace local accepted exterior demand without changing the footprint rule."""
from copy import deepcopy
import ctypes as ct
import hashlib
import json

import numpy as np

from contact_delivery import extend_body, gesture, start
from dwell_delivery import CASES, intervention
from flick_loading import stocks
from live_squeeze import EVENT
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/exterior-contact"
FIELDS = (
    "footprint potential", "after support intersection", "after combined-fill release",
    "after grain", "after crown uptake", "allocated exterior demand", "exterior available",
    "exterior fallback", "actual direct exterior", "actual direct interior",
    "nominal cells", "supported cells", "positive accepted cells", "extra ablated exterior before flank",
)
HOOKS = [
    ("struct Engine {", """struct Engine {
    bool exterior_release_trial=false;
    double ablation_entry=0, ablation_lift=0;
    std::array<std::array<double,14>,3> exterior_funnel{};"""),
    ("        float wanted = draw * (.40f + .49f * fullness) * release * (1.f - .92f * skim);",
     """        float wanted = draw * (.40f + .49f * fullness) * release * (1.f - .92f * skim);
        const float no_low_fill = draw * (.40f + .49f * fullness) * (1.f - .92f * skim);
        auto &funnel=exterior_funnel[current_pose_ms<ablation_entry ? 0 :
                                     current_pose_ms<ablation_lift ? 1 : 2];"""),
    ("                Cell &c = canvas[size_t(iy) * w + ix];\n                float pickup_shape = 0;",
     """                if (trace) {
                    funnel[0]+=double(no_low_fill)*shape*(1.f-.97f*peel)*cell_area;
                    funnel[10]+=shape>0;
                }
                Cell &c = canvas[size_t(iy) * w + ix];
                float pickup_shape = 0;"""),
    ("                float demand = wanted * shape * contact_grain * (1.f - .97f * peel) * cell_area;",
     """                float demand = wanted * shape * contact_grain * (1.f - .97f * peel) * cell_area;
                float uncapped = no_low_fill * shape * contact_grain * (1.f - .97f * peel) * cell_area;
                if (trace) {
                    funnel[1]+=double(no_low_fill)*shape*(1.f-.97f*peel)*cell_area;
                    funnel[2]+=double(wanted)*shape*(1.f-.97f*peel)*cell_area;
                    funnel[3]+=demand;
                    funnel[11]+=shape>0;
                }"""),
    ("                    demand *= blend(1.f, free, crown_contact);",
     """                    demand *= blend(1.f, free, crown_contact);
                    uncapped *= blend(1.f, free, crown_contact);"""),
    ("                float qs = std::min(skin_left, demand * coat_share);",
     """                float qs = std::min(skin_left, demand * coat_share);
                if (trace) {
                    funnel[4]+=demand;
                    funnel[5]+=double(demand)*coat_share;
                    funnel[6]+=qs;
                    funnel[12]+=demand>0;
                }"""),
    ("                qs += std::min(skin_left - qs, uncovered);\n                qs *= 1.f - flank;",
     """                if (trace) funnel[7]+=std::min(skin_left-qs,uncovered);
                qs += std::min(skin_left - qs, uncovered);
                if (exterior_release_trial) {
                    float add=std::min(skin_left-qs,std::max(0.f,uncapped-demand)*coat_share);
                    if (trace) funnel[13]+=add;
                    qs+=add;
                }
                qs *= 1.f - flank;
                if (trace) {
                    funnel[8]+=qs;
                    funnel[9]+=qt;
                }"""),
]
ABI = """
extern "C" void set_exterior_funnel(Engine *e,int mode,double entry,double lift) {
    e->exterior_release_trial=mode!=0;
    e->ablation_entry=entry;
    e->ablation_lift=lift;
    e->exterior_funnel={};
}
extern "C" void read_exterior_funnel(Engine *e,double *out) {
    for(const auto &phase:e->exterior_funnel)
        for(double value:phase) *out++=value;
}
"""


def run():
    with kernel(ABI, HOOKS) as lib:
        lib.set_exterior_funnel.argtypes = [ct.c_void_p,ct.c_int,ct.c_double,ct.c_double]
        lib.set_exterior_funnel.restype = None
        lib.read_exterior_funnel.argtypes = [ct.c_void_p,np.ctypeslib.ndpointer(dtype=np.float64,flags="C_CONTIGUOUS")]
        lib.read_exterior_funnel.restype = None
        baseline = json.loads((ROOT/"outputs/paint-physics/evidence/dwell-delivery/comparison.json").read_text())
        assert baseline["kernel"] == NATIVE_ID
        rows = []
        for support in ("prepared", "smooth"):
            doc, _ = study(.86, support)
            load = doc["actions"][0]
            prints = deepcopy(doc["actions"][2:4])
            extend_body(doc)
            stroke = doc["actions"][1]
            extent = round(stroke["points"][-1][1]) + 26
            with Engine(doc) as brush:
                brush.apply(dict(load, amount=.2))
                target = stocks(brush).sum()
            for wipe, peak in CASES:
                reference = next(row for row in baseline["rows"] if
                                 (row["support"],row["wipe"],row["intervention"]) == (support,wipe,"unchanged"))
                command = intervention(stroke, peak, "unchanged")[0]
                for variant in (0, 1):
                    with Engine(doc) as brush:
                        start(brush,load,wipe,target)
                        initial = stocks(brush).sum(axis=0).tolist()
                        entry, release = command["points"][1][0], command["points"][-2][0]
                        samples, blocks = [], []
                        lib.set_exterior_funnel(brush.handle,variant,entry,release)

                        def observe(ms):
                            if entry <= ms < release:
                                h=np.asarray(brush.hair_states("flat")).reshape(-1,14)
                                active=np.isin(h[:,4], (1,3))
                                samples.append([len(active),active.sum(),h[active,10].sum(),h[:,10].sum()])

                        brush.apply(command,observer=observe,interval_ms=3,transfer_sink=lambda b:blocks.append(bytes(b)))
                        tape=np.frombuffer(b"".join(blocks),EVENT)
                        raw=np.empty(3*len(FIELDS))
                        lib.read_exterior_funnel(brush.handle,raw)
                        phase=raw.reshape(3,len(FIELDS))
                        direct=tape["volume"][tape["kind"]==1].sum()
                        np.testing.assert_allclose(direct,phase[:,8:10].sum(),rtol=0,atol=1e-8)
                        stats=brush.stats()
                        gross=stats["last_stroke"]["deposited"]
                        if variant==0:
                            assert gross==reference["gross"]
                        _,balance=check_ledger(brush)
                        rect=(0,0,extent,100)
                        h=np.asarray(brush.surface("amount",rect)).reshape(100,extent)*doc["canvas"]["ground_map"]["paint_unit_um"]
                        windows={"central body":(84,extent-70),"late body":(round(stroke["points"][-2][1])-180,round(stroke["points"][-2][1])-50)}
                        scores={}
                        for label,(left,right) in windows.items():
                            a=h[14:86,left:right]
                            scores[label]=dict(x=[left,right],p95=float(np.quantile(a,.95)),
                                               above_1=float((a>=1).mean()),above_5=float((a>=5).mean()))
                        first_sha=hashlib.sha256(image_at(brush,rect).tobytes()).hexdigest()
                        later=[]
                        for p in prints:
                            brush.apply(gesture(p,peak))
                            later.append(brush.stats()["last_stroke"]["deposited"])
                            check_ledger(brush)
                        row=dict(support=support,wipe=wipe,peak=peak,variant=variant,initial=initial,
                                 final=stocks(brush).sum(axis=0).tolist(),gross=gross,later=later,balance=balance,
                                 h=scores,first_rgb_sha256=first_sha,mean_body_contact=np.mean(samples,axis=0).tolist(),
                                 phases=dict(zip(("entry","body","release"),(dict(zip(FIELDS,p)) for p in phase.tolist()))))
                        rows.append(row)
                        print(support,wipe,variant,round(gross,3),[round(float(v), 3) for v in phase[1]],flush=True)
    save(OUT / "funnel.json", dict(kernel=NATIVE_ID,
        method="Actual accepted-path replay. The first five stages are total direct demand before store allocation. "
               "Each hypothetical upstream factor is evaluated at the unchanged state of that tap. Supports and "
               "footprints may evolve via the normal model once the ablation changes the paint state. The only "
               "ablated term is low combined-fill release on the existing preferred exterior fraction below crown "
               "acceptance and with its stock limit intact. Interior debit is computed before this supplement.",
        rows=rows))


if __name__ == "__main__":
    run()
