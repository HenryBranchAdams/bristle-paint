"""Read the painted surface and buried ground from Duivenvoorden et al., Fig. 9."""

from argparse import ArgumentParser
from hashlib import file_digest, sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from primer_sections import detrend
from rework_trials import save


SOURCE = "https://doi.org/10.1038/s40494-025-01583-4"
FIGURE_SHA = "aee2d0c1901f8734e9110fa1b473f864ac2b8dfc9197e317114231193f758f21"
SUPPLEMENT_SHA = "81ea0497de9b2fae29073c88823f4ded55c4c445703d7b3fe2175d5278efca5e"
PANELS = {
    "T1": (4, 5),
    "T3": (1014, 5),
    "T8": (4, 360),
    "Tend": (1014, 360),
}
COLUMNS = (430, 785)
LENGTH_UM = 3500
BANDS = (("150–500 µm", 150., 500.), ("500–1400 µm", 500., 1400.),
         ("above 1400 µm", 1400., np.inf))
DETECTORS = ((50., 3, 6), (40., 2, 5), (62., 4, 8))


def scan(pdf, page, index, expected):
    with TemporaryDirectory() as directory:
        prefix = Path(directory)/"paper"
        subprocess.run(["pdfimages","-f",str(page),"-l",str(page),"-png",str(pdf),str(prefix)],check=True)
        path = prefix.with_name(f"paper-{index:03d}.png")
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("use the specified publisher figure PDF")
        with Image.open(path) as fig:
            return np.asarray(fig.convert("RGB"),dtype=np.float64)


def blur(array, widths):
    for axis, sigma in enumerate(widths):
        x = np.arange(-3*sigma,3*sigma+1)
        bell = np.exp(-.5*(x/sigma)**2)
        array = np.apply_along_axis(lambda line:np.convolve(line,bell/bell.sum(),mode="same"),
                                    axis,array)
    return array


def ruler(panel):
    # The white vertical bar is 200 micrometres. Figure 9 already corrects the
    # refractive index and stretches the vertical view by a factor of five.
    white = (panel[182:326,-14:-3].min(axis=-1)>205).any(axis=1)
    rows = np.flatnonzero(white)
    assert 90 < len(rows) < 106 and np.all(np.diff(rows)==1)
    return 200./len(rows)


def continuous_edge(strength):
    """Favor a continuous boundary through the broad chalk-scattering band."""
    n,m = strength.shape
    weights = np.full(n,-np.inf)
    parents = np.zeros((m,n),dtype=np.int32)
    weights[:] = strength[:,0]
    rows = np.arange(n)
    for x in range(1,m):
        shifts = np.arange(-4,5)
        previous = rows[None,:] + shifts[:,None]
        valid = (previous>=0)&(previous<n)
        candidates = np.where(valid,weights[previous.clip(0,n-1)]-.085*np.abs(shifts[:,None]),-np.inf)
        best = candidates.argmax(axis=0)
        parents[x] = previous[best,rows]
        weights = candidates[best,rows]+strength[:,x]
    edge = np.empty(m,dtype=np.int32)
    edge[-1] = weights.argmax()
    for x in range(m-1,0,-1):
        edge[x-1] = parents[x,edge[x]]
    return edge


def trace(panel, threshold, vertical, lateral):
    x = np.arange(*COLUMNS)
    outer = blur(panel[:,:,1]+.5*panel[:,:,2],(1,2))[:,x] >= threshold
    assert np.all(outer.any(axis=0))
    top = outer.argmax(axis=0)
    chalk = blur(panel[:,:,1]-.3*panel[:,:,2],(vertical,lateral))
    score = np.gradient(chalk,axis=0)[:,x]
    z = np.arange(len(panel))[:,None]
    valid = (z>=top+19)&(z<top+84)
    scale = np.quantile(score[valid],.98)
    lower = continuous_edge(np.where(valid,score/scale,-np.inf))
    assert np.all(lower>top)
    return np.stack((-lower,-top))


