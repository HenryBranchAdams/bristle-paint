"""Digitize selected experimental markers in Wang's DTU thesis, figure 7.8, printed p. 119."""
import argparse
import csv
import hashlib
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
# Axes from the centers of labeled ticks. The 3.7 mm applicator is plotted in cm.
# The source labels the solvent ordinate wt% while expressing its numbers as fractions.
HASHES = ["8d1382d664d843b1995aaf90771a0571330acd5bef0a1a8015e1ca5509bc7d09",
          "be535b78ad5a279615546c3ba076922c31c4f897847ebb62283d5f86e0bd2e78"]
AXES = [
    {"solvent_mass_fraction": (301., .16, 28.5, .30), "viscosity_Pa_s": (573.5, 0, 335., 1400),
     "mean_height_um": (845.5, 210, 603.5, 250), "wavelength_mm": (1118.5, 2.5, 900.5, 4.5),
     "waviness_um": (1390.5, 0, 1163.5, 10)},
    {"solvent_mass_fraction": (300., .10, 28.5, .24), "viscosity_Pa_s": (572., 0, 330., 1600),
     "mean_height_um": (843.5, 210, 601.5, 250), "wavelength_mm": (1115.5, 2.5, 898., 4.5),
     "waviness_um": (1387., 0, 1142., 18)}]

# Approximate open-circle centers identified on the two original raster panels.
# Sample separated markers along dense curves. Include every plotted viscosity.
# The cropped left/right edge markers are pinned to the time-axis bounds.
SEEDS = [
    {"solvent_mass_fraction": [(88,77),(116,82),(154,92),(198,104),(252,117),(306,129),(360,142),(415,156),(468,166)],
     "viscosity_Pa_s": [(88,567),(133,565),(175,560),(206,555),(292,549),(387,537),(468,424)],
     "mean_height_um": [(97,604),(117,659),(145,681),(188,691),(231,706),(275,732),(317,747),(360,766),(403,782),(435,798)],
     "wavelength_mm": [(88,996),(106,980),(135,972),(175,971),(217,977),(260,981),(301,981),(344,982),(386,985),(415,985)],
     "waviness_um": [(97,1172),(116,1353),(130,1359),(145,1362),(173,1364),(216,1363),(258,1363),(301,1361),(345,1359),(387,1357),(430,1355)]},
    {"solvent_mass_fraction": [(87,126),(142,134),(197,145),(251,155),(292,164),(413,182)],
     "viscosity_Pa_s": [(87,559),(142,485),(197,426),(251,382),(292,358),(413,317)],
     "mean_height_um": [(97,627),(115,639),(145,649),(186,675),(228,686),(270,706),(312,724),(355,746),(399,760),(429,774)],
     "wavelength_mm": [(98,991),(145,991),(188,991),(230,991),(275,991),(320,991),(365,991),(409,991),(438,991)],
     "waviness_um": [(97,1130),(115,1174),(130,1178),(145,1179),(175,1181),(218,1181),(261,1181),(305,1181),(349,1180),(393,1179),(438,1179)]}]


def circle_center(gray, seed, left, right):
    # Bilinear ring samples away from horizontal/vertical joining lines and whiskers.
    # Score the dark printed ring against the white region immediately inside.
    angles = np.arange(6., 360., 6.) * np.pi / 180.
    angles = angles[(np.abs(np.sin(angles)) > .32) & (np.abs(np.cos(angles)) > .32)]
    c, s = np.cos(angles), np.sin(angles)
    def sample(x, y):
        ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
        ix = ix.clip(0, gray.shape[1]-2)
        iy = iy.clip(0, gray.shape[0]-2)
        a, b = (x-ix).clip(0,1), (y-iy).clip(0,1)
        return ((1-b)*((1-a)*gray[iy,ix] + a*gray[iy,ix+1])
                + b*((1-a)*gray[iy+1,ix] + a*gray[iy+1,ix+1]))
    dx, dy, radius = np.meshgrid(np.arange(-3,3.01,.5),np.arange(-4,4.01,.5),[7.5,8,8.5], indexing="ij")
    x, y, r = (seed[0]+dx.ravel())[:,None], (seed[1]+dy.ravel())[:,None], radius.ravel()[:,None]
    xx, yy = x+r*c, y+r*s
    valid = (xx>left+2) & (xx<right-2)
    contrast = sample(x+(r-3.8)*c, y+(r-3.8)*s) - .5*(sample(xx,yy)+sample(x+(r-.9)*c,y+(r-.9)*s))
    best = np.argmax((contrast*valid).sum(1) / np.maximum(1,valid.sum(1)))
    return float(x[best,0]),float(y[best,0])


def extract(pdf, out):
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp)/"panel"
        subprocess.run(["pdfimages","-png","-f","145","-l","145",str(pdf),str(prefix)],check=True)
        for i, name in enumerate(("model_S2","commercial_AF")):
            im = Image.open(f"{prefix}-{i:03d}.png").convert("RGB")
            if hashlib.sha256(im.tobytes()).hexdigest() != HASHES[i]:
                raise ValueError("the embedded panel does not match the edition digitized")
            gray = np.asarray(im.convert("L"), dtype=float)
            left, right = (88.5,468.5) if i == 0 else (87.5,467.5)
            for quantity, seeds in SEEDS[i].items():
                y0,v0,y1,v1 = AXES[i][quantity]
                for index,(coarse_x,coarse_y) in enumerate(seeds):
                    x, y = circle_center(gray,(coarse_x,coarse_y),left,right)
                    if i == 0 and quantity == "waviness_um" and index >= 2:
                        # These tightly spaced circles overlap at the sides. Their visible
                        # upper and lower arcs bracket each center in a narrow vertical strip.
                        midpoints = []
                        for col in range(round(x)-2,round(x)+3):
                            ys = np.flatnonzero(gray[coarse_y-13:coarse_y+14,col] < 100) + coarse_y-13
                            midpoints.append(.5*(ys[0]+ys[-1]))
                        y = float(np.median(midpoints))
                    if coarse_x <= left: x = left
                    if coarse_x >= right-.5: x = right
                    time = (x-left)*420/(right-left)
                    value = v0+(y-y0)*(v1-v0)/(y1-y0)
                    sd = ""
                    # Count whiskers only when both printed caps can be resolved
                    # outside the marker. The first commercial cap meets an axis.
                    if quantity=="waviness_um" and ((i==0 and index==0) or (i==1 and index>0)):
                        mid, col = round(y), round(x)
                        cap_rows = []
                        for offsets in (range(-18,-11),range(12,19)):
                            hits = [mid+d for d in offsets if np.sum(gray[mid+d,col-6:col+7]<100)>=8]
                            if not hits:
                                raise ValueError("the presumed standard-deviation cap is not resolved")
                            cap_rows.append(float(np.median(hits)))
                        sd = round(.5*(cap_rows[1]-cap_rows[0])*abs((v1-v0)/(y1-y0)),4)
                    records.append([name,quantity,x,y,round(time,4),round(value,6),sd])
    with out.open("w",newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["coating","quantity","figure_x_px","figure_y_px","seconds_since_application","value","resolved_waviness_sd_um"])
        writer.writerows(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    a = parser.parse_args()
    extract(a.pdf, ROOT/"evidence/wang-timed-coatings.csv")
