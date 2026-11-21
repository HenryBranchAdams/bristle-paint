"""Render identical oil deposits with three optical laws and test them on dried oil drawdowns."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

from flick_body import RECT, regions
from flick_loading import widths
from filmed_lift import DIGEST, SOURCE, color_text, contrast, score
from lift_gesture_replay import receiver_actions
from press_impression import Engine, ROOT, action, geometry, save
from press_reveal import filmed
from relief_displacement import kernel
from engine import NATIVE_ID

sys.path.insert(0, str(ROOT/"outputs/flat-oil-layers/bench"))
from finite_cards import records, cie

OUT = ROOT/"outputs/paint-physics/evidence/flick-optics"
MODES = ("current", "neutral extinction", "two flux")
CPP = """
        scale *= drawdown_gain;
        if (optics_trial) {
            float path=amount*scale*3.9f;
            auto band = [&](float ground,float code) {
                if (optics_trial==1) return blend(code,ground,exp_minus(path));
                auto linear=[](float v) -> double {return v<=.04045 ? v/12.92 : std::pow((v+.055)/1.055,2.4);};
                double r=std::max(1e-9,linear(code)), g=linear(ground);
                double a=(1+r*r)/(2*r), b=(1-r*r)/(2*r);
                double h=b>1e-9 ? std::tanh(b*path)/b : path;
                double out=(g+(1-a*g)*h)/(1+(a-g)*h);
                return float(out<=.0031308 ? 12.92*out : 1.055*std::pow(out,1./2.4)-.055);
            };
            return {band(under.r,color.r),band(under.g,color.g),band(under.b,color.b)};
        }
