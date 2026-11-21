"""Profile pressure displacement on two prepared-paint strokes at native pitch."""
import argparse
import ctypes as ct
import hashlib
from pathlib import Path
import platform
import tempfile
import time
from unittest.mock import patch

import numpy as np

from counterweight import EVIDENCE, GESTURE_SHA, document, write_report
from leveling_cost import dense, snapshot
import engine

CROP = (490, 0, 420, 600)
FIELDS = (
    "samples", "touches", "sample_s", "bundles_s", "touch_s", "raster_s", "setup_s",
    "withdraw_s", "solve_s", "route_s", "setup_calls", "pressure_window_visits", "solve_calls",
    "active_solver_cell_visits", "cg_iterations", "cg_iterations_x_cells",
    "routed_cells", "zero_pressure_cells", "negative_pressure_cells",
)

CLOCK=r"""
static double scratch_timestamp() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
struct ScratchTimer {
    double &sum;
    double begin=scratch_timestamp();
    explicit ScratchTimer(double &s):sum(s) {}
    ~ScratchTimer() { sum+=scratch_timestamp()-begin; }
};
"""
COUNTER=r"""
    double scratch_sample_calls=0,scratch_touches=0,scratch_sample=0,scratch_bundles=0;
    double scratch_touch=0,scratch_raster=0,scratch_setup=0,scratch_withdraw=0,scratch_solve=0,scratch_route=0;
    double scratch_setup_calls=0,scratch_windows=0;
"""
ABI=r"""
extern "C" void bp_probe_stroke(Engine *engine,double *out) {
    auto &e=*engine;
    auto &r=e.rim_field;
    double values[]={e.scratch_sample_calls,e.scratch_touches,e.scratch_sample,e.scratch_bundles,
        e.scratch_touch,e.scratch_raster,e.scratch_setup,e.scratch_withdraw,e.scratch_solve,e.scratch_route,
        e.scratch_setup_calls,e.scratch_windows,r.scratch_solves,r.scratch_rows,r.scratch_iters,r.scratch_ops,
        r.scratch_routes,r.scratch_zeros,r.scratch_minus};
    std::copy(std::begin(values),std::end(values),out);
}
"""

def replace(source, before, after):
    assert source.count(before) == 1, before
    return source.replace(before,after)


def local_source():
    source=engine.SOURCE.read_text()
    source="#include <chrono>\n#include <iterator>\n"+CLOCK+source
    source=replace(source,"    void squeeze_by_pressure(double length",COUNTER+"    void squeeze_by_pressure(double length")
    source=replace(source,"        current_pose_ms = start_ms + p.ms;", """        ++scratch_sample_calls;
        ScratchTimer sample_timer(scratch_sample);
        current_pose_ms = start_ms + p.ms;""")
    at="        wet_bundles(b, p, cs, sn, splay, delta, side_drive, unloading, airborne ? dt : -1.f, dt);"
    source=replace(source,at,"        { ScratchTimer bundle_timer(scratch_bundles);\n"+at+"\n        }")
    touch_start=source.index("    void touch(Hair &a, float x, float y, float travel")
    touch_pos=source.index("{",touch_start)
    source=source[:touch_pos+1]+"\n        ++scratch_touches;\n        ScratchTimer touch_timer(scratch_touch);"+source[touch_pos+1:]
    at="        current_patch.raster(tips,w,h,pressure_rim);"
    source=replace(source,at,"        { ScratchTimer raster_timer(scratch_raster);\n"+at+"\n        }")
    start=source.index("    void squeeze_by_pressure(")
    stop=source.index("    void squeeze(",start)
    block=source[start:stop]
    block=replace(block,"        RimPressure &field=rim_field;", """        ++scratch_setup_calls;
        scratch_windows+=double(nx)*ny;
        double phase=scratch_timestamp();
        RimPressure &field=rim_field;""")
    block=replace(block,"        if (!outlet || !loaded) return;", """        scratch_setup+=scratch_timestamp()-phase;
        if (!outlet || !loaded) return;
        phase=scratch_timestamp();""")
    block=replace(block,"        field.solve();", """        scratch_withdraw+=scratch_timestamp()-phase;
        { ScratchTimer cg_timer(scratch_solve); field.solve(); }
        ScratchTimer route_timer(scratch_route);""")
    return source[:start]+block+source[stop:]+ABI


