"""Make the same earlier edge-turn edit from a saved load on the finer measured ground."""
import argparse
from pathlib import Path
import tempfile
from replays import EVIDENCE, ROOT, apply_mode, coupons, save
import edge_feedback
import verify_replay


def run(scale):
    original=coupons.document
    def document(*args,**kwargs):
        return apply_mode(original(*args,**kwargs),"source_area")
    coupons.document=document
    verify_replay.ROOT=ROOT
    out=EVIDENCE/"feedback"
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        tmp=Path(scratch)
        (tmp/"evidence").mkdir()
        edge_feedback.ROOT=tmp
        result=edge_feedback.test(scale,tmp)
        for path in (tmp/"evidence").iterdir():
            (out/path.name).write_bytes(path.read_bytes())
    save(out/f"edge-{scale}x.json",result)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=[1,2,4])
    run(p.parse_args().scale)
