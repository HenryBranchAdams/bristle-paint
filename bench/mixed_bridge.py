"""Score mixed-motion liquid transfer from the measured pure-mode curves, without fitting mixed points."""
import bisect
import csv
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs/paint-physics/evidence/pressed-flank"
DATA=Path(__file__).with_name("fixtures")/"khandavalli-2017-figure12.csv"
SOURCE="https://people.umass.edu/jpr/pub_files/JNNFM2017v243p16_26.pdf"


def interpolate(samples,speed):
    # The experimental graph is linear in fraction and logarithmic in speed.
    speeds=sorted(samples)
    k=bisect.bisect_left(speeds,speed)
    if k<len(speeds) and speeds[k]==speed:
        return samples[speed]
    if k==0 or k==len(speeds):
        raise ValueError("requested speed is outside the digitized observations")
    a,b=speeds[k-1:k+1]
    t=math.log(speed/a)/math.log(b/a)
    return samples[a]*(1-t)+samples[b]*t


def main():
    pure={mode:{} for mode in ("slide","open")}
    rows=[]
    with DATA.open() as stream:
        for r in csv.DictReader(stream):
            # Coordinates relative to the (344,262) crop of page 9 rendered
            # using pdftoppm -scale-to 3500. Axis ticks are at x=172/400/629
            # (1/10/100 mm/s) and y=628/2 (fractions 0.1/0.7).
            vx,vz=(float(r[name]) for name in ("vx","vz"))
            fraction=.1+(628-int(r["y_px"]))* .6/626
            plotted_speed=10**((int(r["x_px"])-172)/228.5)
            speed=vz if vz else vx
            assert abs(math.log(plotted_speed/speed))<.035
            if r["mode"]=="mixed":
                rows.append(dict(vx=vx,vz=vz,observed=fraction))
            else:
                pure[r["mode"]][speed]=fraction
    for row in rows:
        vx,vz=row["vx"],row["vz"]
        slide,opening=interpolate(pure["slide"],vx),interpolate(pure["open"],vz)
        row.update(slide_only=slide,opening_only=opening,
                   speed_weighted=(vx*slide+vz*opening)/(vx+vz))
    errors={name:sum(abs(r[name]-r["observed"]) for r in rows)/len(rows)
            for name in ("slide_only","opening_only","speed_weighted")}
    bound=abs(pure["open"][10]-pure["slide"][10])/2
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"mixed-bridge.json").write_text(json.dumps(dict(source=SOURCE,figure=12,
        pdf_sha256="98d6ffbda6262b55feeb2bb8a405bbe5acaf7a4508968d1153f23ff8df96065b",
        fluid="8M PEO", fraction="mass transferred from cavity to receiving plate / initial fluid mass",
        pure=pure, mixed=rows, mean_absolute_error=errors, same_speed_lower_bound_10_mm_s=bound),
        indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