def samples(pixels, z_step, x_step, pitch):
    x = (np.arange(pixels.shape[-1])+.5)*x_step
    starts = np.arange(0,LENGTH_UM,pitch)
    left = np.maximum(starts[:,None],x-x_step/2)
    right = np.minimum(starts[:,None]+pitch,x+x_step/2)
    weights = np.maximum(0,right-left)/pitch
    np.testing.assert_allclose(weights.sum(axis=1),1.,atol=1e-12,rtol=0.)
    return z_step*(pixels@weights.T)


def bands(ground, top, pitch):
    """Compare the same lateral wavelengths of paired height lines."""
    assert ground.shape==top.shape
    window = np.hanning(ground.shape[-1])
    base, surface = [np.fft.rfft(detrend(field)*window,axis=-1) for field in (ground,top)]
    f = np.fft.rfftfreq(ground.shape[-1],d=pitch)
    results = {}
    for name, lo, hi in BANDS:
        mask = (f>0)&(f<=1./lo)&(f>1./hi)
        a,b = base[...,mask],surface[...,mask]
        power = np.square(np.abs(a)).sum()
        results[name] = dict(frequencies=int(mask.sum()),
                             rms_ratio=float(np.linalg.norm(b)/np.sqrt(power)) if power>1e-18 else None,
                             ground_aligned_gain=float(np.real(np.vdot(a,b))/power) if power>1e-18 else None)
    return results


def characterize(ground, top, pitch):
    base, cap = detrend(ground), detrend(top)
    d = top-ground
    return dict(mean_thickness_um=float(d.mean()),min_thickness_um=float(d.min()),
                ground_rms_um=float(base.std()),top_rms_um=float(cap.std()),
                rms_ratio=float(cap.std()/base.std()),
                correlation=float(np.corrcoef(base,cap)[0,1]),
                bands=bands(ground,top,pitch))


def profiles(edges, z_step, x_step):
    result = {}
    for pitch in (25,50):
        lines = [samples(pair,z_step,x_step,pitch) for pair in edges]
        stats = [characterize(*pair,pitch) for pair in lines]
        result[pitch] = dict(**stats[0],ground_um=lines[0][0].tolist(),
                             top_um=lines[0][1].tolist(),detector_variants=stats[1:])
    return result


def supplementary(pdf):
    panel = scan(pdf,15,0,SUPPLEMENT_SHA)
    z_bar = (panel[1020:1105,2347:2358].min(axis=2)>207).any(axis=1)
    x_bar = (panel[1093:1105,2270:2359].min(axis=2)>207).any(axis=0)
    assert z_bar.sum()==x_bar.sum()==67
    pitch = 200./z_bar.sum()
    x = np.arange(725,2000)
    mask = (np.abs(x-1555)>24)&(np.abs(x-1700)>24)
    # Guides follow the printed upper edge through low-contrast sites.
    guide = np.interp(x,(725,800,850,925,1000,1100,1200,1300,1400,1450,1520,1600,1700,1800,1975),
                        (765,770,772,765,763,748,745,751,747,738,751,758,767,773,765))
    z = np.arange(len(panel))[:,None]
    edges = []
    for _,vertical,lateral in DETECTORS:
        crest = blur(panel[:,:,1]+.5*panel[:,:,2],(2,lateral))
        chalk = blur(panel[:,:,1]-.3*panel[:,:,2],(vertical,lateral))
        def find_edge(image, valid):
            slope = np.gradient(image,axis=0)[:,x]
            scaled = slope/np.quantile(slope[valid&mask],.98)
            scaled[:,~mask] = 0.
            out = continuous_edge(np.where(valid,scaled,-np.inf))
            return np.interp(x,x[mask],out[mask])
        top = find_edge(crest,np.abs(z-guide)<14)
        lower = find_edge(chalk,(z>top+13)&(z<top+93))
        edges.append(np.stack((-lower,-top)))
    landmark_depth = (edges[0][1]-edges[0][0])*pitch
    landmarks = {col:dict(published_um=depth,sampled_um=float(landmark_depth[col-x[0]]))
                 for col,depth in ((1555,173),(1700,220))}
    return dict(figure="S12d",raster_sha256=SUPPLEMENT_SHA,pitch_um=profiles(edges,pitch,pitch),
                z_pixel_um=pitch,x_pixel_um=pitch,columns_px=[int(x[0]),int(x[-1])+1],
                interpolated_arrow_columns_px=[1555,1700],arrow_measurements=landmarks)


