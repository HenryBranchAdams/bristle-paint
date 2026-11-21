"""Compare visible cross-stroke patterns in both complete brush-oil scan groups."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from accepted_feed import OUT, coat
from matched_receiver import experiment, smudges
from wet_tile import Engine, NATIVE_ID, save


def measure(im,mesh,mask=None):
    # Sample one original pixel per station along the supplied spine. Compare
    # cross sections spaced 1/12 of its length in the middle 20–75 percent.
    spine=mesh[:,1]
    distance=np.r_[0,np.cumsum(np.linalg.norm(np.diff(spine,axis=0),axis=1))]
    stations=np.arange(np.ceil(.2*distance[-1]),np.floor(.75*distance[-1])+1)
    length=float(distance[-1])

    edges=np.stack([np.stack([np.interp(stations,distance,v) for v in edge.T],axis=1)
                    for edge in mesh.transpose(1,0,2)])
    direction=edges[2]-edges[0]
    width=np.linalg.norm(direction,axis=1)
    median_width=float(np.median(width))
    direction/=np.maximum(width[:,None],1e-9)
    half=max(1,round(.175*median_width))
    # Tangent changes across half a width, averaged over image annotation noise.
    chord=max(1,min(len(stations)-1,round(median_width*.5)))
    v=edges[1,chord:]-edges[1,:-chord]
    angles=np.unwrap(np.arctan2(v[:,1],v[:,0]))
    turn_spread=float(np.degrees(np.ptp(np.quantile(angles,[.1,.9]))))
    rows=[]
    for offset in (-.1,0.,.1):
        lateral=np.arange(-half,half+1)+offset*median_width
        coords=np.rint(edges[1][None,:,:]+direction[None,:,:]*lateral[:,None,None]).astype(int)
        valid=((coords[:,:,0]>=0)&(coords[:,:,0]<im.shape[1])&
               (coords[:,:,1]>=0)&(coords[:,:,1]<im.shape[0])).all(axis=0)
        # A fixed luminance projection preserves native spatial detail across colors.
        values=im[coords[:,:,1].clip(0,im.shape[0]-1),coords[:,:,0].clip(0,im.shape[1]-1)]@[.2126,.7152,.0722]
        std=values.std(axis=0)
        centered=values-values.mean(axis=0)
        norms=np.linalg.norm(centered,axis=0)
        inside=np.ones_like(values,dtype=bool) if mask is None else mask[
            coords[:,:,1].clip(0,im.shape[0]-1),coords[:,:,0].clip(0,im.shape[1]-1)]
        for unit,lag in (("length/12",max(1,round(length/12))),("width/3",max(1,round(median_width/3)))):
            if lag>=len(stations):
                continue
            good=valid[:-lag]&valid[lag:]&(std[:-lag]>1e-8)&(std[lag:]>1e-8)
            correlations=np.divide((centered[:,:-lag]*centered[:,lag:]).sum(axis=0),norms[:-lag]*norms[lag:],
                                   out=np.zeros(len(stations)-lag),where=good)
            contrast=good&(std[:-lag]>=2)&(std[lag:]>=2)
            interior=inside.all(axis=0)
            strict=contrast&interior[:-lag]&interior[lag:]
            rows.append(dict(offset_widths=offset,separation=unit,lag_px=lag,sampled_pairs=int(good.sum()),
                             contrast_pairs=int(contrast.sum()),interior_pairs=int(strict.sum()),
                             correlation=float(correlations[good].mean()) if good.any() else None,
                             above_two_codes=float(correlations[contrast].mean()) if contrast.any() else None,
                             interior_contrast=float(correlations[strict].mean()) if strict.any() else None))
    return dict(image_wh=[im.shape[1],im.shape[0]],path_length_px=length,width_px=median_width,
                body_tangent_spread_deg=turn_spread,rows=rows)


def detail_and_smoothed(im,mesh,mask=None):
    native=measure(im,mesh,mask)
    radius=.025*native["width_px"]
    filtered=Image.fromarray(im).filter(ImageFilter.GaussianBlur(radius))
    smooth=measure(np.asarray(filtered),mesh,mask)
    native.update(smoothed_radius_px=radius,smoothed_rows=smooth["rows"])
    return native


def main(archive):
    smudges.ARCHIVE=archive
    scans=[]
    plate=Image.new("RGB",(660,290),"white")
    draw=ImageDraw.Draw(plate)
    with experiment.archive() as z:
        for series,count in (("oil0",38),("oil2",18)):
            group=f"Dataset/shape/{series}/{series}"
            for mark in range(count):
                image=smudges.read_image(z,f"{group}_stroke{mark:02}.png","RGB")
                with z.open(f"{group}_stroke{mark:02}.txt") as f:
                    mesh=np.loadtxt(f,skiprows=1).reshape(-1,6,2)[:,3:]*image.size
                mask=np.asarray(smudges.read_image(z,f"{group}_stroke{mark:02}_tightmask.png","L"))<128
                scans.append(dict(series=series,mark=mark,**detail_and_smoothed(np.asarray(image),mesh,mask)))
                if mark in (0,count//2,count-1):
                    x=220*(0 if mark==0 else 1 if mark==count//2 else 2)
                    y=145*(series=="oil2")
                    marked=image.copy()
                    overlay=ImageDraw.Draw(marked)
                    for rib in mesh[::max(1,len(mesh)//16)]:
                        delta=.175*(rib[2]-rib[0])
                        overlay.line([tuple(rib[1]-delta),tuple(rib[1]+delta)],fill="#05aa65",width=2)
                    marked.thumbnail((218,120))
                    draw.text((x+3,y+2),f"{series} / {mark}",fill="black")
                    plate.paste(marked,(x,y+17))
    OUT.mkdir(exist_ok=True,parents=True)
    plate.save(OUT/"Scan-registration.png")
    simulations=[]
    for support in ("smooth","prepared"):
        doc,_=coat.study(.86,support)
        load,one,two=doc["actions"][:3]
        with Engine(doc) as brush:
            brush.apply(dict(load,amount=.2))
            target=coat.stocks(brush).sum()
        for case,peak in (("loaded",.58),("wiped",.2)):
            with Engine(doc) as brush:
                brush.apply(load)
                if case=="wiped":
                    coat.wipe_across(brush,"Even",target)
                for n,a in enumerate((one,two)):
                    brush.apply(dict(a,points=[[t,x,y,p*peak/.58,ang] for t,x,y,p,ang in a["points"]]))
                    rgb=coat.image_at(brush,(0,n*100,300,100))
                    mesh=np.array([[[x,20],[x,50],[x,80]] for x in [28,268]],float)
                    simulations.append(dict(support=support,case=case,pull=n+1,**detail_and_smoothed(rgb,mesh)))
    save(OUT/"oil-scans.json",dict(kernel=NATIVE_ID,archive_sha256=smudges.EXPECTED_ARCHIVE,
        projection="sRGB-code luminance",scans=scans,simulations=simulations))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    main(parser.parse_args().archive)
