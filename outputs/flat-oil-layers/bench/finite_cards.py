"""Fit only pure oil drawdowns on measured cards, then predict every eligible held-out tint."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/"paint-physics/bench"))
import backing_probe as optics
import colorimetry as cie

WHITE="Titanium white"
BLUE="Lapis Lazuli from chile"
RED="Red lake"


def records():
    samples={}
    recipes={}
    inputs=sorted((ROOT/"evidence/delft-cards").glob("*.json"))
    for path in inputs:
        data=json.loads(path.read_text())
        wave=np.array(data["wavelength_nm"])
        keep=(wave>=400)&(wave<=700)
        for r in data["rows"]:
            key=r["name"],r["fraction"]
            samples.setdefault(key,{})[r["backing"]]={k:np.array(v)[keep] for k,v in r["bands"].items()}
        for r in data["recipes"]:
            recipes[r["name"]]=dict(kremer=r["kremer_code"],pigment_g=float(r["pigment_g"]),
                                     boiled_linseed_oil_g=float(r["linseed_oil_g"]))
    return wave[keep],samples,recipes


def invert(sample,floor_multiplier):
    b,w=(sample[x] for x in ("black","white"))
    gb,gw=b["card"],w["card"]
    observed=w["paint"]-b["paint"]
    # A contrast smaller than the local paint variation cannot identify attenuation.
    # Fit an explicit finite member of that family; report which bands depend on it.
    scatter=np.hypot(w["paint_scatter"],b["paint_scatter"])
    contrast_floor=floor_multiplier*np.maximum(.001,scatter)
    delta=np.maximum(observed,contrast_floor)
    mid=(w["paint"]+b["paint"])*.5
    rb,rw=mid-delta*.5,mid+delta*.5
    r=(gw*rb-gb*rw)/(gw-gb-gb*gw*delta)
    r=np.clip(r,1e-9,1-1e-9)
    t=np.sqrt(delta*(1-r*gw)*(1-r*gb)/(gw-gb))
    energy_clip=t>1-r
    t=np.minimum(t,1-r)
    a=np.maximum(1.,(1+r*r-t*t)/(2*r))
    beta=np.sqrt((a-1)*(a+1))
    s=np.divide(np.arcsinh(beta*r/t),beta,out=(r/t).copy(),where=beta>0)
    k=(a-1)*s
    assert np.all(np.isfinite(k+s)) and np.min(k)>=0 and np.min(s)>=0
    checked_r,checked_t=optics.layer(k,s,1)
    np.testing.assert_allclose(checked_r,r,atol=1e-8)
    np.testing.assert_allclose(checked_t,t,atol=1e-8)
    return (k,s),dict(censored_bands=int(np.sum(observed<contrast_floor)),energy_constrained_bands=int(energy_clip.sum()),
        bands=len(delta),median_paint_contrast=float(np.median(observed)),median_contrast_floor=float(np.median(contrast_floor)),
        black_and_white_fit_rms=float(np.sqrt(np.mean([(optics.over(r,t,gb)-b["paint"])**2,
                                                       (optics.over(r,t,gw)-w["paint"])**2]))))


def opaque_ks(spectrum):
    r=np.clip(spectrum,1e-8,1.)
    return (1-r)**2/(2*r)


def metrics(pred,observed,weights):
    return dict(rms_reflectance=float(np.sqrt(np.mean((pred-observed)**2))),
        delta_e00=float(cie.delta_e00(cie.lab(observed@weights.T),cie.lab(pred@weights.T))))


def evaluate(wave,samples,paints,relative_density):
    tests=[]; losses={}
    weights=cie.daylight(wave)
    for (name,fraction), sample in sorted(samples.items()):
        if fraction>=1 or name not in paints:
            continue
        # The source gives whole-paint mass fractions. Density of each finished paint is unknown.
        f=(fraction/relative_density)/(fraction/relative_density+1-fraction)
        k,s=[f*a+(1-f)*b for a,b in zip(paints[name],paints[WHITE])]
        r,t=optics.layer(k,s,1.)
        ratio=f*opaque_ks(samples[name,1.]["white"]["paint"])+(1-f)*opaque_ks(samples[WHITE,1.]["white"]["paint"])
        opaque=1/(1+ratio+np.sqrt(ratio*(ratio+2)))
        predictions={}
        for backing in ("white","black"):
            observed=sample[backing]["paint"]
            ordered=optics.over(r,t,sample[backing]["card"])
            linear=f*samples[name,1.][backing]["paint"]+(1-f)*samples[WHITE,1.][backing]["paint"]
            predictions[backing]={}
            for law,spectrum in (("finite",ordered),("opaque_equal_scatter",opaque),("linear_reflectance",linear)):
                predictions[backing][law]=metrics(spectrum,observed,weights)
                losses.setdefault(law,[]).append(predictions[backing][law])
        tests.append(dict(paint=name,mass_fraction=fraction,backings=predictions))
    summary={law:{key:float(np.mean([v[key] for v in rows])) for key in rows[0]} for law,rows in losses.items()}
    return tests,summary


def main():
    wave,samples,recipes=records()
    assert len(samples)==29 and sum(f==1 for _,f in samples)==10
    out=ROOT/"evidence"
    pure={name:sample for (name,f),sample in samples.items() if f==1.}
    fitted={name:invert(sample,1) for name,sample in pure.items()}
    paints={name:p[0] for name,p in fitted.items()}
    tests,summary=evaluate(wave,samples,paints,1.)
    assert len(tests)==17
    sensitivity=[]
    for floor in (.5,1.,2.):
        alternate={name:invert(sample,floor)[0] for name,sample in pure.items()}
        for density in (.5,1.,2.):
            _,score=evaluate(wave,samples,alternate,density)
            sensitivity.append(dict(floor_multiplier=floor,pigment_paint_to_titanium_paint_density=density,**score["finite"]))
    wave31=np.arange(400,701,10)
    sample=lambda spec:np.interp(wave31,wave,spec).tolist()
    palette=dict(format="bristle-finite-paint/1",source="Wiersma et al., Painting Tools dataset",
        license="CC BY-NC-SA 4.0",pigment_preparation="Kremer and other named dry pigments in boiled linseed oil",
        nominal_drawbar_um=200,coefficient_unit="per nominal application of the reference dried drawdown; local thickness unknown",
        wavelengths_nm=wave31.tolist(),observer="CIE 1931 2 degree, D65",
        spectrum_to_linear_srgb=(cie.XYZ_TO_RGB@cie.daylight(wave31)).tolist(),
        backings={shade:sample(np.median([v[shade]["card"] for v in pure.values()],axis=0)) for shade in ("white","black")},
        paints={name:dict(absorption=sample(k),scattering=sample(s),recipe=recipes[name],
                           **fitted[name][1]) for name,(k,s) in paints.items()})
    (out/"delft-finite-paints.json").write_text(json.dumps(palette,indent=2)+"\n")
    repeat=[np.sqrt(np.mean((row["card_first"]-row["card_second"])**2))
            for v in samples.values() for row in v.values()]
    result=dict(wavelength_nm=[float(wave[0]),float(wave[-1])],bands=len(wave),captures=15,raw_paint_regions=58,
        independent_bare_tiles=116,median_rms_between_adjacent_bare_tiles=float(np.median(repeat)),
        max_rms_between_adjacent_bare_tiles=float(max(repeat)),mean_reflectance_range_across_cards={
            shade:[float(min(means)),float(max(means))] for shade in ("white","black")
            for means in [[np.mean(row[shade]["card"]) for row in samples.values()]]},
        calibration={name:p[1] for name,p in fitted.items()},training="unmixed paints only",
        held_out_tints=tests,summary=summary,sensitivity=sensitivity,
        excluded_tints=["Krapplack red 0.33","Krapplack red 0.50"],excluded_reason="no matched pure base paint",
        interpretation="Measured bare-card and dry-paint spectra. The fraction-to-volume conversion, optical thickness per application and censoring regularization are model assumptions.")
    (out/"held-tints.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print("tints",len(tests),"backings per tint",2,summary)


if __name__=="__main__":
    main()
