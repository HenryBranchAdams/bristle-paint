"""Replay the same A–F studies and compare every saved reading to the native ridge release."""
import argparse
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT.parent / "flat-oil-engine"
sys.path.insert(0, str(ROOT / "agent"))
import engine
sys.path.insert(0, str(PREVIOUS / "bench"))
import native_strokes


def check(scale, out):
    out.mkdir(parents=True, exist_ok=True)
    name = f"native-flow-{scale}x.json"
    old = json.loads((PREVIOUS / "evidence" / name).read_text())
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        native_strokes.run(folder, scale, "flow")
        actual = json.loads((folder / name).read_text())
        current_id = actual.pop("kernel")
        prior_id = old.pop("kernel")
        assert current_id == engine.NATIVE_ID and prior_id != current_id
        sections = f"sections-flow-{scale}x.csv"
        exact_sections = (folder/sections).read_bytes() == (PREVIOUS/"evidence"/sections).read_bytes()
        images = sorted(p.name for p in folder.glob("*.png"))
        exact_images = [img for img in images if (folder/img).read_bytes()==(PREVIOUS/"evidence"/img).read_bytes()]
        for filename in [name, sections, *images]:
            shutil.copyfile(folder/filename, out/filename)
    delta = {}
    for label, trial in actual["checkpoints"].items():
        earlier = old["checkpoints"][label]
        delta[label] = {key:trial[key]-earlier[key] for key in
                        ("canvas_units","donor_units","section_peak_depth","section_90pct_width_mm","mass_fraction_in_last_50mm")}
    receipt = dict(scale=scale, kernel=current_id, previous_kernel=prior_id,
                   identical_checkpoint_fields=actual==old, identical_section_csv=exact_sections, identical_images=exact_images,
                   pressure_and_turn_traces_identical=all(actual[k]["trace"]==old[k]["trace"]
                     for k in ("pressure_ramp","turn_and_reversal")) if scale==1 else None, new_minus_earlier=delta)
    (out/f"regression-{scale}x.json").write_text(json.dumps(receipt, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--scale",type=int,choices=(1,2,4),required=True)
    options = parser.parse_args()
    check(options.scale, options.output)
