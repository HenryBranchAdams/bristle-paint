"""Conservative pre-stroke movement of exterior paint among otherwise unchanged hairs."""
from copy import deepcopy
import ctypes as ct
import hashlib
import json

import numpy as np
from PIL import Image, ImageDraw

from blue_lanes import chroma
from contact_delivery import extend_body, gesture, start
from dwell_delivery import OUT as DWELL, intervention
from flick_loading import stocks
from live_squeeze import EVENT
from relief_displacement import kernel
from second_pull import image_at, study
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, ROOT, save
from wipe_delivery import frame

OUT = ROOT / "outputs/paint-physics/evidence/coat-placement"
HOOKS = [
    ("struct Engine {", """struct Engine {
    double place_entry=0,place_lift=0;
    std::array<std::array<double,2>,3> place_direct{};"""),
    ("                qs *= 1.f - flank;", """                qs *= 1.f - flank;
                if (trace) {
                    auto &phase=place_direct[trace->ms<place_entry ? 0 : trace->ms<place_lift ? 1 : 2];
                    phase[0]+=qt;
                    phase[1]+=qs;
                }""")
]
ABI = r"""
extern "C" void placement_start(Engine *e,double entry,double lift) {
    e->place_entry=entry;
    e->place_lift=lift;
    e->place_direct={};
}
extern "C" void placement_direct(Engine *e,double *out) {
    for (const auto &p:e->place_direct) for(double v:p) *out++=v;
}
extern "C" void placement_capacities(Engine *e,int tool,double *out) {
    for(const auto &h:e->brushes[tool].hairs) *out++=h.skin_capacity;
}
extern "C" float placement_move(Engine *e,int tool,int from,int to,float demand) {
    auto &hairs=e->brushes[tool].hairs;
    auto &a=hairs[from].skin;
    auto &b=hairs[to].skin;
    float room=std::max(0.f,hairs[to].skin_capacity-b.amount);
    float moved=a.remove(std::min(room,demand));
    b.add(moved,a.color);
    return moved;
}
"""
PTR = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")


def bind(lib):
    lib.placement_start.argtypes=[ct.c_void_p,ct.c_double,ct.c_double]
    lib.placement_start.restype=None
    lib.placement_direct.argtypes=[ct.c_void_p,PTR]
    lib.placement_direct.restype=None
    lib.placement_capacities.argtypes=[ct.c_void_p,ct.c_int,PTR]
    lib.placement_capacities.restype=None
    lib.placement_move.argtypes=[ct.c_void_p,ct.c_int,ct.c_int,ct.c_int,ct.c_float]
    lib.placement_move.restype=ct.c_float


def reallocate(brush, before, capacity, source, destination, total):
    skin=before[:,10].astype(float)
    room=np.maximum(0,capacity-skin)
    assert total<=skin[source].sum() and total<=room[destination].sum()
    payments=total*skin[source]/skin[source].sum()
    requests=total*room[destination]/room[destination].sum()
    moved=0.
    i=j=0
    while i<len(source) and j<len(destination):
        q=min(payments[i],requests[j])
        if q>0:
            accepted=brush.lib.placement_move(brush.handle,brush.brushes["flat"],
                                              int(source[i]),int(destination[j]),float(q))
            assert abs(q-accepted)<.00001
            moved+=accepted
        payments[i]-=q
        requests[j]-=q
        if payments[i]<=1e-10:
            i+=1
        if requests[j]<=1e-10:
            j+=1
    a=frame(brush)
    np.testing.assert_array_equal(a[:,[6,7,8,9,12,13]],before[:,[6,7,8,9,12,13]])
    np.testing.assert_allclose(a[:,10:12].sum(axis=0,dtype=float),before[:,10:12].sum(axis=0,dtype=float),atol=.00002,rtol=0)
    assert np.all(a[:,10]<=capacity)
    assert abs(total-moved)<.00001
    return moved


def metrics(image, blank, depth, paint, selected):
    q=depth[selected]
    backing=chroma(blank[selected])
    blue=(chroma(image[selected])-backing)/(chroma(paint)-backing)
    return dict(mean_um=float(q.mean()),p95_um=float(np.quantile(q,.95)),
                over_5=float((q>=5.).mean()),at_least_5_cells=int((q>=5.).sum()),
                ground=float((blue<.25).mean()),strong_blue=float((blue>.75).mean()),
                bare=float((q==0.).mean()),cells=q.size)


