"""Read visible blue interruptions from the native photographs in Blick's oil-ground demonstration."""
import argparse
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from wetting_front import OUT
from wet_tile import save

SOURCE="https://assets.ctfassets.net/f1fikihmjtrp/4p4xA85bIBALdQeJVTwRdZ/523a72a8bc2461d3f19048604ab5f686/SC_Managing_absorbent_grounds.pdf"
DIGEST="89cff65e073f3e6a13b6293581aaa595a8cfeb8f2589cc4b21f089e217a9fd05"
# Coordinates on a 485 px wide display of each photograph. The left mark end
# and visible bristle edge bracket the exposed path; sample only the interior.
SPECS=(("absorbent ground",((73,158),(107,151),(157,146),(210,146),(282,150)),(88,146,97,158)),
       ("oiled ground",((96,155),(125,143),(165,129),(209,123),(265,132),(320,153),(336,161)),(158,119,170,131)))


def measure(pixels,centers,blue):
    height,width,_=pixels.shape
    scale=width/485
    anchors=np.array(centers)*scale
    lo,hi=anchors[0,0],anchors[-1,0]
    xs=np.arange(int(np.ceil(lo+.2*(hi-lo))),int(np.ceil(lo+.75*(hi-lo))))
    assert xs.max()<width
    center=np.interp(xs,anchors[:,0],anchors[:,1])
    r,g,b=pixels.transpose(2,0,1).astype(float)
    chroma=(2*b-r-g)/np.maximum(1,r+g+b)
    # Independent untouched-ground strip and a continuous blue core in each
    # exposure set the endpoints. No paint/background pixel is hand erased.
    paper=chroma[round(72*scale):round(84*scale),xs]
    backing=np.median(paper,axis=0)
    x0,y0,x1,y1=np.rint(np.asarray(blue)*scale).astype(int)
    pigment=np.median(chroma[y0:y1,x0:x1])
    assert np.min(pigment-backing)>.1
    scores=[]
    for half in (7,10,13):
        ys=(np.rint(center).astype(int)+np.arange(-round(half*scale),round(half*scale)+1)[:,None])
        assert ys.min()>=0 and ys.max()<height
        projection=(chroma[ys,xs]-backing)/(pigment-backing)
        control=(paper-backing)/(pigment-backing)
        for t in (.15,.25,.35):
            ground_like=projection<t
            scores.append(dict(half_width_display_px=half,threshold=t,sites=projection.size,
                               ground_like_fraction=float(ground_like.mean()),
                               blue_rich_fraction=float((projection>1-t).mean()),
                               by_path_quarter=[float(a.mean()) for a in np.array_split(ground_like,4,axis=1)],
                               ground_control=float((control<t).mean())))
    return dict(native_wh=[width,height],path_anchors_display=centers,blue_ref_display=blue,
                x_range_native=[int(xs[0]),int(xs[-1])],blue_chroma=float(pigment),
                blue_ref_rgb=np.median(pixels[y0:y1,x0:x1],axis=(0,1)).tolist(),scores=scores)


def main(pdf):
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==DIGEST
    rows=[]
    with TemporaryDirectory() as tmp:
        subprocess.run(["pdfimages","-j",str(pdf),str(Path(tmp)/"figure")],check=True)
        for i,(label,centers,blue) in enumerate(SPECS):
            path=Path(tmp)/f"figure-{i:03}.jpg"
            rows.append(dict(condition=label,encoded_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                             **measure(np.array(Image.open(path).convert("RGB")),centers,blue)))
    OUT.mkdir(parents=True,exist_ok=True)
    save(OUT/"photographed-ground.json",dict(source=SOURCE,pdf_sha256=DIGEST,
         sampled_fraction_of_exposed_path=[.2,.75],rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    main(parser.parse_args().pdf)
