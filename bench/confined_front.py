"""A finite-volume reference for a saturated oil puddle between parallel plates."""
import ctypes

import numpy as np
from PIL import Image,ImageDraw

from relief_displacement import OUT, kernel
from rework_trials import save


def neighbors(p):
    total=np.zeros_like(p)
    total[1:]+=p[:-1]
    total[:-1]+=p[1:]
    total[:,1:]+=p[:,:-1]
    total[:,:-1]+=p[:,1:]
    return total


def press(height,blue,capacity):
    # Pressure is the integrated outward flux potential. A column can keep
    # receiving liquid until its gap is full. Only full columns develop pressure.
    if np.isfinite(capacity[[0,-1],:]).any() or np.isfinite(capacity[:,[0,-1]]).any():
        raise ValueError("the platen needs an open margin on all four sides")
    pressure=np.zeros_like(height)
    rhs=height-capacity
    y,x=np.indices(height.shape)
    phases=[np.isfinite(capacity)&((x+y)%2==k) for k in (0,1)]
    for sweep in range(4000):
        for mask in phases:
            candidate=.25*(rhs[mask]+neighbors(pressure)[mask])
            pressure[mask]=np.maximum(0.,pressure[mask]+1.6*(candidate-pressure[mask]))
        if sweep%8==0:
            residual=pressure-np.maximum(0.,.25*(rhs+neighbors(pressure)))
            if np.max(abs(residual))<1e-11:
                break
    else:
        raise RuntimeError("confined pressure solve did not converge")
    # In descending pressure order, all incoming paint is available before the
    # outflows leave a cell. The two tracers are assumed mixed through depth.
    wet=height.copy()
    donor=blue.copy()
    active=np.flatnonzero(pressure)
    for idx in active[np.argsort(-pressure.ravel()[active])]:
        j,i=np.unravel_index(idx,pressure.shape)
        frac=donor[j,i]/wet[j,i]
        for dj,di in ((-1,0),(1,0),(0,-1),(0,1)):
            k,l=j+dj,i+di
            # The finite platen sits strictly inside the canvas.
            flow=max(0.,pressure[j,i]-pressure[k,l])
            wet[j,i]-=flow
            wet[k,l]+=flow
            donor[j,i]-=flow*frac
            donor[k,l]+=flow*frac
    assert wet.min()>=-1e-9 and donor.min()>=-1e-9 and np.max(donor-wet)<1e-8
    assert np.max(wet-capacity)<1e-8
    assert abs(wet.sum()-height.sum())<1e-8 and abs(donor.sum()-blue.sum())<1e-8
    return wet,donor,sweep+1


def trial(scale,steps):
    n=32*scale
    y,x=(np.indices((n,n))+.5-n*.5)/scale
    radial=np.hypot(x,y)
    wet=np.zeros_like(x)
    for j in range(8):
        for i in range(8):
            wet+=.5/64*(np.hypot(x+((i+.5)/8-.5)/scale,y+((j+.5)/8-.5)/scale)<3)
    tag=wet*(x<0)
    initial=wet.sum()
    blue=tag.sum()
    radius=np.sqrt(initial/(scale**2*np.pi*.4))
    under=(abs(x)<8)&(abs(y)<8)
    sweeps=[]
    for step in range(1,steps+1):
        gap=np.where(under,.5-.1*step/steps,np.inf)
        wet,tag,num=press(wet,tag,gap)
        sweeps.append(num)
    order=np.argsort(radial.ravel())
    index=np.searchsorted(np.cumsum(wet.ravel()[order]),.99*initial)
    return dict(scale=scale,steps=steps,max_sweeps=max(sweeps),expected_front_radius=radius,
                expected_radius_99=radius*np.sqrt(.99),radius_99=radial.ravel()[order[index]],
                mass_beyond_front=float(wet[radial>radius+np.sqrt(.5)/scale].sum()/initial),
                outside_plate_fraction=float(wet[~under].sum()/initial),
                volume_error=float((wet.sum()-initial)/scale**2),
                blue_error=float((tag.sum()-blue)/scale**2)),wet


def plate(stock,wet):
    size=384
    sheet=Image.new("RGB",(2*size+34,size+70),"white")
    pen=ImageDraw.Draw(sheet)
    pen.text((8,6),"Same finite charge pressed from 20 to 16 micrometers  |  plan view, color shows wet depth",fill="black")
    for i,(label,data) in enumerate((("Current brush pressure solver",stock),("Gap-limited reference solver",wet))):
        x=8+i*(size+16)
        pen.text((x,28),label,fill="black")
        opacity=np.clip(data/.4,0,1)**.45
        rgb=np.array([251,249,241])[None,None,:]*(1-opacity[:,:,None])+np.array([24,58,139])*opacity[:,:,None]
        img=Image.fromarray(rgb.astype(np.uint8)).resize((size,size),Image.Resampling.NEAREST)
        sheet.paste(img,(x,48))
        span=size/32
        pen.rectangle((x+8*span,48+8*span,x+24*span,48+24*span),outline="#71847c")
        radius=np.sqrt(stock.sum()/16/(np.pi*.4))*span
        pen.ellipse((x+size/2-radius,48+size/2-radius,x+size/2+radius,48+size/2+radius),outline="#cf8032")
    pen.text((8,size+51),"Gray square: platen edge. Orange circle: final wet radius from volume and gap.",fill="black")
    sheet.save(OUT/"Confined-front.png")


def main():
    rows=[]
    for scale in (1,2,4):
        for steps in (1,8,32):
            result,wet=trial(scale,steps)
            assert result["outside_plate_fraction"]==0
            assert abs(result["radius_99"]-result["expected_radius_99"])<1/scale
            rows.append(result)
    with kernel() as lib:
        lib.trial_route(0)
        raw=(ctypes.c_double*8)()
        native=np.zeros_like(wet)
        lib.trial_puddle(4,32,raw,native.ctypes.data_as(ctypes.POINTER(ctypes.c_double)))
        assert abs(native.sum()/16-raw[0])<1e-5
    OUT.mkdir(exist_ok=True,parents=True)
    save(OUT/"gap-projection.json",rows)
    plate(native,wet)


if __name__=="__main__":
    main()
