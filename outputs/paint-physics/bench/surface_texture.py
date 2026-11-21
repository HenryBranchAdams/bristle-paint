"""Compare lateral scales and direction of measured oil topography and a native straight pull."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT.parent/"flat-oil-transfer"
PITCH_MM = .05
N = 200
TRAVEL_MM = (10,25,45,85,125)


def save(path, data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")


def csv_table(path, rows):
    with path.open("w",newline="") as stream:
        table = csv.DictWriter(stream,fieldnames=list(rows[0]))
        table.writeheader()
        table.writerows(rows)


class Texture:
    def __init__(self):
        self.axis = np.arange(N,dtype=float)-(N-1)/2
        self.window = np.outer(np.hanning(N),np.hanning(N))
        kx,ky = np.meshgrid(np.fft.fftfreq(N,d=PITCH_MM),np.fft.fftfreq(N,d=PITCH_MM))
        freq = np.hypot(kx,ky)
        self.band = (freq>=.5) & (freq<=5)
        self.sorted = np.argsort(freq[self.band])
        self.frequency = freq[self.band][self.sorted]
        self.roots = np.exp(2j*np.arctan2(ky,kx))[self.band][self.sorted]

    def read(self, height):
        if height.shape!=(N,N) or not np.all(np.isfinite(height)):
            raise ValueError("expected a finite 10 mm tile at 50 µm pitch")
        # The coordinate axes are orthogonal and centered, giving the least-squares plane.
        z = height-height.mean()
        energy = self.axis@self.axis
        gx,gy = (self.axis@mean/energy for mean in (z.mean(axis=0),z.mean(axis=1)))
        z -= self.axis[None,:]*gx+self.axis[:,None]*gy
        low,high = np.quantile(z,[.05,.95])
        power = abs(np.fft.fft2(z*self.window)[self.band][self.sorted])**2
        total = power.sum()
        row = dict(p95_minus_p05=float(high-low), median_wavelength_mm=None,
                   directional_coherence=None,ridge_axis_deg=None)
        if total > 1e-20:
            moment = power@self.roots/total
            row.update(median_wavelength_mm=float(1/self.frequency[np.searchsorted(np.cumsum(power),total/2)]),
                       directional_coherence=float(abs(moment)),
                       ridge_axis_deg=float((np.rad2deg(np.angle(moment))/2+90)%180))
        return row


def highpass(z):
    # Ji et al. describe subtracting a 100-pixel-radius local mean. Use a circular
    # 5 mm mean on the native surface. Only the central tile survives convolution.
    if z.shape!=(2*N,2*N):
        raise ValueError("a 5 mm halo is required")
    axis=np.minimum(np.arange(2*N),2*N-np.arange(2*N))
    disk=(axis[None,:]**2+axis[:,None]**2<=(N//2)**2).astype(float)
    smoothed=np.fft.irfft2(np.fft.rfft2(z)*np.fft.rfft2(disk/disk.sum()),s=z.shape,axes=(0,1))
    half=N//2
    return (z-smoothed)[half:half+N,half:half+N]


def manufactured(texture):
    y,x=np.indices((N,N))*PITCH_MM
    rows=[]
    for expected,kx,ky in ((0,0,2),(90,2,0),(135,1.2,1.2)):
        z=np.cos(2*np.pi*(x*kx+y*ky))+3*x-2*y
        stats=texture.read(z)
        error=abs((stats["ridge_axis_deg"]-expected+90)%180-90)
        assert error<.1 and abs(stats["median_wavelength_mm"]-1/np.hypot(kx,ky))<.005
        assert stats["directional_coherence"]>.99
        rows.append(dict(expected_axis=expected,profile=stats))
    y,x=np.indices((2*N,2*N))
    planar_error=float(abs(highpass(2.+x*.003-y*.007)).max())
    assert planar_error<1e-12 and texture.read(np.full((N,N),4.))["ridge_axis_deg"] is None
    return dict(manufactured=rows,max_filtered_plane_error=planar_error)


def scan(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
        raise ValueError(f"source hash differs for {path.name}")
    with path.open("rb") as stream:
        w,h,bits,color,compress,filter_type,interlace=struct.unpack(">IIBBBBB",stream.read(29)[16:29])
    if (w,h,bits,color,compress,filter_type,interlace)!=(2401,3001,16,2,0,0,0):
        raise ValueError(f"unexpected primary scan dimensions or encoding for {path.name}")
    raw=subprocess.check_output(["ffmpeg","-loglevel","error","-i",str(path),"-frames:v","1","-f","rawvideo",
                                 "-pix_fmt","rgb48be","pipe:1"])
    rgb=np.frombuffer(raw,dtype=">u2").reshape(h,w,3)
    codes=rgb[...,0]
    if not np.array_equal(codes,rgb[...,1]) or not np.array_equal(codes,rgb[...,2]):
        raise ValueError("expected identical height channels")
    return codes


def measured(directory, out):
    texture=Texture()
    save(out/"controls.json",manufactured(texture))
    with (ROOT/"evidence/ji-archive.csv").open(newline="") as stream:
        inventory=list(csv.DictReader(stream))
    rows=[]
    summaries=[]
    for record in inventory:
        name=record["file"]
        codes=scan(directory/name,record["sha256"])
        start=len(rows)
        for y in range(0,3000,N):
            for x in range(0,2400,N):
                tile=codes[y:y+N,x:x+N]
                height=tile.astype(float)*(500/65535)-200
                stats=texture.read(height)
                rows.append(dict(file=name,x_mm=x*PITCH_MM,y_mm=y*PITCH_MM,
                                 clipped_fraction=float(np.mean((tile==0)|(tile==65535))),**stats))
        group=rows[start:]
        low_clip=[r for r in group if r["clipped_fraction"]<=.01]
        summary=dict(file=name,sha256=record["sha256"],download=record["download"],tiles=len(group),
                     low_clip_tiles=len(low_clip),all_pixels_at_upper_limit=float(np.mean(codes==65535)),
                     all_pixels_at_lower_limit=float(np.mean(codes==0)))
        for label,data in (("all",group),("low_clip",low_clip)):
            summary[label]={key:np.quantile([r[key] for r in data],[.25,.5,.75]).tolist()
                            for key in ("directional_coherence","median_wavelength_mm","p95_minus_p05")} if data else None
        summaries.append(summary)
    csv_table(out/"measured-tiles.csv",rows)
    save(out/"paintings.json",summaries)


def simulated(support,out):
    # Read the current native binding before the earlier helpers import Engine.
    sys.path.insert(0,str(NATIVE/"agent"))
    import engine
    sys.path.insert(0,str(ROOT.parent/"flat-oil-engine/bench"))
    import native_strokes
    assert engine.Engine is native_strokes.Engine
    scale=4
    doc=native_strokes.operating_study("straight-and-crossing",scale,"flow")
    doc["canvas"]["support"]=support
    rows=[]
    texture=Texture()
    with engine.Engine(doc) as brush:
        for action in doc["actions"][:2]:
            brush.apply(action)
        for elapsed in (0,60):
            if elapsed:
                brush.apply(dict(op="wait",seconds=elapsed))
            for distance in TRAVEL_MM:
                # At 4× the 15 mm flat is 300 native pixels across. Each tile is
                # centered on the handle path, which starts at base cell (50,136).
                cx,cy = (50+round(distance/.2))*scale,136*scale
                box=[cx-N,cy-N,2*N,2*N]
                fields={"paint":brush.surface("amount",box)}
                if elapsed==0:
                    fields["ground"]=brush.surface("tooth",box)
                for name,values in fields.items():
                    surface=np.asarray(values,dtype=float).reshape(2*N,2*N)
                    center=surface[N//2:N+N//2,N//2:N+N//2]
                    stats=texture.read(highpass(surface))
                    rows.append(dict(kernel=engine.NATIVE_ID,support=support,field=name,seconds_since_release=elapsed,
                                     travel_mm=distance,x_center_px=cx,y_center_px=cy,pitch_mm=PITCH_MM,
                                     positive_fraction=float((center>0).mean()),mean_native_value=float(center.mean()),**stats))
    csv_table(out/("native-"+support+".csv"),rows)


def report(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    items=json.loads((out/"paintings.json").read_text())
    native=[]
    for support in ("paper","primed_canvas"):
        with (out/("native-"+support+".csv")).open(newline="") as stream:
            native.extend(csv.DictReader(stream))
    summaries=[]
    for support in ("paper","primed_canvas"):
        for field,time in (("ground","0"),("paint","0"),("paint","60")):
            selection=[r for r in native if (r["support"],r["field"],r["seconds_since_release"])==(support,field,time)]
            result=dict(support=support,field=field,seconds_since_release=int(time),tiles=len(selection))
            for k in ("directional_coherence","median_wavelength_mm","positive_fraction","p95_minus_p05"):
                result[k]=np.quantile([float(r[k]) for r in selection if r[k]],[.25,.5,.75]).tolist()
            summaries.append(result)
    result=dict(measured_paintings=len(items),measured_tiles=sum(p["tiles"] for p in items),
        measured_medians_range={k:[min(p["all"][k][1] for p in items),max(p["all"][k][1] for p in items)]
                              for k in ("directional_coherence","median_wavelength_mm","p95_minus_p05")},
        native=summaries)
    save(out/"summary.json",result)
    fig,axes=plt.subplots(1,2,figsize=(10,4.1))
    for ax,k,title in zip(axes,("directional_coherence","median_wavelength_mm"),("Alignment of the ridges","Median wavelength (mm)")):
        for i,p in enumerate(items):
            q1,median,q3=p["all"][k]
            ax.plot([i+1,i+1],[q1,q3],color="#9dacab",lw=2)
            ax.scatter(i+1,median,s=22,color="#345655")
        for i,support in enumerate(("paper","primed_canvas")):
            row=next(r for r in summaries if (r["support"],r["field"],r["seconds_since_release"])==(support,"paint",0))
            q1,median,q3=row[k]
            x=14+1.7*i
            ax.plot([x,x],[q1,q3],color="#b86a46",lw=2)
            ax.scatter(x,median,s=30,color="#9c472b",marker="D")
        ax.set_title(title,loc="left",fontsize=13)
        ax.set_xticks([1,4,8,12,14,15.7],["1","4","8","12","P","C"])
        ax.set_xlabel("Published painting                  Engine")
        ax.spines[["right","top"]].set_visible(False)
        ax.grid(axis="y",alpha=.16)
        if k=="directional_coherence":
            ax.set_ylim(0,1)
        else:
            ax.set_ylim(.2,2.)
    fig.suptitle("Measured paint texture across twelve oil paintings",x=.075,ha="left",fontsize=16,weight="bold")
    fig.subplots_adjust(left=.075,right=.985,top=.8,bottom=.25,wspace=.21)
    fig.text(.075,.075,"Dots and bars show medians and middle halves across 10 mm tiles. P and C are the same straight pull on procedural paper and canvas.",fontsize=8.8)
    fig.text(.075,.025,"The measured works use canvas paper. Texture direction and spacing can be compared without assigning micrometres to engine depth.",fontsize=8.8)
    fig.savefig(out/"Ridge-texture.png",dpi=160,facecolor="white")
    plt.close(fig)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    subs=parser.add_subparsers(dest="job",required=True)
    refs=subs.add_parser("scans")
    refs.add_argument("directory",type=Path)
    paint=subs.add_parser("native")
    paint.add_argument("support",choices=("paper","primed_canvas"))
    subs.add_parser("report")
    a=parser.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    if a.job=="scans":
        measured(a.directory,a.output)
    elif a.job=="native":
        simulated(a.support,a.output)
    else:
        report(a.output)
