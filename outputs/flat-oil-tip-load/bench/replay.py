"""Replay the six gestures and joined trial with the same paint placed at the tips first."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT.parent/"flat-oil-feed"
OUT = ROOT/"evidence"
sys.path.insert(0,str(ROOT/"agent"))
import engine
sys.path.insert(1,str(PREVIOUS/"bench"))
import gestures
import joined


def run(scale,group):
    feed = json.loads((PREVIOUS/"evidence/development.json").read_text())["selected"]
    if group == "joined":
        joined.run(scale,release=ROOT,source=PREVIOUS/f"evidence/joined/{scale}x",
                   brush_feed=feed,tip_fraction=1)
    else:
        gestures.run(scale,group,implementation=engine,destination=OUT,brush_feed=feed,tip_fraction=1)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    p.add_argument("group",choices=("strokes","rest","controls","joined"))
    args=p.parse_args()
    run(args.scale,args.group)
