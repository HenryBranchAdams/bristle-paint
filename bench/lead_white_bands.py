"""Read three reflectance bands for two particle sizes from Gonzalez et al., Figure 6."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

from feed_retention import OUT
from wet_tile import save

FIGURE = "https://media.springernature.com/full/springer-static/image/art%3A10.1038%2Fs41598-020-78623-5/MediaObjects/41598_2020_78623_Fig6_HTML.png"
DIGEST = "e569430a6838e0c01d7ffe70bfecd27a3f275f6a6e4efe3039aa40410690ddb9"


def main(figure):
    assert hashlib.sha256(figure.read_bytes()).hexdigest()==DIGEST
    with Image.open(figure) as im:
        assert im.size==(968,731)
        r,g,b=np.moveaxis(np.asarray(im.convert("RGB")),-1,0)
    # Tick centers on the original source. Use the uppermost connected
    # curve segment at each selected column to exclude the arrows and insets.
    OUT.mkdir(parents=True,exist_ok=True)
    bands={}
    for name,mask in (("fine",(b>200)&(g<48)&(r<48)),("coarse",(r>200)&(g<48)&(b<48))):
        samples={}
        for nm in (450,550,650):
            x=round(107+(nm-400)*(946-107)/400)
            ys=[]
            for j in range(x-1,x+2):
                indices=np.flatnonzero(mask[:625,j])
                breaks=np.flatnonzero(np.diff(indices)>1)+1
                ys.extend(np.split(indices,breaks)[0])
            reflectance=70-(np.median(ys)-29)*(70-20)/(585-29)
            samples[nm]=round(float(reflectance),1)
        bands[name]=samples
    save(OUT/"lead-white.json",dict(paper="https://doi.org/10.1038/s41598-020-78623-5",
        figure=FIGURE,sha256=DIGEST,thickness_um=60,backing="calibrated test paper",
        size_as_reported={"fine":"<400 nm","coarse":">20 micrometres"},reflectance_percent=bands,
        method="Median curve center across three adjacent plot columns, linear tick interpolation. Approximate readings from a plotted line."))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("figure",type=Path)
    main(parser.parse_args().figure)
