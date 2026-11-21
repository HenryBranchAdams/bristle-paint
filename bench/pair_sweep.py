"""Measure displaced volume and pile shape under translating, overlapping bristle tips."""
import ctypes as ct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from relief_displacement import kernel
from wet_tile import NATIVE_ID, ROOT, save

OUT = ROOT / "outputs/paint-physics/evidence/pair-sweep"
GEOMETRIES = ("single","duplicate","overlap","separate","hold")
FILMS = ("wet","wet and fed","dry and fed")
ORDERS = ("after","before","split")
STEPS = (12,24,48,96,192,384,768)


def run(lib,geometry,film,steps,order):
    fields=np.zeros((5,48,64))
    log=np.zeros(4*steps+1)
    lib.pair_sweep(GEOMETRIES.index(geometry),FILMS.index(film),steps,ORDERS.index(order),fields,log)
    start,donor_start,end,donor_end,supplied=fields
    change=end-start-supplied
    donor_change=donor_end-donor_start
    volume=log[-1]
    assert abs(volume-supplied.sum())<1e-8
    assert max(abs(change.sum()),abs(donor_change.sum()))<.001
    if geometry=="hold":
        np.testing.assert_allclose(change,0,atol=1e-6)
    positive=np.maximum(0,change)
    y,x=np.indices(end.shape)+.5
    cx=18 if geometry=="hold" else 42
    axial=0 if geometry in ("single","duplicate") else 1.2
    side={"single":0,"duplicate":0,"separate":3.6}.get(geometry,.9)
    front=x>=cx+axial+2.5
    flanks=(abs(y-24)>=side+2.5)&~front
    steps_log=log[:-1].reshape(-1,4)
    result=dict(geometry=geometry,film=film,order=order,steps=steps,
                summed_closing=steps_log[:,0].sum(),mean_shared_area_px2=steps_log[:,1].mean(),
                expelled=steps_log[:,2].sum(),expelled_donor=steps_log[:,3].sum(),
                front_pile=positive[front].sum(),side_pile=positive[flanks].sum(),
                positive_change=positive.sum(),peak_change=positive.max(),
                supplied=volume,material_error=change.sum(),donor_error=donor_change.sum())
    return result,change,steps_log


def continuum(geometry):
    # Positive variation of the upper envelope of the two parabolic
    # penetration profiles on each scanline, integrated across the sweep.
    if geometry in ("single","duplicate"):
        return 24*4*2.5*.25/3
    if geometry=="hold": return 0.
    side = 3.6 if geometry=="separate" else .9
    dy = 1/4096
    y=np.arange(-7+dy/2,7,dy)
    # x coordinate where the two equal-radius paraboloids meet.
    cross=-side*y/1.2
    def height(x,center_x,center_y):
        return .25*np.maximum(0,1-((x-center_x)**2+(y-center_y)**2)/2.5**2)
    rise=height(np.minimum(-1.2,cross),-1.2,-side)
    rise+=height(np.maximum(1.2,cross),1.2,side)-height(cross,1.2,side)
    return 24*dy*rise.sum()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    rows=[]
    closure=[]
    selected={}
    histories={}
    maps={}
    ptr=np.ctypeslib.ndpointer(np.float64,flags="C_CONTIGUOUS")
    with kernel(Path(__file__).with_suffix(".cpp").read_text()) as lib:
        lib.pair_sweep.argtypes=[ct.c_int]*4+[ptr,ptr]
        lib.pair_sweep.restype=None
        lib.swept_closure.argtypes=[ct.c_int]*3
        lib.swept_closure.restype=ct.c_double
        for geometry in GEOMETRIES:
            exact=continuum(geometry)
            for scale in (1,2,4):
                value=lib.swept_closure(GEOMETRIES.index(geometry),scale,192*scale)
                closure.append(dict(geometry=geometry,scale=scale,steps=192*scale,
                                    raster_closing=value,continuum_closing=exact))
            films=FILMS if geometry in ("overlap","hold") else ("wet",)
            for film in films:
                for order in (ORDERS if film!="wet" else ("after",)):
                    series=[]
                    for count in STEPS:
                        row,field,history=run(lib,geometry,film,count,order)
                        series.append((row,field))
                        if geometry=="overlap" and order=="after":
                            maps[f"{film} {count}"]=field
                            histories[f"{film} {count}"]=history
                        if geometry=="single": selected[count]=field
                        if geometry=="duplicate": np.testing.assert_array_equal(selected[count],field)
                    reference=series[-1][1]
                    for row,field in series:
                        row["difference_from_finest_volume"]=np.abs(field-reference).sum()/2
                        rows.append(row)
    save(OUT/"sweeps.json",dict(kernel=NATIVE_ID,cell_pitch_um=50,unit_height_um=40,
         geometric_reference=closure,history_columns=["positive_depth_change","shared_area","expelled","expelled_tag"],rows=rows))
    np.savez_compressed(OUT/"sweep-fields.npz",**maps,**{"steps "+k:v for k,v in histories.items()})
    sheet=Image.new("RGB",(3*204,3*122+24),"#faf8f4")
    pen=ImageDraw.Draw(sheet)
    for i,film in enumerate(FILMS):
        for j,n in enumerate((12,48,768)):
            field=maps[f"{film} {n}"][12:36,10:52]
            strength=np.clip(abs(field)/.18,0,1)[:,:,None]
            color=np.where(field[:,:,None]>0,np.array([179,74,22]),np.array([31,94,152]))
            rgb=(249*(1-strength)+color*strength).astype(np.uint8)
            left,top=204*j+4,122*i+3
            pen.text((left,top),f"{film}, {n} steps",fill="black")
            sheet.paste(Image.fromarray(rgb).resize((168,96),Image.Resampling.NEAREST),(left,top+16))
    pen.text((4,3*122),"Orange: accumulated paint     Blue: removed paint     Same scale throughout",fill="black")
    sheet.save(OUT/"Displaced-film.png")


if __name__=="__main__":
    main()
