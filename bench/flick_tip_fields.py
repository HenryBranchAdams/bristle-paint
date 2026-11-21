"""Separate row-wise delivery and hair footprint for a light and heavily charged flat."""
import argparse
import json
from pathlib import Path

import numpy as np

from filmed_paths import movie, observe, setup
from flick_groove_direction import directions, region_interior
from flick_sections import OUT
from flick_registration import FOURTH, OUT as REGISTERED
from lift_gesture_replay import receiver_actions
from live_squeeze import EVENT
from pressed_flank import path
from prepared_ground import geometry
from support_handoff import check_ledger
from wet_tile import Engine, NATIVE_ID, save


def trace(doc, stroke, charge, crop, mask, physical=None, finish_contact=None):
    x,y,w,h=crop
    with Engine(doc) as brush:
        if physical is not None:
            expected = physical[4]
            rect = (0,0,expected.shape[1],expected.shape[0])
            def rgb():
                return np.frombuffer(brush.pixels(rect)[2],np.uint8).reshape(*expected.shape,3).astype(float)
            bare = rgb()
        brush.apply(dict(doc["actions"][3],amount=charge,color="#dfc2b3",tracer=1))
        chunks=[]
        brush.apply(stroke,transfer_sink=lambda block:chunks.append(bytes(block)))
        events=np.frombuffer(b"".join(chunks),dtype=EVENT)
        tips=events[(events["kind"]==1)&(events["y"]>=y)&(events["y"]<y+h)]
        field=np.zeros((h,brush.stats()["brushes"]["flat"]["hairs"],brush.width))
        np.add.at(field,(tips["y"]-y,tips["first_hair"],tips["x"]),tips["volume"])
        error=check_ledger(brush)[1]
        stats=brush.stats()
        appearance = {}
        if physical is not None:
            axis,valid,peak = physical[3],physical[5],physical[6]
            signal = (rgb()-bare)@axis/(axis@axis)
            appearance = dict(whole_rms=float(np.sqrt(np.mean((signal[valid]-expected[valid])**2))),
                              body=float(signal[valid&(expected>=.6*peak)].mean()),tail=physical[7](signal)["tail"])
        if finish_contact is not None:
            finish_contact()
        prints=[]
        for receiver in receiver_actions(doc):
            before=brush.canvas_amount()
            brush.apply(receiver)
            prints.append(brush.canvas_amount()-before)
            error=max(error,check_ledger(brush)[1])
        mass=field.sum(axis=-1)
        span=np.arange(brush.width)
        mean=np.divide(field@span,mass,out=np.zeros_like(mass),where=mass>0)
        variance=np.maximum(0,np.divide(field@(span**2),mass,out=np.zeros_like(mass),where=mass>0)-mean**2)
        middle=mask.any(axis=1)
        width=np.sqrt(np.sum(mass[middle]*variance[middle])/mass[middle].sum())
        image=field.sum(axis=1)[:,x:x+w]
        return field,dict(charge=charge,held=stats["brushes"]["flat"]["load"],prints=prints,error=error,
                          tip_width_rms_px=float(width),**appearance,tip_gradients=directions(image,mask,.75))


def exchanges(fields, crop, mask):
    x,_,w,_=crop
    amounts={k:f.sum(axis=2) for k,f in fields.items()}
    common=(amounts["light"]>0)&(amounts["heavy"]>0)
    shares={}
    shapes={}
    covered={}
    for name,field in fields.items():
        mass=amounts[name]
        joint=mass*common
        total=joint.sum(axis=1,keepdims=True)
        shares[name]=np.divide(joint,total,out=np.zeros_like(joint),where=total>0)
        shapes[name]=np.divide(field,mass[:,:,None],out=np.zeros_like(field),where=mass[:,:,None]>0)
        actual=field.sum(axis=1)[:,x:x+w]
        paired=(field*common[:,:,None]).sum(axis=1)[:,x:x+w]
        covered[name]=float(paired[mask].sum()/actual[mask].sum())
    # Hold the longitudinal mass profile at the heavy value for all four fields.
    row_volume=(amounts["heavy"]*common).sum(axis=1)
    views=[]
    for distribution,fraction in shares.items():
        for footprint,shape in shapes.items():
            mass=fraction*row_volume[:,None]
            rebuilt=(mass[:,:,None]*shape).sum(axis=1)
            np.testing.assert_allclose(rebuilt.sum(axis=1),row_volume,rtol=1e-12,atol=1e-12)
            if distribution==footprint=="heavy":
                np.testing.assert_allclose(rebuilt,(fields["heavy"]*common[:,:,None]).sum(axis=1),atol=1e-12)
            views.append(dict(shares=distribution,footprint=footprint,
                              gradients=directions(rebuilt[:,x:x+w],mask,.75)))
    return dict(fraction_of_local_volume_retained=covered,views=views)


def main(video):
    mark=json.loads((REGISTERED/"comparison.json").read_text())["marks"][-1]
    transects=json.loads((OUT/"sections.json").read_text())["windows_y_x0_x1"]
    _,_,phys=observe(video,movie(video),4,FOURTH)
    x,y,w,h,_,_,mask=region_interior(np.array(transects),phys[5])
    rows=[]
    for support in ("prepared","smooth"):
        doc=geometry(dict(setup(mark["paper"]),wet_tip_shape="exterior_fraction"),support,True)
        stroke,_,_=path(doc,mark,"late")
        fields={}
        sweep=[]
        for charge in (.2,.32,.50,.68,.86):
            field,details=trace(doc,stroke,charge,(x,y,w,h),mask)
            sweep.append(details)
            if charge==.2:
                fields["light"]=field
            if charge==.86:
                fields["heavy"]=field
        rows.append(dict(support=support,sweep=sweep,exchange=exchanges(fields,(x,y,w,h),mask)))
    save(OUT/"dose-sections.json",dict(kernel=NATIVE_ID,width_definition="RMS horizontal distance from the individual tip centroid on each row, weighted by direct deposit",rows=rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    main(parser.parse_args().video)
