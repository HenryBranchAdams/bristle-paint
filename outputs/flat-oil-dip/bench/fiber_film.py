"""Read experimental symbols in Dincau et al. fig. 2a and 2b from the published vector PDF."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import tempfile
from xml.etree import ElementTree

OUT = Path(__file__).resolve().parents[1]/"evidence"
PDF_SHA = "abe460d621b3f6490d23c0211cb9cd1fa5594f02b80791ed8b0bbfe181050085"
SOURCE = "https://sauretlab.umd.edu/publications/2020_Dincau_JFM_ParticleEntrainment_Fibre_DiluteSuspension.pdf"
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
OILS = {"AP100":0.132,"AR200":0.243,"AP1000":1.42}


def film_ratio(ca,go):
    return 1.34*ca**(2/3)/(1+2.53*go**1.85/(1+1.79*go**.85))


def annulus_mm3(radius_um, thickness_um, wetted_mm, exposed_fibres):
    """Uniform exterior volume, assuming separated cylindrical wet lengths."""
    return math.pi*thickness_um*(2*radius_um+thickness_um)*1e-6*wetted_mm*exposed_fibres


def markers(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest()!=PDF_SHA:
        raise ValueError("use the source PDF identified in the recorded figure")
    with tempfile.TemporaryDirectory() as folder:
        svg = Path(folder)/"figure.svg"
        subprocess.run(["pdftocairo","-f","5","-l","5","-svg",str(pdf),str(svg)],check=True)
        root = ElementTree.parse(svg).getroot()
    rows = []
    for p in root.iter():
        if not p.tag.endswith("path") or p.get("stroke-width")!="0.507":
            continue
        path = p.get("d")
        if "".join(re.findall("[MLCZ]",path)) not in ("MLLLZM","MCCCCZM"):
            continue
        # Closed marker outlines exclude every theory line and error bar. The
        # shape bounds are symmetric around the symbol center for these paths.
        v = list(map(float,NUMBER.findall(path)))
        a,b,c,d,e,f = map(float,NUMBER.findall(p.get("transform")))
        assert b==c==0
        x=e+a*(max(v[::2])+min(v[::2]))/2
        y=f+d*(max(v[1::2])+min(v[1::2]))/2
        color = int(float(NUMBER.findall(p.get("stroke"))[0]))
        if x < 240:
            if x<96 or (x>=154.5 and y>=117.5):
                continue  # Three legend symbols and the dimensional inset.
            panel="a"
            oil="AP100"
            radius,go={46:(125,.09),0:(275,.19),85:(600,.42)}[color]
            x0,x_dec,y0,y_dec=113.178,60.9065,175.674,44.117
        else:
            if (abs(x-280.62)<.08 and y<100) or (x>=339.6 and y>=115.95):
                continue
            panel="b"
            oil={0:"AP100",85:"AR200",92:"AP1000"}[color]
            radius,go=275,.19
            x0,x_dec,y0,y_dec=290.298,48.6745,175.779,36.422
        # Both anchor ticks are 10^-3. Values are read in PDF page points.
        ca=10**(-3+(x-x0)/x_dec)
        ratio=10**(-3+(y0-y)/y_dec)
        rows.append(dict(panel=panel,oil=oil,viscosity_pa_s=OILS[oil],radius_um=radius,
                         go=go,x_pt=x,y_pt=y,ca=ca,measured_h_over_r=ratio,
                         measured_h_um=ratio*radius,annular_nl_per_mm=1000*annulus_mm3(radius,ratio*radius,1,1),
                         eq35_h_over_r=film_ratio(ca,go),
                         thin_fibre_h_over_r=1.34*ca**(2/3)))
    return sorted(rows,key=lambda r:(r["panel"],r["radius_um"],r["viscosity_pa_s"],r["ca"]))


def run(pdf):
    rows=markers(pdf)
    OUT.mkdir(exist_ok=True)
    with (OUT/"fiber-figure-2.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    def stats(group):
        return dict(points=len(group),ca_range=[min(r["ca"] for r in group),max(r["ca"] for r in group)],
                    h_um_range=[min(r["measured_h_um"] for r in group),max(r["measured_h_um"] for r in group)],
                    median_absolute_relative_error={k:statistics.median(abs(r[k]/r["measured_h_over_r"]-1) for r in group)
                                                    for k in ("eq35_h_over_r","thin_fibre_h_over_r")})
    all_groups={}
    for p, r, oil in sorted({(x["panel"],x["radius_um"],x["oil"]) for x in rows}):
        group=[x for x in rows if (x["panel"],x["radius_um"],x["oil"])==(p,r,oil)]
        all_groups[f"{p}-{r}-{oil}"]=stats(group)
    # AP100 on the 275 µm fibre is drawn in both panels. Use only panel a for that series.
    distinct=[r for r in rows if (r["panel"],r["oil"])!=("b","AP100")]
    root=stats(distinct)
    result=dict(source=SOURCE,pdf_sha256=PDF_SHA,all_symbols=len(rows),series=all_groups,distinct_series=root,
        axes="Marker centers in PDF points. Main log axes calibrated from decade ticks. Inset, legend and theory paths excluded. AP100 on 275 µm glass is plotted twice, so the aggregate omits its panel b symbols. Two neighboring observations at the same speed on 125 µm are retained.",
        digitization="A 0.25 point displacement corresponds to approximately 1.3–1.6 percent in h/R and 1.0–1.2 percent in Ca. Physical error bars are often larger; the comparison uses marker centers only.",
        transfer="Clean isolated glass fibre withdrawn from a completely wetting Newtonian silicone oil bath. Inferring an exterior charge on an artist's flat also needs the actual wetted/exposed geometry, liquid, speed and gross tared load.")
    (OUT/"fiber-check.json").write_text(json.dumps(result,indent=2)+"\n")
    assert len(all_groups)==6 and len(distinct)>45
    print(len(rows),root)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdf",type=Path)
    run(p.parse_args().pdf)
