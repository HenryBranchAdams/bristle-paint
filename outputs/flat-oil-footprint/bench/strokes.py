"""Run the inherited gestures with cell-integrated contact and the same material settings."""
import argparse
import hashlib
import re
from pathlib import Path
import sys
import tempfile
import zipfile

from interchange import ROOT, PREVIOUS, coupons, engine, save
import series

RESULTS = ROOT/"evidence"/"current"

def use_area(build):
    def document(*args, **kwargs):
        doc = build(*args, **kwargs)
        doc["footprint"] = "cell_integral"
        return doc
    return document


def exercise(group, scale):
    RESULTS.mkdir(parents=True, exist_ok=True)
    if group in ("pulls","rest","depletion","landings"):
        coupons.document = use_area(coupons.document)
        series.run(RESULTS/"gestures", group, scale, "graph", "faces")
    elif group == "feedback":
        import edge_feedback
        import verify_replay
        verify_replay.ROOT = ROOT
        coupons.document = use_area(coupons.document)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            edge_feedback.ROOT = tmp
            (tmp/"evidence").mkdir()
            result = edge_feedback.test(scale, tmp)
            for path in (tmp/"evidence").iterdir():
                (RESULTS/path.name).write_bytes(path.read_bytes())
        save(RESULTS/f"feedback-{scale}x.json", result)
    else:
        sys.path.insert(1, str(ROOT.parent/"flat-oil-transfer/bench"))
        if group == "stripes":
            # The older stripe benchmark uses the original unmapped coupon helpers.
            sys.modules.pop("coupons", None)
            import donor_stripes
            donor_stripes.study = use_area(donor_stripes.study)
            for n in (8,16):
                donor_stripes.run(n,scale,0,RESULTS/"stripes")
        else:
            import swipes
            swipes.Swipe.gesture = use_area(swipes.Swipe.gesture)
            archive = swipes.smudges.ARCHIVE
            assert hashlib.sha256(archive.read_bytes()).hexdigest() == swipes.smudges.EXPECTED_ARCHIVE
            folder = RESULTS/"smudges"
            folder.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive) as f:
                name = re.compile(re.escape(swipes.smudges.FOLDER) + r"smudge(\d+)\.png")
                indices = sorted(int(m[1]) for path in f.namelist() if (m:=name.fullmatch(path)))
                assert len(set(indices)) == len(indices) == 12
                rows = [swipes.run(swipes.Swipe(f,i),scale,.85,.85,folder) for i in indices]
            save(folder/f"all-{scale}x.json", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("pulls","depletion","rest","landings","smudges","stripes","feedback"))
    parser.add_argument("scale", type=int, choices=(1,2,4))
    args = parser.parse_args()
    exercise(args.group, args.scale)
