"""Run the established layer and A–F controls using the charge-capable public engine."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"agent"))
import engine
import measurement
import paint

sys.path.insert(1,str(ROOT.parent/"flat-oil-layers/bench"))
import layer_controls


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    a=p.parse_args()
    assert (engine.ROOT,measurement.ENGINE_ID,paint.ENGINE_ID)==(ROOT/"agent",engine.ENGINE_ID,engine.ENGINE_ID)
    layer_controls.ROOT=ROOT
    layer_controls.main(a.scale)