"""


def linear(x):
    return np.where(x <= .04045, x/12.92, ((x+.055)/1.055)**2.4)


def display(x):
    return np.where(x <= .0031308, 12.92*x, 1.055*np.maximum(0,x)**(1/2.4)-.055)


def coat(mode, ground, opaque, path):
    if mode == "two flux":
        r = np.maximum(1e-9,linear(opaque))
        g = linear(ground)
        a, b = (1+r*r)/(2*r), (1-r*r)/(2*r)
        h = np.divide(
            np.tanh(b*path), b, out=np.broadcast_to(path,np.broadcast(b,path).shape).astype(float).copy(), where=b>1e-9)
        return display((g+(1-a*g)*h)/(1+(a-g)*h))
    if mode == "current":
        density = -np.log((opaque+.02)/1.02)
        path = path*(.20 + .80*((density+.02)/(density.mean()+.02))**2)
    return opaque+(ground-opaque)*np.where(path>=8.,0.,np.exp(-path))


def fit(train, mode):
    # Infer the opaque color and one optical length. Multiple starting values
    # expose poorly identified opaque cases without using the test colors.
    def predict(x, t, ground):
        return coat(mode,ground,x[:3],np.exp(x[3])*t)
    def residual(x):
        return np.concatenate([(predict(x,t,g)-measured)[keep] for t,g,measured,keep in train])
    bounds = np.array([[0.,0.,0.,-8.], [1.,1.,1.,6.]])
    steps = 1e-5*np.eye(4)
    best_x, best_error = None, np.inf
    for start in (-1.,1.,3.):
        x = np.r_[np.clip(train[0][2],.001,.999),start]
        damping = 1e-4
        for _ in range(100):
            r = residual(x)
            err = np.dot(r,r)
            if err < best_error:
                best_x, best_error = x.copy(), err
            if err < 1e-14:
                break
            jac = np.column_stack([(residual(x+s)-residual(x-s))/(2e-5) for s in steps])
            direction = np.linalg.solve(jac.T@jac+damping*np.eye(4), -jac.T@r)
            candidate = np.clip(x+direction,*bounds)
            trial = residual(candidate)
            if np.dot(trial,trial) < err:
                x = candidate
                damping = max(damping/3,1e-12)
            else:
                damping *= 5
                if damping>1e8:
                    break
    return best_x[:3],np.exp(best_x[3]),float(np.sqrt(best_error))


def specimens():
    wave, samples, _ = records()
    weights = cie.daylight(wave)
    rows=[]
    for (name, fraction), pair in sorted(samples.items()):
        if fraction!=1:
            continue
        def rgb(card,field):
            return cie.srgb(pair[card][field] @ weights.T)
        gw,gb = rgb("white","card"),rgb("black","card")
        w,b = rgb("white","paint"),rgb("black","paint")
        # Keep physically measured values in the scoring record. The native
        # renderer can represent only colors inside the display gamut.
        gamut = bool(np.any((np.r_[gw,gb,w,b]<0)|(np.r_[gw,gb,w,b]>1)))
        for j in range(3):
            keep = np.arange(3)==j
            for mode in MODES:
                opaque,rate,error=fit([(1,gw,w,np.ones(3,bool)),(1,gb,b,keep)],mode)
                prediction=coat(mode,gb,opaque,rate)
                rows.append(dict(paint=name,black_channel_used="RGB"[j],mode=mode,
                        out_of_gamut=gamut,opaque=opaque.tolist(),rate=rate,fit_rms_code=255*error/2,
                        black_measured=b.tolist(),black_prediction=prediction.tolist(),
                        held_abs_code=(255*abs(prediction-b)[~keep]).tolist()))
    glaze=json.loads((ROOT/"outputs/flat-oil-layers/evidence/held-glaze.json").read_text())
    photo=glaze["photo"]
    value=lambda key,d: np.asarray(photo[key][str(d)])/255.
    held=[]
    for mode in MODES:
        opaque,rate,error=fit([(d/100,value("nearby_vermilion_srgb",d),value("measured_srgb",d),np.ones(3,bool))
                               for d in (10,100)],mode)
        pred=coat(mode,value("nearby_vermilion_srgb",50),opaque,.5*rate)
        held.append(dict(mode=mode,opaque=opaque.tolist(),optical_length_at_100_um=rate,
                         train_rms_code=255*error/np.sqrt(6),predicted_code=(255*pred).tolist(),
                         measured_code=(255*value("measured_srgb",50)).tolist()))
    return rows,held


def signature(b):
    h=hashlib.sha256()
    for field in ("amount","mobile","bound","tracer","ground_um","free_surface_um"):
        h.update(b.surface(field,RECT))
    h.update(b.hair_states("flat"))
    return h.hexdigest()


def run(video):
    _,_,_,before,physical,paper,paint,observed=filmed(video)
    peak=score(observed)["peak95"]
    masks=regions(observed,peak)
    palette=json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    panels=[]
    trials=[]
    matched=[]
    hook="        auto channel = [&](float ground, float colorant, float absorption) {"
    fixture="""
