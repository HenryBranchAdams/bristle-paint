"""Measure the six wet brush silhouettes in Karimov et al., Figure 9."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

from rework_trials import ROOT, save

OUT=ROOT/"outputs/paint-physics/evidence/receding-contact"
SOURCE="https://mdpi-res.com/robotics/robotics-13-00094/article_deploy/html/images/robotics-13-00094-g009.png"
DIGEST="190b5fb2953abb73f6fe579ea54d99e3eac4c1fd7216e5bca50953d895ffcb5e"


def main(figure):
    assert hashlib.sha256(figure.read_bytes()).hexdigest()==DIGEST
    gray=np.asarray(Image.open(figure).convert("L"))
    assert gray.shape==(601,2044)
    # Below the numeric labels, inside the black panel, with vertical boundaries
    # in the empty space between adjacent footprints. All lengths remain pixels.
    edges=(24,225,450,745,1090,1470,2010)
    rows=[]
    for threshold in (64,128,192):
        row=[]
        for mark,(x0,x1) in enumerate(zip(edges,edges[1:])):
            mask=gray[192:583,x0:x1]>=threshold
            assert not (mask[0].any() or mask[-1].any() or mask[:,0].any() or mask[:,-1].any())
            y,x=np.nonzero(mask)
            width,length=np.ptp(x)+1,np.ptp(y)+1
            row.append(dict(label_half_z=mark,area_px=len(x),width_px=int(width),
                            length_px=int(length),aspect=float(length/width)))
        for item in row:
            area=item["area_px"]/row[-1]["area_px"]
            item.update(threshold=threshold,relative_area=area,
                        relative_width=item["width_px"]/row[-1]["width_px"],
                        relative_length=item["length_px"]/row[-1]["length_px"],
                        similar_shape_scale=float(np.sqrt(area)))
        rows.extend(row)
    save(OUT/"photographed-contact.json",dict(source=SOURCE,sha256=DIGEST,
         article="https://doi.org/10.3390/robotics13060094",figure=9,
         specimen="Malevich 6 synthetic brush, wetted 7 mm, semi-matte acrylic screen",
         crops=dict(y=[192,583],x_edges=edges),rows=rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("figure",type=Path)
    main(p.parse_args().figure)
