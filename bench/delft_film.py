"""Fit RGB absorption and scattering to pure oil drawdowns and replay a named two-paint passage."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from flick_optics import OUT, ROOT, cie, coat, display, fit, records, save
from finite_cards import WHITE, invert
from backing_probe import layer, over
from finite_film import Material
from regression import cli

CARDS = ROOT/"outputs/flat-oil-layers/evidence/delft-cards"
BLUE = "Lapis Lazuli from chile"
RED = "Red lake"
PINK = "Red lake 33% / titanium white 67%"


def rgb_samples(wave, samples):
    weights = cie.XYZ_TO_RGB @ cie.daylight(wave)
    data = {}
    for path in sorted(CARDS.glob("*.json")):
        card = json.loads(path.read_text())
        bands = np.array(card["wavelength_nm"])
        keep = (bands>=400)&(bands<=700)
        np.testing.assert_array_equal(bands[keep], wave)
        with np.load(path.with_suffix(".npz")) as cubes:
            for region in card["rows"]:
                key = region["name"],region["fraction"]
                side = region["backing"]
                values = samples[key][side]
                pixels = cubes[f"mask{region['label']}_paint"][:,keep] @ weights.T
                lo,hi = np.percentile(pixels,[16,84],axis=0)
                data.setdefault(key,{})[side] = dict(paint=weights@values["paint"],
                        paint_scatter=(hi-lo)/2,card=weights@values["card"])
    return data


def tint(paints, name, fraction):
    return ((1-fraction)*np.array(paints[WHITE])+fraction*np.array(paints[name]))


def evaluate(data, scale):
    paints={n:invert(pair,scale)[0] for (n,f),pair in data.items() if f==1}
    current={}
    mask=np.ones(3,bool)
    for n in paints:
        pair=data[n,1]
        train=[(1.,display(side["card"]),display(side["paint"]),mask) for side in pair.values()]
        current[n]=fit(train,"current")[:2]
    results=[]
    for (name,f),pair in data.items():
        if f==1 or name not in paints:
            continue
        k,s=tint(paints,name,f)
        p1,d1=current[name]
        p0,d0=current[WHITE]
        # Native mixing interpolates its stored density by amount. The
        # effective path scale for each pure paint is interpolated by volume.
        opaque=np.exp(f*np.log((p1+.02)/1.02)+(1-f)*np.log((p0+.02)/1.02))*1.02-.02
        for side,fields in pair.items():
            g,measured=fields["card"],display(fields["paint"])
            predictions={"band_specific":display(over(*layer(k,s,1),g)),
                         "current":coat("current",display(g),opaque,f*d1+(1-f)*d0),
                         "measured_interpolation":display(f*data[name,1][side]["paint"]+
                                                        (1-f)*data[WHITE,1][side]["paint"])}
            expected=cie.lab(cie.srgb_to_xyz(measured))
            rows={}
            for law,p in predictions.items():
                rows[law]=dict(rgb=(255*p).tolist(),de00=float(cie.delta_e00(expected,cie.lab(cie.srgb_to_xyz(p)))))
            results.append(dict(paint=name,fraction=f,side=side,measured=(255*measured).tolist(),predictions=rows))
    assert len(results)==34
    return paints, results


def nearby_tints(data, paints):
    # Freeze the 1/3 tint as a second measured endpoint for each paint.
    # Predict the separate half tint on both of its own local card tiles.
    results=[]
    for (name,fraction),pair in sorted(data.items()):
        if not (.4 <= fraction <= .55) or (name,.33) not in data or name not in paints:
            continue
        neighbor=invert(data[name,.33],1)[0]
        weight=(fraction-.33)/(1-.33)
        arms={"pure paints":tint(paints,name,fraction),
              "one measured tint":(1-weight)*np.array(neighbor)+weight*np.array(paints[name])}
        for side,fields in pair.items():
            rgb=display(fields["paint"])
            expected=cie.lab(cie.srgb_to_xyz(rgb))
            preds={}
            for model,(k,s) in arms.items():
                p=display(over(*layer(k,s,1),fields["card"]))
                preds[model]=dict(rgb=(255*p).tolist(),de00=float(cie.delta_e00(expected,cie.lab(cie.srgb_to_xyz(p)))))
            p=display((1-weight)*data[name,.33][side]["paint"]+weight*data[name,1][side]["paint"])
            preds["measured interpolation"]=dict(rgb=(255*p).tolist(),
                         de00=float(cie.delta_e00(expected,cie.lab(cie.srgb_to_xyz(p)))))
            results.append(dict(paint=name,fraction=fraction,side=side,measured=(255*rgb).tolist(),predictions=preds))
    return results


def swatches(rows):
    names=sorted({r["paint"] for r in rows})
    panel=Image.new("RGB",(748,57+39*len(names)),"#f6f3ec")
    pen=ImageDraw.Draw(panel)
    for col,back in enumerate(("black","white")):
        x=170+col*285
        pen.text((x,4),back.capitalize()+" card / near-half tint",fill="black")
        for i,label in enumerate(("Measured","Pure fit","+ 1/3 tint")):
            pen.text((x+92*i,26),label,fill="black")
        for j,name in enumerate(names):
            y=50+39*j
            row=next(r for r in rows if r["side"]==back and r["paint"]==name)
            if col==0:
                pen.text((5,y+6),name,fill="black")
            for i,rgb in enumerate((row["measured"],row["predictions"]["pure paints"]["rgb"],
                                    row["predictions"]["one measured tint"]["rgb"])):
                code=tuple(np.clip(np.rint(rgb),0,255).astype(int))
                pen.rectangle((x+92*i,y,x+92*i+87,y+28),fill=code)
    panel.save(OUT/"Held-tints.png")


def recipe(paints, app_per_unit):
    pair=[BLUE,PINK]
    entries={}
    for name,(k,s) in zip(pair,[paints[BLUE],paints[PINK]]):
        ratio=k/s
        opaque=1/(1+ratio+np.sqrt(ratio*(ratio+2)))
        entries[name]=dict(load_color="#"+bytes(np.rint(255*display(opaque)).astype("uint8")).hex(),
                           absorption=(k*app_per_unit).tolist(),scattering=(s*app_per_unit).tolist())
    return dict(format="bristle-finite-paint/1",basis="linear-sRGB",coefficient_unit="per native paint depth unit",
        spectrum_to_linear_srgb=np.eye(3).tolist(),backings=dict(white=[1]*3,black=[0]*3),native_pair=pair,
        paints=entries,nominal_applications_per_native_depth_unit=app_per_unit,
        preparation="Delft dried boiled-linseed-oil drawdowns. The 33% red lake tint is fitted directly to its measured premixed swatch.",
        depth_assumption="40 um per native unit divided by the nominal 200 um applicator gap. Local dry thickness unknown.",
        source="https://github.com/rubenwiersma/painting_tools",license="CC BY-NC-SA 4.0")


def main(export):
    wave,samples,_=records()
    data=rgb_samples(wave,samples)
    paints,results=evaluate(data,1)
    def summary(rows):
        return {model:float(np.mean([r["predictions"][model]["de00"] for r in rows]))
                for model in rows[0]["predictions"]}
    sensitivity={str(floor):summary(evaluate(data,floor)[1]) for floor in (.5,2.)}
    neighbors=nearby_tints(data,paints)
    swatches(neighbors)
    paints[PINK]=invert(data[RED,.33],1)[0]
    palette=recipe(paints,.2)
    doc=json.loads((ROOT/"studies/contact-clock-flat.json").read_text())
    for a in doc["actions"]:
        if a["op"]=="load":
            a["color"]=palette["paints"][BLUE if a["tracer"] else PINK]["load_color"]
    palette_path=OUT/"lapis-and-lake.json"
    save(palette_path,palette)
    if export:
        save(export,doc)
    with TemporaryDirectory() as folder:
        folder=Path(folder)
        path=folder/"study.json"
        save(path,doc)
        output=folder/"image.png"
        # Compare the full passage and its two clean receivers in normal CLI renders.
        native=cli("render",path,output)[0]
        with Image.open(output) as f:
            normal=f.convert("RGB")
        reports=[]
        plate=Image.new("RGB",(2*604,2*337),"#f6f3ec")
        pen=ImageDraw.Draw(plate)
        def panel(img,col,row,title):
            x,y=4+604*col,4+337*row
            pen.text((x,y),title,fill="black")
            plate.paste(img,(x,y+19))
        panel(normal,0,0,"Native RGB / same load and gesture")
        for i,multiplier in enumerate((.2,1.,.05)):
            pal=recipe(paints,multiplier)
            if multiplier!=.2:
                pal["depth_assumption"]="Sensitivity setting; no measured conversion."
            trial=folder/"palette.json"
            save(trial,pal)
            receipt=cli("render",path,output,"--film-palette",trial)[0]
            for key in ("brushes","on_paper","balance_error","tracer","last_stroke"):
                assert receipt[key]==native[key]
            img=Image.open(output).convert("RGB")
            panel(img,(i+1)%2,(i+1)//2,f"Measured oil / {multiplier:g} nominal applications per depth unit")
            reports.append(dict(scale=multiplier,pixels=hashlib.sha256(img.tobytes()).hexdigest(),
                                palette_sha256=receipt["film_palette_sha256"]))
            # Verify the public Material renderer also recovers sampled uniform slabs.
            m=Material(pal,*pal["native_pair"])
            for f in (0.,.5,1.):
                k,s=f*np.array(paints[BLUE])+(1-f)*np.array(paints[PINK])
                for g in (.04,.48,.83):
                    np.testing.assert_allclose(m.coat([g]*3,f,1/multiplier),over(*layer(k,s,1.),np.full(3,g)),atol=1e-11)
        plate.save(OUT/"Measured-oil.png")
        carry=[]
        previous=0
        for revision in (5,6,7):
            state=cli("render",path,output,"--at",revision,"--film-palette",palette_path)[0]
            held=state["tracer"]["on_brushes"]["flat"]
            if revision>5:
                received=state["tracer"]["last_deposited"]-state["tracer"]["last_picked_up"]
                assert received>0 and abs(held+received-previous)<.001
                carry.append(received)
            previous=held
    save(OUT/"held-tints.json",dict(summary=summary(results),nearby=neighbors,nearby_summary=summary(neighbors),floor_sensitivity=sensitivity,results=results,
            film_views=reports,receiver_donor_volumes=carry,final_inventory=native["brushes"],
            native_image_sha256=native["image_sha256"]))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-study",type=Path)
    main(parser.parse_args().export_study)
