"""Predict red and blue from the measured green change in three filmed oil flicks."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from flick_optics import MODES, OUT, coat, linear, save
from filmed_lift import CROP, DIGEST, frame


def main(video):
    assert hashlib.sha256(video.read_bytes()).hexdigest()==DIGEST
    first=frame(video,5.4)
    color=np.median(first[40:61,114:138],axis=(0,1))
    path=np.r_[0.,np.geomspace(.0005,30,2048)]
    rows=[]
    scales=np.ones(3)
    for mark,crop,pre,post in [(1,CROP,3.5,5.4),(2,(270,664,150,168),9.,10.6),
                               (3,(326,664,182,186),10.6,11.9)]:
        before=frame(video,pre,crop).astype(float)
        after=frame(video,post,crop).astype(float)
        bg=np.s_[:,:35] if mark==1 else np.s_[:16,:]
        ground=np.median(before[bg],axis=(0,1))
        shift=np.median((after-before)[bg],axis=(0,1))
        after-=shift
        # Exclude existing marks plus their immediate fringe. Select sites
        # solely on starting background and green, the conditioning channel.
        prior=np.linalg.norm(before-ground,axis=2)>.15*np.linalg.norm(color-ground)
        blocked=np.asarray(Image.fromarray(np.uint8(prior)*255).filter(ImageFilter.MaxFilter(5)))!=0
        change=after-before
        fraction=change[:,:,1]/(color[1]-ground[1])
        if mark==1:
            # Green indexes the position along the color path. Fit red and
            # blue separately on this first mark, weighting green bins equally.
            reference=255*coat("two flux",ground/255,color/255,path[:,None])-ground
            for band in (0,2):
                lo,hi=-4.,4.
                for refine in range(3):
                    logs=np.linspace(lo,hi,41)
                    losses=[]
                    for log in logs:
                        predicted=np.interp(path*np.exp(log),path,reference[:,band])
                        errors=[]
                        for idx in range(2,8):
                            active=(~blocked)&(fraction>=idx/10)&(fraction<(idx+1)/10)
                            est=np.interp(change[:,:,1][active],reference[:,1],predicted)
                            errors.append(np.abs(est-change[:,:,band][active]).mean())
                        losses.append(np.mean(errors))
                    best=np.argmin(losses)
                    lo,hi=logs[max(0,best-1)],logs[min(len(logs)-1,best+1)]
                scales[band]=np.exp(logs[best])
            # Green has no measured depth. Anchor its half-change on gray
            # to the active renderer at the starter's optical scale of two.
            target=.5*(color-ground)[1]
            native=255*coat("current",ground/255,color/255,path[:,None])-ground
            ratio=np.interp(target,reference[:,1],path)/np.interp(target,native[:,1],path)
            scatter=2*3.9*ratio*scales
            opaque=linear(color/255)
            absorb=scatter*(1-opaque)**2/(2*opaque)
            paint=dict(load_color="#"+bytes(color.astype("uint8")).hex(),absorption=absorb.tolist(),
                       scattering=scatter.tolist())
            names=["flick paint (tagged)","flick paint"]
            save(OUT/"flick-pink.json",dict(format="bristle-finite-paint/1",basis="linear-sRGB",
                 coefficient_unit="per native paint depth unit",spectrum_to_linear_srgb=np.eye(3).tolist(),
                 native_pair=names,paints={n:paint for n in names},backings=dict(white=[1]*3,black=[0]*3),
                 source="First filmed flick; relative red/blue fitted conditional on green, thickness scale assumed."))
        for i in range(2,8):
            used=(~blocked)&(fraction>=i/10)&(fraction<(i+1)/10)
            if used.sum()<8: continue
            for law in (*MODES,"fitted two flux"):
                if law=="fitted two flux":
                    curve=255*coat("two flux",ground/255,color/255,path[:,None]*scales)-ground
                else:
                    curve=255*coat(law,ground/255,color/255,path[:,None])-ground
                # Green sets the optical depth. Compare the other two
                # channels without estimating thickness from either one.
                assert (np.diff(curve[:,1])>=-1e-8).all()
                predicted=np.column_stack([np.interp(change[:,:,1][used],curve[:,1],curve[:,j]) for j in (0,2)])
                actual=change[used][:,[0,2]]
                rows.append(dict(mark=mark,bin_low=i/10,sites=int(used.sum()),mode=law,
                    signed_rb=(predicted-actual).mean(axis=0).tolist(),mae_rb=np.abs(predicted-actual).mean(axis=0).tolist(),
                    reference_ground=ground.tolist(),paper_shift=shift.tolist()))
    save(OUT/"filmed-color-path.json",dict(color=color.tolist(),relative_scattering=scales.tolist(),sha256=DIGEST,rows=rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    main(p.parse_args().video)