def plot(results, output):
    import matplotlib.pyplot as plt

    row = results["T1"]["pitch_um"][50]
    ground, painted = (np.array(row[k]) for k in ("ground_um","top_um"))
    x = (np.arange(ground.size)+.5)*.05
    datum = ground.mean()
    fig, ax = plt.subplots(1,2,figsize=(9.4,3.5),layout="constrained",
                           gridspec_kw={"width_ratios":[3,2]})
    ax[0].fill_between(x,ground-datum,painted-datum,color="#a7bcd3",alpha=.4)
    ax[0].plot(x,painted-datum,color="#255875",label="Paint surface")
    ax[0].plot(x,ground-datum,color="#865b3b",label="Chalk interface")
    ax[0].set(xlabel="Distance along section (mm)",ylabel="Height relative to mean chalk level (µm)")
    ax[0].legend(loc="upper left",fontsize=9,frameon=False)
    rows = list(row["bands"].values())
    labels = [band[0] for band in BANDS]
    position = np.arange(len(rows))
    ax[1].barh(position-.16,[b["rms_ratio"] for b in rows],height=.29,color="#8599a5",label="Surface-to-ground amplitude")
    ax[1].barh(position+.16,[b["ground_aligned_gain"] for b in rows],height=.29,
               color="#255875",label="Variation aligned with ground")
    ax[1].axvline(0,color="#3e4548",linewidth=.65)
    ax[1].set(yticks=position,yticklabels=labels,xlabel="Fraction of ground amplitude",xlim=(-.28,1.05))
    ax[1].invert_yaxis()
    ax[1].legend(loc="lower right",fontsize=8,frameon=False)
    fig.suptitle("Smalt oil over prepared linen · Duivenvoorden et al., Figure 9")
    output.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(output,dpi=170)
    plt.close(fig)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--plot",type=Path)
    parser.add_argument("--supplement",type=Path,help="Read the additional line published in Fig. S12d")
    args = parser.parse_args()
    fig = scan(args.pdf,10,1,FIGURE_SHA)
    results = {}
    for name,(x,y) in PANELS.items():
        panel = fig[y:y+328,x:x+984]
        z_step = ruler(panel)
        edges = [trace(panel,*parameters) for parameters in DETECTORS]
        results[name] = dict(z_pixel_um=z_step,x_pixel_um=5*z_step,pitch_um=profiles(edges,z_step,5*z_step))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.pdf.open("rb") as stream:
        signature = file_digest(stream,"sha256").hexdigest()
    report = dict(source=SOURCE,figure="9",extracted_raster_sha256=FIGURE_SHA,pdf_sha256=signature,
                  panel_columns_px=COLUMNS,length_um=LENGTH_UM,detectors=DETECTORS,
                  scope="Published line profiles from a smalt and linseed oil drawdown on glue-chalk ground. "
                        "The lower trace follows the upper edge of the chalk scattering band. "
                        "Figure 9 revisits one nominal line. Figure S12d supplies a separate line in the same model system.",
                  sections=results)
    if args.supplement:
        report["additional_section"] = supplementary(args.supplement)
    save(args.output,report)
    if args.plot:
        plot(results,args.plot)


if __name__=="__main__":
    main()