extern "C" void film_gain(float gain){drawdown_gain=gain;}
extern "C" void switch_optics(int n){optics_trial=n;}
extern "C" float slab_band(float g,float r,float v,float b,float path,int i){
    auto q=optics.coat({g,g,g},pigment({r,v,b}),path/3.9f);
    return i==0 ? q.r : i==1 ? q.g : q.b;
}
"""
    with kernel(fixture,[("struct Tables {","static int optics_trial=0; static float drawdown_gain=1;\nstruct Tables {"),(hook,CPP+hook)]) as lib:
        lib.film_gain.argtypes=[ct.c_float]
        lib.film_gain.restype=None
        lib.switch_optics.argtypes=[ct.c_int]
        lib.switch_optics.restype=None
        lib.slab_band.argtypes=[ct.c_float]*5+[ct.c_int]
        lib.slab_band.restype=ct.c_float
        for i,mode in enumerate(MODES):
            lib.switch_optics(i)
            for color in ([1.,1.,1.],[.83,.42,.25],[.15,.34,.93],[.01,.02,.05]):
                for g in (0.,.48,.98):
                    for path in (0.,.01,1.,25.):
                        expected=coat(mode,np.full(3,g),np.array(color),path)
                        native=[lib.slab_band(g,*color,path,j) for j in range(3)]
                        np.testing.assert_allclose(native,expected,atol=.0001)
        for support in ("prepared","smooth"):
            doc=geometry(palette,support,True)
            doc["brushes"]["flat"]=50
            doc["canvas"]["paper"]=color_text(paper)
            for charge in (.2,.86):
                views=[("Filmed oil",Image.fromarray(physical))]
                frozen = None
                baseline_ledger = None
                def read(mode, gain, prints=False):
                    nonlocal frozen, baseline_ledger
                    lib.switch_optics(mode)
                    lib.film_gain(gain)
                    with Engine(doc) as b:
                        blank=np.frombuffer(b.pixels(RECT)[2],np.uint8).reshape(physical.shape)
                        b.apply(dict(doc["actions"][3],amount=charge,color=color_text(paint),tracer=1))
                        b.apply(action("filmed","moving"))
                        state=signature(b)
                        if frozen is None:
                            frozen=state
                        assert state==frozen
                        rgb=np.frombuffer(b.pixels(RECT)[2],np.uint8).reshape(physical.shape)
                        if prints:
                            ledger=[]
                            for stroke in receiver_actions(doc):
                                b.apply(stroke)
                                ledger.append(b.stats())
                            if baseline_ledger is None:
                                baseline_ledger=ledger
                            assert ledger==baseline_ledger and abs(ledger[-1]["balance_error"])<.001
                        return rgb,contrast(blank,rgb,paint-paper)
                for i,mode in enumerate(MODES):
                    im,response=read(i,1.,True)
                    if i==0:
                        target_contrast=response[masks[0]].mean()
                    metrics=[]
                    for mask in masks:
                        rgb=im[mask].mean(axis=0)
                        target=physical[mask].mean(axis=0)
                        metrics.append(dict(pixels=int(mask.sum()),rgb=rgb.tolist(),observed=target.tolist(),
                                  mean_abs_rgb=float(np.abs(im[mask].astype(float)-physical[mask]).mean()),
                                  visible=int((response[mask]>=.1*peak).sum())))
                    trials.append(dict(support=support,charge=charge,mode=mode,material=frozen,
                              regions=metrics,width_errors=widths(response,observed,peak)))
                    views.append((mode,Image.fromarray(im)))
                    # Replay from bare ground because some color can already be
                    # folded into the backing during the first moving stroke.
                    gain, rgb, sig = 1., im, response
                    low,high=.05,8.
                    for _ in range(15):
                        strength=sig[masks[0]].mean()
                        if abs(strength-target_contrast)<.0002: break
                        if strength<target_contrast: low=gain
                        else: high=gain
                        gain=(low+high)/2
                        rgb,sig=read(i,gain)
                    strength=sig[masks[0]].mean()
                    assert abs(strength-target_contrast)<.001
                    diff=(rgb.astype(float)-physical)[masks[0]]
                    axis=(paint-paper)/np.linalg.norm(paint-paper)
                    perpendicular=diff-(diff@axis)[:,None]*axis
                    matched.append(dict(support=support,charge=charge,mode=mode,gain=gain,
                           target_contrast=target_contrast,contrast=strength,mean_rgb=rgb[masks[0]].mean(axis=0).tolist(),
                           off_axis_rms_code=float(np.sqrt(np.mean(perpendicular**2))),
                           margin_visible=int((sig[masks[2]]>=.1*peak).sum())))
                if support=="prepared":
                    panels.append(views)
    cards,glaze=specimens()
    save(OUT/"optics.json",dict(kernel=NATIVE_ID,source=SOURCE,sha256=DIGEST,trials=trials,equal_contrast=matched,cards=cards,glaze=glaze))
    plate=Image.new("RGB",(4*206,2*256),"#f6f3ec")
    pen=ImageDraw.Draw(plate)
    for row,views in enumerate(panels):
        for col,(title,img) in enumerate(views):
            x,y=col*206+3,row*256+3
            pen.text((x,y),title+(f" / {(.2,.86)[row]:.0%}" if col else ""),fill="black")
            plate.paste(img,(x,y+17))
            plate.paste(img.crop((82,47,172,78)).resize((180,62),Image.Resampling.NEAREST),(x,y+181))
    plate.save(OUT/"Frozen-flick.png")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    run(parser.parse_args().video)
