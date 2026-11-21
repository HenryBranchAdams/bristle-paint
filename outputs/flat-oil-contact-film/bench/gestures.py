"""Replay the existing A–F gestures with contact film enabled, retaining the physical controls."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"agent"))
import engine
sys.path.insert(1,str(ROOT.parent/"flat-oil-color-texture/bench"))
import roadmap


if __name__=="__main__":
    assert engine.ROOT==ROOT/"agent"
    roadmap.ROOT=ROOT
    original=roadmap.coupons.document
    def study(*args,**kwargs):
        doc=original(*args,**kwargs)
        doc["wet_exchange"]="film_split"
        return doc
    roadmap.coupons.document=study
    roadmap.main()
