"""Exercise mark formation, paint transport and the agent's session interface."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from engine import Engine, ENGINE_ID, NATIVE_ID, ROOT, atomic_write, png


def study(name):
    return json.loads((ROOT/"studies"/(name+".json")).read_text())


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def rendered(document, actions=None):
    with Engine(document) as engine:
        for action in (document["actions"] if actions is None else actions):
            engine.apply(action)
        stats = engine.stats()
        summed = engine.canvas_amount()
        tolerance = max(.015, stats["supplied"]*1e-6)
        check(abs(stats["balance_error"]) <= tolerance, "brush, canvas and waste ledger disagree")
        check(abs(summed-stats["on_paper"]) <= tolerance, "pixel paint inventory disagrees with brush transfers")
        return engine.pixels(), stats


def region(pixels, coords):
    width, _, raw = pixels
    x0,y0,x1,y1 = coords
    return b"".join(raw[(y*width+x0)*3:(y*width+x1)*3] for y in range(y0,y1))


def differences(a, b, coords, cutoff=20):
    first, second = region(a,coords), region(b,coords)
    delta = [max(abs(first[i+j]-second[i+j]) for j in range(3)) for i in range(0,len(first),3)]
    return dict(rect_xyxy=list(coords),pixels=len(delta),threshold=cutoff,
                changed=sum(d>=cutoff for d in delta),peak=max(delta),mean_change=round(statistics.mean(delta),3))


def aligned_changes(a,b,x,y):
    i=(y*a[0]+x)*3
    return max(abs(a[2][i+j]-b[2][i+j]) for j in range(3))


def band_width(mark,paper,threshold=20):
    w,h,_=mark
    widths=[]
    for x in range(w):
        ys=[y for y in range(h) if aligned_changes(mark,paper,x,y)>=threshold]
        widths.append(ys[-1]-ys[0]+1 if ys else 0)
    valid=[i for i,v in enumerate(widths) if v>=2]
    left,right=min(valid),max(valid)
    def band(lo,hi):
        return statistics.median([v for i,v in enumerate(widths) if lo<=(i-left)/(right-left)<hi])
    tip,body=band(.1,.25),band(.55,.75)
    return dict(tip_px=tip,body_px=body,ratio=round(tip/body,4),span=[left,right])

def rub_contrast(pixels):
    width,_,data=pixels
    contrasts=[]
    for y in range(59,115):
        def luma(x):
            i=(y*width+x)*3
            return .2126*data[i]+.7152*data[i+1]+.0722*data[i+2]
        adjacent=statistics.median([luma(x) for x in (*range(393,409),*range(449,462))])
        dark=statistics.median(sorted(luma(x) for x in range(416,443))[:3])
        contrasts.append(1-dark/adjacent)
    return dict(median=round(statistics.median(contrasts),4),
                p90=round(sorted(contrasts)[round(.90*len(contrasts))-1],4))


def write_view(directory,name,pixels):
    if directory:
        atomic_write(directory/(name+".png"),png(pixels))


def marks(directory=None):
    out={}
    dry=study("dry-pull")
    paint,stats=rendered(dry);paper,_=rendered(dry,[])
    path=dry["actions"][-1]["points"]
    bands=[]
    for left,right in ((66,126),(308,368),(619,679)):
        values=[]
        for x in range(left,right):
            a,b=next((a,b) for a,b in zip(path,path[1:]) if a[1]<=x<=b[1])
            y=round(a[2]+(x-a[1])*(b[2]-a[2])/(b[1]-a[1]))
            values.extend(aligned_changes(paint,paper,x,row)>=32 for row in range(y-22,y+22))
        bands.append(dict(x=[left,right],coverage=round(sum(values)/len(values),6),painted_pixels=sum(values),pixels=len(values)))
    check(bands[0]["coverage"]>.9 and bands[1]["coverage"]>bands[2]["coverage"]+.25 and bands[2]["coverage"]<.25,"one-load runout")
    check(stats["last_stroke"]["picked_up"]==0,"blank sheet supplied pigment")
    out["dry_pull"]={"coverage":bands,"remaining_internal_fill":stats["brushes"]["flat"]["fill"]}
    write_view(directory,"dry-pull",paint)

    rub=study("wiped-brush");acts=rub["actions"];blank,_=rendered(rub,[])
    off,after=rendered(rub);_,before=rendered(rub,acts[:-3])
    fresh,fresh_stats=rendered(rub,acts[:1]+acts[-3:])
    deposited=after["on_paper"]-before["on_paper"]
    out["wiped_target"]=dict(wiped_net_deposit=round(deposited,4),fresh_net_deposit=fresh_stats["on_paper"],
           ratio=round(deposited/fresh_stats["on_paper"],5),wiped_load_before_target=before["brushes"]["flat"]["load"],
           fresh_load_before_target=fresh_stats["supplied"],wiped_pixels=differences(off,blank,(387,23,475,166)),
           fresh_pixels=differences(fresh,blank,(387,23,475,166)),adjacent_paper_contrast=rub_contrast(off))
    check(0<deposited<.12*fresh_stats["on_paper"],"wiping failed to reduce second mark")
    check(out["wiped_target"]["wiped_pixels"]["changed"]>350 and rub_contrast(off)["p90"]<.47,
          "a light rub left a few dark flecks instead of a thin film")
    contrast = out["wiped_target"]["adjacent_paper_contrast"]
    check(.17 < contrast["median"] < .25 and .20 < contrast["p90"] < .27,
          "the wiped mark lost its body or regained the dark tail")
    write_view(directory,"wiped-brush",off);write_view(directory,"fresh-brush",fresh)

    leaf=study("turning-leaf");turn,_=rendered(leaf);blank,_=rendered(leaf,[])
    fixed=copy.deepcopy(leaf["actions"])
    for row in fixed[-1]["points"]:
        row[4]=90
    face,_=rendered(leaf,fixed)
    out["edge_turn"]={str(t):{"turned":band_width(turn,blank,t),"face_fixed":band_width(face,blank,t)} for t in (14,20,28)}
    mid=out["edge_turn"]["20"]
    check(mid["turned"]["ratio"]<.45 and mid["face_fixed"]["ratio"]>mid["turned"]["ratio"]+.30,"rotation lost its effect")
    write_view(directory,"turning-leaf",turn);write_view(directory,"face-fixed",face)

    for name,roi in (("wet-crossing",(300,50,415,125)),("lift-and-carry",(320,68,492,139))):
        doc=study(name); actions=doc["actions"]
        aged=actions[:4]+[dict(op="wait",seconds=doc["open_seconds"]*24)]+actions[4:]
        red=copy.deepcopy(actions)
        red[0]["color"]="#d33d36";red[2]["color"]="#e55240"
        wet,stats=rendered(doc);fixed,fixed_stats=rendered(doc,aged);other,_=rendered(doc,red)
        no_donor=copy.deepcopy(actions)
        for act in no_donor[:4]:
            for pt in act.get("points",[]):
                pt[1]-=770
        missing,_=rendered(doc,no_donor)
        base,_=rendered(doc,actions[:4]); no_wet,_=rendered(doc,no_donor[:4])
        check(region(base,roi)==region(no_wet,roi),"target was painted before crossing")
        compare=differences(wet,fixed,roi); swapped=differences(wet,other,roi)
        cured_vs_absent=differences(fixed,missing,roi,1)
        check(compare["changed"]>600 and swapped["changed"]>600 and cured_vs_absent["peak"]==0,"wet color transport controls")
        result=dict(wet_vs_dry=compare,yellow_vs_red=swapped,dry_vs_absent=cured_vs_absent,far_region_started_identical=True,
                    coat_after_final_stroke=stats["brushes"]["flat"]["coat_color"])
        if name=="lift-and-carry":
            cut=actions[:-1]
            held,held_stats=rendered(doc,cut);cleared,_=rendered(doc,cut+[dict(op="wipe",brush="flat")]+actions[-1:])
            blank,_=rendered(doc,[])
            gap=(278,53,306,145)
            check(region(held,roi)==region(blank,roi),"landing region changed before the brush came down")
            check(region(wet,gap)==region(blank,gap),"brush painted across airborne gap")
            check(region(cleared,roi)==region(blank,roi),"a wiped brush left color on a blank landing")
            loaded = held_stats["brushes"]["flat"]
            check(0 < loaded["between_hairs"] <= loaded["picked_up_coat"], "wet lift lost its inter-hair film")
            result.update(gap_xyxy=list(gap),air_gap_clean=True,wiped_landing_blank=True,
                          coat_after_lift=loaded["coat_color"],between_hairs_at_lift=loaded["between_hairs"])
            write_view(directory,"wiped-landing",cleared)
        out[name]=result
        write_view(directory,name,wet);write_view(directory,name+"-dry",fixed);write_view(directory,name+"-red",other)
    return out


def canvas_contact():
    """Compare actual deposited color with each sampled point on its own blank ground."""
    doc = study("dry-pull")
    doc["canvas"]["support"] = "primed_canvas"
    mark, _ = rendered(doc)
    blank, _ = rendered(doc, [])
    path = doc["actions"][-1]["points"]
    bands = []
    for x0, x1 in ((66, 126), (505, 565), (619, 679)):
        high, low = [], []
        for x in range(x0, x1):
            a, b = next((a, b) for a, b in zip(path, path[1:]) if a[1] <= x <= b[1])
            y = round(a[2] + (x-a[1]) * (b[2]-a[2]) / (b[1]-a[1]))
            samples = sorted((blank[2][3*(row*blank[0]+x)], aligned_changes(mark,blank,x,row) >= 32)
                             for row in range(y-22, y+22))
            bottom, top = samples[10][0], samples[-11][0]
            low.extend(hit for shade, hit in samples if shade <= bottom)
            high.extend(hit for shade, hit in samples if shade >= top)
        bands.append(dict(x=[x0,x1], crest_coverage=round(sum(high)/len(high),4),
                          trough_coverage=round(sum(low)/len(low),4)))
    check(bands[0]["trough_coverage"] > .92 and bands[-1]["trough_coverage"] < .08
          and bands[-1]["crest_coverage"] > bands[-1]["trough_coverage"] + .15,
          "canvas weave should break up a depleted stroke while accepting a loaded stroke")
    paper = study("dry-pull")
    implicit, _ = rendered(paper)
    paper["canvas"]["support"] = "paper"
    explicit, _ = rendered(paper)
    check(implicit == explicit and mark != explicit, "support selection or paper default changed")
    return dict(loaded_to_spent=bands, explicit_paper_equals_default=True)


def invariants():
    doc=study("blank")
    start=[0,42,170,.83,90];finish=[500,242,170,.83,90]
    paint={"op":"load","color":"#655489"}
    def draw(rows):return [paint,dict(op="stroke",points=rows)]
    a,stats=rendered(doc,draw([start,finish]))
    b,bstats=rendered(doc,draw([start,[250,142,170,.83,90],finish]))
    check(a==b and stats==bstats,"redundant timed point changed the stroke")
    blank,_=rendered(doc,[])
    air,_=rendered(doc,draw([[0,-15,20,0,90],[400,410,190,0,0]]))
    check(blank==air,"a zero-pressure stroke marked the canvas")
    with Engine(doc) as e:
        e.apply(paint); captures=[]
        e.apply(draw([start,finish])[-1],observer=lambda t:captures.append((t,hashlib.sha256(e.pixels()[2]).hexdigest())),interval_ms=70)
        check(len(captures)>5 and captures[0][1]!=captures[-1][1] and e.pixels()==a and e.stats()==stats,"capture changed the solver result")
        before=e.pixels();measurement=e.stats()
        try:
            e.apply(dict(op="stroke",points=[[0,30,40,1,90],[10,20,30,4,90]]))
            raise AssertionError("invalid pressure was accepted")
        except ValueError:
            pass
        check(e.pixels()==before and e.stats()==measurement,"invalid gesture changed state")
        crop=e.pixels([14,132,250,84])
        check(crop[2]==region(a,(14,132,264,216)),"crop differs from full canvas at its boundaries")
        e.apply(dict(op="wait",seconds=400))
        check(e.pixels()==before,"an idle wait changed the visible paint")
    dp=study("wet-crossing")
    x,sx=rendered(dp);y,sy=rendered(dp)
    check(x==y and sx==sy,"independent runs differ")
    return dict(redundant_pose_identical=True,zero_pressure_blank=True,observer_passive=True,
                invalid_action_atomic=True,crop_exact=True,wait_preserves_image=True,independent_replay=True)


def wet_release():
    document = study("wet-crossing-canvas")
    actions = document["actions"]
    crossed, wet = rendered(document)
    flow = wet["last_stroke"]
    check(0 < flow["interhair_film_deposited"] < flow["lift_film_deposited"] < flow["deposited"],
          "the release film must come out of the paint transferred by the brush")
    check(0 < flow["release_bead_deposited"] < flow["deposited"] - flow["lift_film_deposited"],
          "the thick release bead and thin film must fit within gross deposition")

    held = copy.deepcopy(actions)
    for point in held[-1]["points"]:
        point[3] = .88
    _, steady = rendered(document, held)
    check(steady["last_stroke"]["lift_film_deposited"] == 0, "steady pressure triggered peeling")
    check(steady["last_stroke"]["release_bead_deposited"] == 0, "steady pressure printed a terminal rim")

    empty, wiped = rendered(document, [actions[-2], {"op":"wipe", "brush":"flat"}, actions[-1]])
    blank, _ = rendered(document, [])
    check(empty == blank and wiped["last_stroke"]["deposited"] == 0,
          "the lifting brush made paint after a full wipe on clean canvas")

    warm = copy.deepcopy(actions)
    warm[-2]["color"] = "#813820"
    terracotta, warm_stats = rendered(document, warm)
    def blue_minus_red(pixels, box):
        band = region(pixels, box)
        return statistics.median(band[i + 2] - band[i] for i in range(0, len(band), 3))
    film_box = (378, 77, 399, 94)
    edge_box = (424, 88, 432, 94)
    cool, red = blue_minus_red(crossed, film_box), blue_minus_red(terracotta, film_box)
    cool_edge, red_edge = blue_minus_red(crossed, edge_box), blue_minus_red(terracotta, edge_box)
    check(cool > 7 and red < -15 and warm_stats["last_stroke"]["lift_film_deposited"] > 0,
          "the translucent mark must take its hue from the paint in the brush")
    check(cool_edge > 10 and red_edge < -25 and warm_stats["last_stroke"]["release_bead_deposited"] > 0,
          "the pooled edge must take its color from the supplied paint")
    return dict(crossing_transfer=flow, balance_error=wet["balance_error"],
                steady_pressure_film=steady["last_stroke"]["lift_film_deposited"],
                wiped_brush_deposit=wiped["last_stroke"]["deposited"],
                blue_minus_red_channels={"indigo":cool, "terracotta":red, "rect_xyxy":list(film_box)},
                edge_blue_minus_red_channels={"indigo":cool_edge, "terracotta":red_edge, "rect_xyxy":list(edge_box)})


def release_controls():
    doc = study("wet-crossing-canvas")
    actions = doc["actions"]

    def bead(commands):
        _, stats = rendered(doc, commands)
        return stats["last_stroke"]["release_bead_deposited"]

    normal = bead(actions)
    fast = copy.deepcopy(actions)
    for point in fast[-1]["points"]:
        if point[0] > 945:
            point[0] = round(945 + (point[0] - 945)*.17, 3)
    rapid = bead(fast)
    paused = copy.deepcopy(actions)
    poses = paused[-1]["points"]
    poses.insert(-1, list(poses[-2]))
    poses[-2][0] += 250
    poses[-1][0] += 250
    held = bead(paused)
    check(0 < rapid < .70 * normal and normal < held,
          "a wet contact needs finite time to develop its release bead")

    mirror = copy.deepcopy(actions)
    for action in mirror:
        for pose in action.get("points", []):
            pose[1] = doc["canvas"]["width"] - pose[1]
            pose[4] = 180 - pose[4]
    mirrored = bead(mirror)
    check(.55*normal < mirrored < 1.45*normal, "the contact line must work on either turn direction")

    clipped = copy.deepcopy(actions)
    for action in clipped:
        for pose in action.get("points", []):
            pose[1] += 102
    partial = bead(clipped)
    for action in clipped:
        for pose in action.get("points", []):
            pose[1] += 800
    outside = bead(clipped)
    check(0 < partial < normal and outside == 0, "the support received oil outside its boundary")

    light = copy.deepcopy(actions[-2:])
    light[0]["amount"] = .025
    almost_empty = bead(light)
    check(almost_empty < .03*normal, "a nearly dry brush left a wet lip on bare canvas")

    quick = study("quick-crossing-canvas")
    _, quick_stats = rendered(quick)
    return dict(crossing=normal, final_240ms_compressed_to_40_8ms=rapid, hold_250ms_at_57pct=held,
                mirror=mirrored, clipped=partial, fully_off_canvas=outside, near_dry_clean_canvas=almost_empty,
                second_gesture=quick_stats["last_stroke"])


def diagonal_landings():
    """Different brushes and a diagonal direction, outside the showcase gesture family."""
    rows=[]
    for seed,width,charge in ((103,27,.65),(901,39,.83),(2903,56,1.0)):
        d=study("blank")
        d.update(seed=seed,brushes={"donor":54,"flat":width},open_seconds=9,
                 canvas={"width":350,"height":242,"paper":"#efebdf"})
        donor=[{"op":"load","brush":"donor","color":"#de7846"},
               {"op":"stroke","brush":"donor","points":[[0,56,117,.93,88],[450,186,122,.97,90]]}]
        moves=[{"op":"load","color":"#2c5970","amount":charge},
               {"op":"stroke","points":[[0,90,33,0,-20],[65,95,40,.72,-25],
                  [470,141,108,.88,-33],[620,158,129,.78,-31],[665,165,133,0,-35]]},
               {"op":"stroke","points":[[0,198,172,0,-44],[66,205,176,.63,-48],
                   [310,245,194,.72,-60],[570,289,207,.34,-63],[610,295,211,0,-70]]}]
        wet,_=rendered(d,donor+moves)
        cured,_=rendered(d,donor+[{"op":"wait","seconds":200}]+moves)
        missing,_=rendered(d,moves)
        roi=(208,152,304,226)
        m=differences(wet,cured,roi)
        check(m["changed"]>250 and region(cured,roi)==region(missing,roi),"diagonal landing lost pickup")
        rows.append(dict(seed=seed,width=width,internal_charge=charge,changed_pixels=m["changed"],
                         total_pixels=m["pixels"],dry_equals_absent=True))
    return rows


class Worker:
    def __init__(self,file,doc=None):
        command=[sys.executable,str(ROOT/"paint.py"),"serve",str(file)]
        if doc:command+=["--study",str(doc)]
        self.process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        self.hello=json.loads(self.process.stdout.readline())

    def send(self,obj):
        self.process.stdin.write(json.dumps(obj)+"\n");self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())

    def close(self):
        if self.process.poll() is None:
            self.send({"op":"quit"})
            self.process.stdin.close();self.process.stdout.close()
            check(self.process.wait(timeout=10)==0,"worker did not close normally")


def api():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);file=root/"test.sqlite";branch=root/"alt.sqlite"
        with ThreadPoolExecutor(max_workers=2) as pool:
            w,other=[f.result() for f in [pool.submit(Worker,file,ROOT/"studies/blank.json") for _ in range(2)]]
        try:
            check(w.hello["revision"]==other.hello["revision"]==0,"new session not blank")
            expected={"op":"load","id":"ink","if_revision":0,"color":"#355484"}
            loaded=w.send(expected)
            check(loaded["revision"]==1,"load failed")
            action=dict(op="stroke",id="line",if_revision=1,points=[[0,35,96,.8,90],[360,235,100,.8,86]])
            response=other.send(action)
            check(response["ok"] and response["revision"]==2,"second writer failed to sync")
            original=Path(response["image"]).read_bytes()
            check(w.send(action)["repeated"] and w.send({"op":"observe"})["revision"]==2,"retry painted twice")
            check(not w.send(dict(action,id="stale"))["ok"],"stale parent accepted")
            check(not w.send(dict(expected,color="#123456"))["ok"],"request id reused for different content")
            check(not other.send(dict(action,id="wrong-branch",if_revision=2,if_revision_id=loaded["revision_id"]))["ok"],"wrong parent hash accepted")
            check(not other.send({"op":"stroke","id":"bad","points":[[0,1,3,5,90]]})["ok"],"invalid action committed")
            crop=other.send({"op":"observe","crop":[22,44,120,84]})
            check(crop["ok"] and Path(crop["image"]).is_file(),"region observation failed")
            timings=[]
            for i in range(12):
                begin=time.perf_counter()
                result=w.send(dict(op="stroke",id=f"timing-{i}",points=[[0,42,166+i*12,.76,87],[240,225,168+i*12,.68,79],[420,292,170+i*12,.12,54]]))
                timings.append((time.perf_counter()-begin)*1000)
                check(result["ok"] and Path(result["image"]).is_file(),"stroke preview missing")
            # A retried request returns its own historical image and state even after later decisions.
            old=other.send(action)
            check(old["revision_id"]==response["revision_id"] and old["revision"]==2 and Path(old["image"]).read_bytes()==original,"older receipt moved with the head")
            with ThreadPoolExecutor(max_workers=2) as pool:
                competing=[pool.submit(client.send,{"op":"wait","seconds":.1,"id":f"race-{i}","if_revision":14})
                           for i,client in enumerate((w,other))]
                check(sum(int(f.result()["ok"]) for f in competing)==1,"concurrent parents committed twice")
        finally:
            w.close();other.close()
        restart=Worker(file)
        try:check(restart.hello["revision"]==15,"restart did not recover history")
        finally:restart.close()
        exe=[sys.executable,str(ROOT/"paint.py")]
        subprocess.run(exe+["fork",str(file),"1",str(branch)],check=True,stdout=subprocess.DEVNULL)
        alt=Worker(branch)
        try:
            check(alt.hello["revision_id"]==loaded["revision_id"],"fork lost its parent identity")
            r=alt.send(dict(action,points=[[0,35,126,.8,90],[360,235,132,.8,86]]))
            check(r["revision"]==2 and Path(r["image"]).read_bytes()!=original,"branch failed to diverge")
        finally:alt.close()
        exported=root/"revision-2.json";dest=root/"independent.png"
        subprocess.run(exe+["export",str(file),str(exported),"--at","2"],check=True,stdout=subprocess.DEVNULL)
        subprocess.run(exe+["render",str(exported),str(dest)],check=True,stdout=subprocess.DEVNULL)
        check(dest.read_bytes()==original,"exported revision did not replay byte-identically")
        return dict(retry_idempotent=True,stale_parent_rejected=True,conflicting_id_rejected=True,
                    invalid_action_rejected=True,two_workers_synced=True,simultaneous_parent_exclusive=True,fork_parent_id_preserved=True,
                    restart_exact_history=True,historical_image_preserved=True,
                    fork_diverged=True,export_exact_png=True,timing=dict(canvas=[720,480],strokes=len(timings),
                    median_ms=round(statistics.median(timings),2),p95_ms=round(sorted(timings)[-1],2)))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report",type=Path);p.add_argument("--views",type=Path)
    a=p.parse_args()
    result=dict(kernel=NATIVE_ID,algorithm=ENGINE_ID,platform=platform.platform(),marks=marks(a.views),
                wet_release=wet_release(),release_controls=release_controls(),diagonal_landings=diagonal_landings(),canvas_contact=canvas_contact(),
                invariants=invariants(),worker=api())
    raw=json.dumps(result,indent=2)+"\n"
    if a.report:atomic_write(a.report,raw.encode())
    print(raw,end="")
