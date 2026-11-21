"""Fill the two missing 2x reference cases using the actual predecessor's native binary."""
import shutil
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/"flat-oil-footprint/bench"))
import ground_bandwidth

if __name__=="__main__":
    out=ROOT/"evidence/predecessor"
    out.mkdir(exist_ok=True)
    assert ground_bandwidth.engine.NATIVE_ID=="a43c7d811f96b24f"
    with tempfile.TemporaryDirectory() as scratch:
        ground_bandwidth.ROOT=Path(scratch)
        for terrain in ("smoothed","flat"):
            ground_bandwidth.test(terrain,2)
        for path in (Path(scratch)/"evidence/current/terrain").iterdir():
            shutil.copyfile(path,out/path.name)
