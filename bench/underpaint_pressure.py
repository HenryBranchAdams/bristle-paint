"""Verify the public set-underpaint pressure option on loaded and wet paint."""
import argparse
import ctypes as ct
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np

import contact_audit
from counterweight_tooth import difference
from engine import Engine, NATIVE_ID
from group_release_replay import profile
from lift_gesture_replay import receiver_actions
import live_squeeze
from material_grid import regrid
import pair_sweep
from relief_displacement import kernel
import relay_wet_carry as carry


ROOT = Path(__file__).resolve().parents[1]
SAMPLINGS = (("50 um", 4, 1.), ("Half movement step", 4, .5), ("25 um", 8, 1.))
CONFIGURATIONS = ("Stock", "Set underpaint")
COUPON = (30, 35, 64, 48)
PAIR_ABI = """
static const float *floor_height=nullptr;
static int set_relief=0;
extern "C" void pair_floor(const float *height) { floor_height=height; }
extern "C" void pair_set_relief(int enabled) { set_relief=enabled; }
"""


def pressure_test_kernel():
    source = Path(pair_sweep.__file__).with_suffix(".cpp").read_text()
    anchor = "    bp_rework_depth(&e,2);"
    assert source.count(anchor) == 1
    source = source.replace(anchor, anchor+"""
    e.paint_unit_um=40;
    for (size_t i=0;i<e.canvas.size();++i) e.canvas[i].ground_um=floor_height[i];
    bp_pressure_set_underpaint(&e,set_relief);
""")
    return kernel(contact_audit.ABI+PAIR_ABI+source,contact_audit.HOOKS)


def overlap(lib, doc):
    pointer = np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")
    lib.pair_sweep.argtypes = [ct.c_int]*4+[pointer,pointer]
    lib.pair_sweep.restype = None
    lib.pair_floor.argtypes = [np.ctypeslib.ndpointer(np.float32,flags="C_CONTIGUOUS")]
    lib.pair_floor.restype = None
    lib.pair_set_relief.argtypes = [ct.c_int]
    lib.pair_set_relief.restype = None
    with Engine(doc) as brush:
        floor = np.array(brush.surface("ground_um",COUPON),dtype=np.float32)
    lib.pair_floor(floor)
    rows = []
    for film in pair_sweep.FILMS:
        for steps in (24, 96, 384):
            lib.pair_set_relief(0)
            stock, base, base_log = pair_sweep.run(lib,"overlap",film,steps,"after")
            lib.pair_set_relief(1)
            candidate, revised, revised_log = pair_sweep.run(lib,"overlap",film,steps,"after")
            np.testing.assert_allclose(base,revised,rtol=0,atol=2e-7)
            np.testing.assert_allclose(base_log,revised_log,rtol=0,atol=2e-7)
            assert min(stock["front_pile"], stock["side_pile"])>0
            rows.append(dict(stock=stock,set_underpaint=candidate))
    return dict(ground_crop=COUPON,ground_height_range_um=[float(floor.min()),float(floor.max())],rows=rows)


def compare_wet(lib, base, pitch, step):
    doc = regrid(base,pitch)
    stock_fields = None
    results = {}
    for name in CONFIGURATIONS:
        wet = dict(doc["wet_rework"])
        if name == "Set underpaint":
            wet["pressure_relief"]="set_underpaint"
        with Engine(dict(doc,wet_rework=wet)) as brush:
            lib.bp_audit_contact_step(brush.handle,step)
            for op in doc["actions"][:4]:
                brush.apply(op)
            loaded_prefix = carry.prefix(brush)
            loaded_stats = brush.stats()
            result,fields = carry.arm(brush,0.,doc["actions"][4:],pitch//4,loaded_prefix)
        if stock_fields is None:
            stock_fields = fields
        results[name]=dict(loaded_prefix=loaded_prefix,loaded_stats=loaded_stats,
                           **result,rgb_change=difference(stock_fields["rgb"],fields["rgb"]))
    return results


def deep(lib, pitch, step):
    original = live_squeeze.study

    def study_at_pitch(pitch, case, rework):
        doc,labels = original(min(pitch,4),case,rework)
        return regrid(doc,pitch),labels

    rows = {}
    for name in CONFIGURATIONS:
        def configured(doc):
            if name=="Set underpaint":
                doc["wet_rework"]["pressure_relief"]="set_underpaint"
            brush = Engine(doc)
            lib.bp_audit_contact_step(brush.handle,step)
            return brush

        with patch.object(live_squeeze,"Engine",configured),patch.object(live_squeeze,"study",study_at_pitch):
            row = live_squeeze.run(pitch,"deep",.25,margins=True,routing="pressure",print_gap=25)
        if name!="Stock":
            assert row["source_sha256"] == rows["Stock"]["source_sha256"]
        rows[name]=row
    return rows


def run(out):
    doc = json.loads((ROOT/"studies/artist-flat.json").read_text())
    doc.pop("leveling")
    profile(doc)
    doc["actions"]=doc["actions"][:5]+receiver_actions(doc)
    rows = {}
    with pressure_test_kernel() as lib:
        contact_audit.bind(lib)
        overlap_case = overlap(lib,doc)
        for label,pitch,step in SAMPLINGS:
            rows[label]=dict(pitch_um=200/pitch,relative_movement_step=step,
                             loaded_crossing=compare_wet(lib,doc,pitch,step),deep_crossing=deep(lib,pitch,step))
            print(label, "verified both wet crossings and two prints", flush=True)
    out.write_text(json.dumps(dict(kernel=NATIVE_ID,overlap=overlap_case,samplings=rows),indent=2)+"\n")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    run(parser.parse_args().output)
