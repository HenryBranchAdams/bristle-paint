"""Measure visible track persistence at matched fractions of the exposed stroke length."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from blue_lanes import chroma
from ground_breakup import DIGEST, SOURCE, SPECS
from selective_wipe import OUT
from wet_tile import save
from wiped_transport import profile_persistence


def main(pdf):
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==DIGEST
    prior=json.loads((OUT.parent/"first-wetting/photographed-ground.json").read_text())["rows"]
    rows=[]
    with TemporaryDirectory() as folder:
        prefix=Path(folder)/"figure"
        subprocess.run(["pdfimages","-j",str(pdf),str(prefix)],check=True)
        for i,(name,points,_) in enumerate(SPECS):
            file=prefix.with_name(f"figure-{i:03}.jpg")
            assert hashlib.sha256(file.read_bytes()).hexdigest()==prior[i]["encoded_sha256"]
            with Image.open(file) as im:
                fc=chroma(np.asarray(im.convert("RGB")))
                anchors=np.asarray(points)*im.width/485
            span=np.ptp(anchors[:,0])
            xs=np.arange(np.ceil(anchors[0,0]+.20*span),np.ceil(anchors[0,0]+.75*span),dtype=int)
            center=np.interp(xs,anchors[:,0],anchors[:,1])
            half=round(21/480*span)
            for offset in (-.02,0,.02):
                ys=np.rint(center+offset*span).astype(int)+np.arange(-half,half+1)[:,None]
                strip=fc[ys,xs]
                # A flat profile carries no direction. Record the available
                # contrast alongside the normalized correlations.
                rows.append(dict(condition=name,path_offset_fraction=offset,crop_shape=list(strip.shape),
                    median_transverse_chroma_sd=float(np.median(strip.std(axis=0))),
                    correlations=[profile_persistence(strip,round(span/k)) for k in (24,12,6)]))
    OUT.mkdir(parents=True,exist_ok=True)
    save(OUT/"visible-persistence.json",dict(source=SOURCE,pdf_sha256=DIGEST,
        strip_width_over_exposed_length=21/240,lag_over_exposed_length=[1/24,1/12,1/6],rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    main(parser.parse_args().pdf)
