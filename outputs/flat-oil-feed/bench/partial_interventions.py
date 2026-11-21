"""Factor two candidate causes of near-zero paint on the measured-charge control.

Compile an instrumented copy in a temporary directory. The public brush and
all stored replay documents keep their exact behavior.
"""
import argparse
import base64
import copy
import ctypes as ct
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence"
SETTINGS = ("even", "tip_first")
CONTACT = ("with_tooth", "geometric")
NATIVE_CONTROLS = """
extern "C" void trial_contact(Engine *e, int geometric) {
    e->trial_geometric = geometric != 0;
}
extern "C" void trial_tip_first(Engine *e, int tool) {
    // Immediately after the fresh, single-color weighed dip. Preserve each
    // hair's total volume, composition and lateral position independently.
    for (Hair &a : e->brushes[tool].hairs) {
        float q = std::min(a.belly.amount, std::max(0.f, a.tip_capacity - a.tip.amount));
        a.tip.add(a.belly.remove(q), a.belly.color);
    }
}
"""


def build(destination):
    shutil.copytree(ROOT/"agent",destination,ignore=shutil.ignore_patterns("bin","__pycache__",".DS_Store"))
    source = destination/"src/bristle.cpp"
    text = source.read_text()
    entries = [("struct Engine {","struct Engine {\n    bool trial_geometric = false;"),
               ("                float demand = wanted * shape * contact_grain",
                "                if (trial_geometric && full_indent_um > 0) contact_grain = 1.f;\n"
                "                float demand = wanted * shape * contact_grain")]
    for old,new in entries:
        if text.count(old) != 1:
            raise ValueError("review the experimental intervention against the current source")
        text = text.replace(old,new)
    source.write_text(text+NATIVE_CONTROLS)
    subprocess.run([sys.executable,__file__,"--agent",str(destination)],check=True)


def trials(agent):
    sys.path.insert(0,str(agent))
    import engine
    assert engine.ROOT == agent.resolve()
    lib=engine.binding()
    lib.trial_contact.argtypes=[ct.c_void_p,ct.c_int]
    lib.trial_tip_first.argtypes=[ct.c_void_p,ct.c_int]
    lib.trial_contact.restype=lib.trial_tip_first.restype=None
    previous=json.loads((OUT/"partial-charge.json").read_text())
    original=next(r for r in previous["rows"] if r["surface"]=="analytic" and r["feed"]=="metered" and r["pressure"]==.21)
    rows=[]
    for scale in (1,2,4):
        doc=json.loads((OUT/f"joined/{scale}x/straight.json").read_text())
        for surface in ("analytic","planar"):
            study=copy.deepcopy(doc)
            g=study["canvas"]["ground_map"]
            if surface=="planar":
                g["height_um_f32le"]=base64.b64encode(bytes(4*g["width"]*g["height"])).decode()
            for placement in SETTINGS:
                for contact in CONTACT:
                    for pause in (0.,.16,.64):
                        with engine.Engine(study) as brush:
                            brush.apply(study["actions"][0])
                            def hair_stock():
                                values=np.asarray(brush.hair_states("flat")).reshape(-1,len(engine.HAIR_FIELDS))
                                return values[:,6:].copy().astype(float)
                            before=hair_stock()
                            lib.trial_contact(brush.handle,contact=="geometric")
                            if placement=="tip_first":
                                lib.trial_tip_first(brush.handle,brush.brushes["flat"])
                            if pause:
                                brush.apply(dict(op="wait",seconds=pause))
                            ready=hair_stock()
                            for offset in (0,1):
                                np.testing.assert_allclose(ready[:,offset::2].sum(axis=1),
                                                           before[:,offset::2].sum(axis=1),rtol=5e-7)
                            brush.apply(study["actions"][1])
                            mass=brush.weigh()
                            assert abs(mass["balance_error"]["total_mg"])<.00004
                            rows.append(dict(scale=scale,surface=surface,placement=placement,contact=contact,
                                 pause_s=pause,tip_fraction=float(ready[:,0].sum()/ready[:,::2].sum()),
                                 deposited_mg=mass["on_canvas"]["total_mg"],donor_mg=mass["on_canvas"]["donor_mg"],
                                 balance_mg=mass["balance_error"]["total_mg"]))
    reference=next(r for r in rows if r["scale"]==2 and r["surface"]=="analytic" and r["placement"]=="even"
                   and r["contact"]=="with_tooth" and r["pause_s"]==0)
    assert reference["deposited_mg"] == original["mass_mg"]
    output={"public_kernel":previous["kernel"],"instrumented_kernel":engine.NATIVE_ID,
            "design":"One synthetic 13.5 mg charge on a 15 mm flat. Place the same paint preferentially in the tips or distribute it evenly by capacity. Independently keep or remove the additional tooth-dependent acceptance term after physical normal contact has been computed. Pressure 0.21, 570 ms travel. Compare immediate pulls and two off-surface rests.",
            "rows":rows}
    (OUT/"partial-interventions.json").write_text(json.dumps(output,indent=2,allow_nan=False)+"\n")
    for row in rows:
        if row["scale"]==2 and row["surface"]=="analytic" and row["pause_s"]==0:
            print(row["placement"],row["contact"],row["deposited_mg"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--agent",type=Path,help=argparse.SUPPRESS)
    args=p.parse_args()
    if args.agent:
        trials(args.agent)
    else:
        with tempfile.TemporaryDirectory() as directory:
            build(Path(directory)/"agent")
