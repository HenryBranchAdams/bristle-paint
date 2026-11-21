"""Run the public oil models on the physical-scale A–F gestures and an artist's persistent flat."""
import argparse
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from flick_sections import OUT
from live_squeeze import add_print_gaps
from oil_setup import run as operate
from pressed_flank_surface import main as prepared_panels
from wet_tile import Engine, NATIVE_ID, ROOT, baseline, save

sys.path.insert(1,str(ROOT/"outputs/flat-oil-feed/bench"))
from gestures import run as gesture_suite


def main(scale):
    starter=baseline()
    rows=[]
    for name in ("starter","exterior fraction"):
        def configured(doc):
            doc=dict(doc,format=starter["format"],pose_sampling=starter["pose_sampling"],
                     optical_depth_scale=starter["optical_depth_scale"])
            doc["canvas"]["ground_map"]["tuft_surface"]="firm_at_touchdown"
            if name=="exterior fraction":
                doc["wet_tip_shape"]="exterior_fraction"
            return Engine(doc)
        with tempfile.TemporaryDirectory() as temp:
            impl=SimpleNamespace(Engine=configured,NATIVE_ID=NATIVE_ID)
            for group in ("strokes","controls","rest"):
                gesture_suite(scale,group,implementation=impl,destination=Path(temp),
                    brush_feed=starter["brush_feed"],tip_fraction=1,coat_fraction=.15,
                    wet_exchange=starter["wet_exchange"],wet_rework=starter["wet_rework"],
                    prepare_landings=lambda doc,s:add_print_gaps(doc,s,25))
                path=Path(temp)/f"gestures/{scale}x/{group}.json"
                rows.append(dict(model=name,group=group,results=json.loads(path.read_text())))
    out=dict(kernel=NATIVE_ID,scale=scale,groups=rows)
    if scale==1:
        prepared_panels(wet_tip_shape="exterior_fraction",output=OUT)
        ops={}
        for name in ("starter","exterior fraction"):
            artist=json.loads((ROOT/"studies/artist-flat.json").read_text())
            if name=="starter":
                artist.pop("wet_tip_shape",None)
            else:
                artist["wet_tip_shape"]="exterior_fraction"
            ops[name]={k:operate("unmodified" if k=="recommended" else k,artist)["strokes"] for k in
                       ("recommended","quarter red load","twice crossing speed","wipe after crossing")}
            assert ops[name]["wipe after crossing"][-1]["donor_in_prints"]==[0,0]
            assert min(ops[name]["recommended"][-1]["donor_in_prints"])>0
        out["operating"]=ops
    save(OUT/f"suite-{scale}x.json",out)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scale",type=int,choices=[1,2,4])
    main(parser.parse_args().scale)
