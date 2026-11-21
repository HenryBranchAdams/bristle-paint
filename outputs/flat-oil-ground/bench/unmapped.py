"""Repeat the preceding release's A–F and independent film and landing controls on unmapped ground."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT.parent / "flat-oil-transfer/evidence/current"
sys.path.insert(0, str(ROOT/"agent"))
import engine
sys.path.insert(0, str(ROOT.parent/"flat-oil-engine/bench"))
import native_strokes
import native_transfer


def run(out, scale):
    out.mkdir(parents=True, exist_ok=True)
    assert native_strokes.Engine is engine.Engine
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        native_strokes.run(folder, scale, "flow")
        name = f"native-flow-{scale}x.json"
        new, old = [json.loads((path/name).read_text()) for path in (folder, PREVIOUS)]
        kernel, previous = new.pop("kernel"), old.pop("kernel")
        assert kernel == engine.NATIVE_ID and kernel != previous and new == old
        section = f"sections-flow-{scale}x.csv"
        assert (folder/section).read_bytes() == (PREVIOUS/section).read_bytes()
        images = sorted(p.name for p in folder.glob("*.png"))
        assert all((folder/file).read_bytes()==(PREVIOUS/file).read_bytes() for file in images)
        result = dict(native_scale=scale, kernel=kernel, preceding_kernel=previous,
                      identical_all_checkpoint_fields=True, identical_section_csv=True, identical_images=images)
        if scale==1:
            for name, check in (("two-landings", native_transfer.landings), ("filmed-lifts", lambda: native_transfer.filmed(folder))):
                assert check() == json.loads((PREVIOUS/(name+".json")).read_text())
                result[name] = "identical to preceding release"
    (out/f"unmapped-{scale}x.json").write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--scale", type=int, choices=(1,2,4), required=True)
    a=parser.parse_args()
    run(a.output, a.scale)