def pull(brush, command, rect, paint, windows):
    entry,lift=command["points"][1][0],command["points"][-2][0]
    brush.lib.placement_start(brush.handle,entry,lift)
    observations,tape=[],[]
    blank=image_at(brush,rect)
    before=float(stocks(brush).sum())
    assert not any(brush.surface("amount",rect))

    def observe(ms):
        if entry<=ms<lift:
            h=frame(brush)
            supported=np.isin(h[:,4],(1,3))
            observations.append((supported.copy(),h[:,10].copy()))

    brush.apply(command,observer=observe,interval_ms=3,transfer_sink=lambda b:tape.append(bytes(b)))
    e=np.frombuffer(b"".join(tape),EVENT)
    stats=brush.stats()["last_stroke"]
    gross=float(e["volume"][e["kind"]>0].sum())
    np.testing.assert_allclose(gross,stats["deposited"],atol=.001,rtol=0.)
    np.testing.assert_allclose(before-gross,stocks(brush).sum(),atol=.001,rtol=0.)
    assert not np.any(e["kind"]==0)
    _,err=check_ledger(brush)
    raw=np.empty(6)
    brush.lib.placement_direct(brush.handle,raw)
    np.testing.assert_allclose(raw.sum(),e["volume"][e["kind"]==1].sum(),atol=1e-8,rtol=0)
    support,skins=map(np.stack,zip(*observations))
    image=image_at(brush,rect)
    depth=np.asarray(brush.surface("amount",rect)).reshape(rect[3],rect[2])*brush.config["canvas"]["ground_map"]["paint_unit_um"]
    return dict(gross=stats["deposited"],balance=err,body_samples=len(support),rgb_sha256=hashlib.sha256(image.tobytes()).hexdigest(),
                body_contact_mean=float(support.sum(axis=1).mean()),supported_skin_mean=float((support*skins).sum(axis=1).mean()),
                skin_mean=float(skins.sum(axis=1).mean()),support_by_hair=support.mean(axis=0).tolist(),
                direct=dict(zip(("entry","body","release"),[dict(interior=float(x),exterior=float(y)) for x,y in raw.reshape(3,2)])),
                windows={name:metrics(image,blank,depth,paint,window) for name,window in windows.items()}), image


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    reference=json.loads((DWELL/"comparison.json").read_text())
    assert reference["kernel"]==NATIVE_ID
    rows=[]
    with kernel(ABI,HOOKS) as lib:
        bind(lib)
        for support in ("prepared","smooth"):
            doc,paint=study(.86,support)
            load=doc["actions"][0]
            prints=[gesture(a,.20) for a in deepcopy(doc["actions"][2:4])]
            extend_body(doc)
            stroke=doc["actions"][1]
            extent=round(stroke["points"][-1][1])+26
            command=intervention(stroke,.20,"unchanged")[0]
            start_rect=(0,0,extent,100)
            mark_windows=dict(body=np.s_[14:86,84:extent-70],
                              late=np.s_[14:86,round(stroke["points"][-2][1])-180:round(stroke["points"][-2][1])-50])
            receipt=next(row for row in reference["rows"] if (row["support"],row["wipe"],row["intervention"])==
                         (support,"Even","unchanged"))
            with Engine(doc) as b:
                b.apply(dict(load,amount=.2))
                target=stocks(b).sum()
            reference_image=None
            arms=("stock","toward supported","away matched","toward half")
            plate=Image.new("RGB",(360,100*len(arms)),"#faf8f4")
            labels=ImageDraw.Draw(plate)
            for index,name in enumerate(arms):
                with Engine(doc) as b:
                    start(b,load,"Even",target)
                    initial=frame(b)
                    capacity=np.empty(len(initial))
                    lib.placement_capacities(b.handle,b.brushes["flat"],capacity)
                    np.testing.assert_allclose(initial[:,10],initial[:,11],atol=1e-8,rtol=0.)
                    moved=0.
                    if index:
                        src,dst=(higher,lower) if name=="away matched" else (lower,higher)
                        amount=half if name=="toward half" else common
                        moved=reallocate(b,initial,capacity,src,dst,amount)
                    charged=frame(b)
                    first,image=pull(b,command,start_rect,paint,mark_windows)
                    if index==0:
                        order=np.argsort(-np.array(first["support_by_hair"]),kind="stable")
                        higher,lower=order[:10],order[-14:]
                        skin=initial[:,10].astype(float)
                        room=np.maximum(0.,capacity-skin)
                        half=min(.5*skin[lower].sum(),.99*room[higher].sum())
                        common=min(half,.8*skin[higher].sum(),.99*room[lower].sum())
                        assert first["gross"]==receipt["gross"]
                        reference_image=image.copy()
                    difference=np.abs(image.astype(np.int16)-reference_image)
                    first["rgb_delta"]=dict(changed=int(np.any(difference,axis=-1).sum()),
                                              mean=float(difference.mean()),peak=int(difference.max()))
                    y=index*100
                    labels.text((3,y+2),name,fill="black")
                    plate.paste(Image.fromarray(image).crop((280,24,640,84)),(0,y+18))
                    continuation=[]
                    for i,p in enumerate(prints,1):
                        result,_=pull(b,p,(0,100*i,300,100),paint,
                                      dict(body=np.s_[14:86,76:208],late=np.s_[14:86,208:252]))
                        continuation.append(result)
                    row=dict(support=support,case=name,moved=moved,high=higher.tolist(),low=lower.tolist(),
                             initial_by_hair=initial[:,10].tolist(),after_shift_skin=charged[:,10].tolist(),
                             first=first,next=continuation)
                    rows.append(row)
                    print(support,name,round(moved,3),round(first["gross"],4),
                          round(first["body_contact_mean"],3),first["windows"]["late"]["at_least_5_cells"],
                          [p["gross"] for p in continuation],flush=True)
            if support == "prepared":
                plate.save(OUT / "prepared.png")
    save(OUT / "comparison.json", dict(kernel=NATIVE_ID, rows=rows))


if __name__ == "__main__":
    run()