def local_rim():
    source=(engine.SOURCE.parent/"pressure_rim.hpp").read_text()
    source=replace(source,"    int nx, ny;", """    double scratch_solves=0,scratch_rows=0,scratch_iters=0,scratch_ops=0;
    double scratch_routes=0,scratch_zeros=0,scratch_minus=0;
    int nx, ny;""")
    source=replace(source,"        const int count=int(solve_cells.size());",
                   "        const int count=int(solve_cells.size());\n        ++scratch_solves;\n        scratch_rows+=count;")
    at="        for (int iteration=0;energy>tolerance && iteration<n;++iteration) {"
    source=replace(source,at,at+"\n            ++scratch_iters;\n            scratch_ops+=count;")
    return replace(source,"        order.resize(pressure.size());", """        scratch_routes+=pressure.size();
        for (double p : pressure) {
            scratch_zeros+=p==0.;
            scratch_minus+=p<0.;
        }
        order.resize(pressure.size());""")


def segment(stroke, left, right):
    poses = [pose for pose in stroke["points"] if left <= pose[1] + CROP[0] <= right]
    assert len(poses) >= 2
    origin = poses[0][0]
    return dict(stroke, points=[[round(p[0] - origin, 6), *p[1:]] for p in poses])


def wide_fixture(archive):
    doc, actions, _, _ = document(archive, CROP)
    # Source actions 3 and 9 are wide and overlap in this crop. The first
    # segment develops the underpaint. The second is the profiled press.
    doc["actions"] = [
        *actions[:2],
        segment(actions[2], 600, 750),
        *actions[6:8],
        segment(actions[8], 623, 682),
    ]
    return doc


def exercise(doc, setup_count, lib, name):
    with engine.Engine(doc) as paint:
        for action in doc["actions"][:setup_count]:
            paint.apply(action)
        before = np.zeros(len(FIELDS))
        lib.bp_probe_stroke(paint.handle, before)
        early = paint.stats()
        start = time.perf_counter()
        for action in doc["actions"][setup_count:]:
            paint.apply(action)
        elapsed = time.perf_counter() - start
        after = np.zeros(len(FIELDS))
        lib.bp_probe_stroke(paint.handle, after)
        return dict(
            case=name, wall_s=elapsed, width=paint.width, height=paint.height,
            brush_widths=doc["brushes"],
            profiled_stroke_ms=sum(action["points"][-1][0] for action in doc["actions"][setup_count:]
                                   if action["op"] == "stroke"),
            prefix=early, stats=paint.stats(),
            fields=snapshot(paint), rgb=hashlib.sha256(paint.pixels()[2]).hexdigest(),
            parts=dict(zip(FIELDS, (after - before).tolist())),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="original Counterweight - Stroke Record.zip")
    parser.add_argument("--output", type=Path, default=EVIDENCE / "pressure",
                        help="directory for the phase receipt")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    wide = wide_fixture(args.archive)
    small = dense()
    small.pop("leveling")
    with tempfile.TemporaryDirectory(prefix="bristle-pressure-") as folder:
        work = Path(folder)
        source = work / "bristle.cpp"
        source.write_text(local_source())
        (work / "pressure_rim.hpp").write_text(local_rim())
        for header in engine.SOURCE.parent.glob("*.hpp"):
            if header.name != "pressure_rim.hpp":
                (work / header.name).symlink_to(header)
        with patch.object(engine, "ROOT", work), patch.object(engine, "SOURCE", source), patch.object(engine, "_BINDING", None):
            engine.compile_native(work / "bin" / engine.native_name())
            lib = engine.binding()
            lib.bp_probe_stroke.argtypes = [ct.c_void_p, np.ctypeslib.ndpointer(np.float64, flags="C_CONTIGUOUS")]
            lib.bp_probe_stroke.restype = None
            cases = [
                exercise(small, 3, lib, "dense-turn"),
                exercise(wide, 5, lib, "counterweight-wide"),
            ]
    report = dict(native=engine.NATIVE_ID, engine=engine.ENGINE_ID, platform=platform.platform(),
                  gesture_sha256=GESTURE_SHA, counterweight_crop=CROP, cases=cases)
    write_report(args.output / "phase.json", report)
    for case in cases:
        print(f"{case['case']} {case['wall_s']:.3f} s", flush=True)


if __name__ == "__main__":
    main()
