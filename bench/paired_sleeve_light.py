"""Measure a fixed pair of visible/raking-light images on each Night Watch sleeve."""
import argparse
import hashlib
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from flick_closeup import sample
from flick_groove_direction import blur, directions
from flick_sections import OUT
from wet_tile import save

DOI = "https://doi.org/10.1038/s40494-025-01874-w"
PDF_SHA = "c7e3277a2683e911a1f9dd2e1f0340d69232d628e5947dd75885a737056dc874"
FIG_SHA = "bc1d7a1c43c084386f086bef9e7d5d8465dca3d569fbdfaf3e1902ca6d905ca9"
# Each box is in the intact published Figure 2 JPEG. Test patches are centers
# in the visible-light panel's coordinates. Keep text, arrows and borders out.
SLEEVES = (
    ("right", (3,5,332,536), (335,5,666,536), [(252,150),(205,295),(218,412)], 48),
    ("left", (3,546,202,955), (205,546,400,955), [(61,66),(101,245),(100,316)], 32),
)


def compare(figure, spec):
    name, first, second, sites, size = spec
    visible = np.asarray(figure.crop(first),float)
    raking = np.asarray(figure.crop(second),float)
    h,w = visible.shape[:2]
    y,x = np.mgrid[:h,:w]
    xy = np.column_stack((x.ravel(), y.ravel()))
    scale = np.array([raking.shape[1]/w, raking.shape[0]/h])

    def project(points, offset):
        return (points+.5)*scale-.5+offset

    # Register the broad tonal features outside all measurement squares.
    mask = (x>20)&(x<w-20)&(y>20)&(y<h-20)
    for cx,cy in sites:
        mask &= (np.abs(x-cx)>size/2+5) | (np.abs(y-cy)>size/2+5)
    excluded = (visible[:,:,0]>120)&(visible[:,:,1]<.6*visible[:,:,0])
    mask &= ~excluded
    luma = np.array([.2126,.7152,.0722])
    left = blur(visible@luma,4.)
    right = blur(raking@luma,4.)
    points = xy[mask.ravel()][::5]
    ref = left[points[:,1],points[:,0]]
    ref = (ref-ref.mean())/ref.std()
    trials = []
    for dx in range(-8,9):
        for dy in range(-8,9):
            values = sample(right,project(points,(dx,dy)))
            corr = np.mean(ref*(values-values.mean())/values.std())
            trials.append((corr,dx,dy))
    corr,dx,dy=max(trials)
    result = dict(sleeve=name,visible_box=first,raking_box=second,registration_dxdy=[dx,dy],
                  excluded_patch_registration_correlation=float(corr),patch_size=size,patches=[])
    crops = []
    for cx,cy in sites:
        pad = 18
        span = size//2+pad
        v, u = np.mgrid[cy-span:cy+span,cx-span:cx+span]
        coords = np.column_stack((u.ravel(), v.ravel()))
        shape = (*v.shape,3)
        support = np.zeros(v.shape,bool)
        support[pad:-pad,pad:-pad] = True
        vis = visible[v,u]
        def patch(offset):
            return sample(raking,project(coords,offset)).reshape(shape)
        rak = patch((dx,dy))
        raw = []
        for pixels in (vis,rak):
            region = pixels[pad:-pad,pad:-pad]
            raw.append(Image.fromarray(np.uint8(np.rint(region))))
        crops.append(raw)
        stats=[]
        for sigma in (.75,1.5):
            shifts = [directions(patch((dx+sx,dy+sy))@luma,support,sigma)
                      for sx in (-4,0,4) for sy in (-4,0,4)]
            stats.append(dict(sigma=sigma,visible=directions(vis@luma,support,sigma),
                              raking=directions(rak@luma,support,sigma),
                              raking_off_axis_range=[min(q["off_axis_fraction"] for q in shifts),
                                                     max(q["off_axis_fraction"] for q in shifts)]))
        result["patches"].append(dict(center=[cx,cy],measurements=stats))
    return result,crops


def main(pdf):
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==PDF_SHA
    with tempfile.TemporaryDirectory() as folder:
        prefix = Path(folder)/"fig"
        subprocess.run(["pdfimages","-f","6","-l","6","-j",str(pdf),str(prefix)],check=True)
        jpg=prefix.with_name("fig-000.jpg")
        assert hashlib.sha256(jpg.read_bytes()).hexdigest()==FIG_SHA
        with Image.open(jpg) as im:
            figure=im.convert("RGB")
    assert figure.size==(1000,1348)
    sheet=Image.new("RGB",(454,408),"#faf8f4")
    pen=ImageDraw.Draw(sheet)
    y=8
    rows=[]
    for spec in SLEEVES:
        row,crops=compare(figure,spec)
        rows.append(row)
        size=row["patch_size"]
        pen.text((6,y),f"Proper {row['sleeve']} sleeve",fill="black")
        y+=19
        for i,label in enumerate(("Visible","Raking")):
            pen.text((6,y+10),label,fill="black")
            for j,patch in enumerate(crops):
                sheet.paste(patch[i].resize((size*2,size*2),Image.Resampling.NEAREST),(64+118*j,y))
            y+=size*2+3
    pen.text((6,y+3),"De Keyser et al. (2025), Fig. 2. Crops, 2×. CC BY 4.0.",fill="black")
    sheet.save(OUT/"Sleeve-light.png")
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    args=parser.parse_args()
    rows=main(args.pdf)
    save(OUT/"sleeve-light.json",dict(doi=DOI,figure=2,pdf_sha256=PDF_SHA,jpeg_sha256=FIG_SHA,rows=rows))
