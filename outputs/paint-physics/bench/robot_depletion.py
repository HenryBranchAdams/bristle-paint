"""Compare a finite native charge to the four physically photographed robot stripes in Figure 11."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image

from score_profile import store
from trial_prediction import Engine, NATIVE_ID

HERE=Path(__file__).resolve().parent
OUT=HERE.parent/"evidence/flat-brush-trials"


def profile(rows,y_start,y_stop):
    edges=np.rint(np.linspace(y_start,y_stop,21)).astype(int)
    return np.array([rows[a:b].mean() for a,b in zip(edges,edges[1:])])


def normalize(series):
    level=series[0,:2].mean()
    if level<=0:
        raise ValueError("the first printed passage needs a positive entry contrast")
    return series/level


def paper_tracks(ink,registration,limits,span,offset=0,inset=0):
    blank=np.mean([ink[:,c-5:c+6].mean(axis=1) for c in registration["blank_x_px"]],axis=0)
    result=[]
    for i,c in enumerate(registration["centers_x_px"]):
        center=c+offset
        tone=ink[:,center-span:center+span+1].mean(axis=1)-blank
        bins=profile(tone,limits[0]+inset,limits[1]-inset)
        result.append(bins if i%2==0 else bins[::-1])
    return normalize(np.array(result))


def proxy(protocol, *, study_settings=None, relative=True, tip_fraction=None, coat_fraction=None):
    settings=protocol["native_proxy"]
    motion=protocol["observed_motion"]
    centers=[52+i*motion["width_mm"] for i in range(4)]
    y0,y1=28,28+motion["travel_mm"]
    duration=1000*motion["travel_mm"]/motion["speed_mm_s"]
    actions=[dict(op="load",brush="flat",color="#202020",amount=settings["initial_load"])]
    if tip_fraction is not None:
        actions[0]["tip_fraction"]=tip_fraction
    if coat_fraction is not None:
        actions[0]["coat_fraction"]=coat_fraction
    for i,c in enumerate(centers):
        ya,yb=(y0,y1) if i%2==0 else (y1,y0)
        actions.append(dict(op="stroke",brush="flat",points=[
            [0,c,ya,settings["pressure"],settings["yaw_degrees"]],
            [duration,c,yb,settings["pressure"],settings["yaw_degrees"]]]))
    study=dict(format="bristle-paint/1",canvas=dict(width=296,height=810,paper="#ffffff",support="paper"),
               footprint="cell_integral",seed=settings["seed"],open_seconds=settings["open_seconds"],
               brushes={"flat":motion["width_mm"]},actions=actions)
    if study_settings:
        study.update(study_settings)
    masses=[]
    with Engine(study) as e:
        def luma():
            w,h,rgb=e.pixels()
            return np.frombuffer(rgb,np.uint8).reshape(h,w,3)@np.array([.2126,.7152,.0722])/255
        bare=luma()
        for a in actions:
            e.apply(a)
            masses.append(e.stats()["brushes"]["flat"]["load"])
        dark=bare-luma()
    bins=[]
    for i,c in enumerate(centers):
        centers_x=np.arange(dark.shape[1])+.5
        band=abs(centers_x-c)<settings["half_width_mm"]
        row=profile(dark[:,band].mean(axis=1),y0,y1)
        bins.append(row if i%2==0 else row[::-1])
    values = np.asarray(bins)
    return study,(normalize(values) if relative else values),[v/masses[0] for v in masses]


def run(pdf):
    protocol=json.loads((HERE/"robot-depletion-protocol.json").read_text())
    if hashlib.sha256(pdf.read_bytes()).hexdigest()!=protocol["pdf_sha256"]:
        raise ValueError("supply the identified Figure 11 PDF")
    with tempfile.TemporaryDirectory() as tmp:
        prefix=Path(tmp)/"page"
        subprocess.run(["pdfimages","-f","5","-l","5","-png",str(pdf),str(prefix)],check=True)
        with Image.open(prefix.with_name("page-000.png")) as im:
            if list(im.size)!=protocol["page_pixels"] or im.mode!="1":
                raise ValueError("the printed page raster changed")
            ink=1-np.asarray(im.convert("L"),dtype=np.float32)/255
    study,native,brush_remaining=proxy(protocol)
    OUT.mkdir(parents=True,exist_ok=True)
    store(OUT/"robot-proxy-stroke.json",study)
    results={}
    csv_rows=[]
    for label,reg in protocol["source_lanes"].items():
        recorded=paper_tracks(ink,reg,protocol["top_bottom_y_px"],protocol["half_width_px"])
        s=protocol["sensitivity"]
        variants=np.array([paper_tracks(ink,reg,protocol["top_bottom_y_px"],h,offset,inset)
            for h in s["half_widths_px"] for offset in s["center_offsets_px"] for inset in s["symmetric_endpoint_insets_px"]])
        lane_means=variants.mean(axis=2)
        native_errors=np.abs(recorded-native).mean(axis=1)
        repeated_errors=np.abs(recorded-recorded[:1]).mean(axis=1)
        for lane in range(4):
            for j in range(20):
                csv_rows.append([label,lane+1,j/20,(j+1)/20,float(recorded[lane,j]),float(variants[:,lane,j].min()),
                                 float(variants[:,lane,j].max()),float(native[lane,j])])
        results[label]=dict(observed_lane_means=recorded.mean(axis=1).tolist(),
                            observed_first_tenth_of_each_lane=recorded[:,:2].mean(axis=1).tolist(),
                            registration_range_of_lane_means=np.stack((lane_means.min(axis=0),lane_means.max(axis=0)),axis=1).tolist(),
                            native_profile_mae=native_errors.tolist(),repeating_observed_first_profile_mae=repeated_errors.tolist(),
                            later_three_lanes_mae=dict(native=float(native_errors[1:].mean()),repeat_first=float(repeated_errors[1:].mean())))
    with (OUT/"robot-lane-profiles.csv").open("w",newline="") as file:
        writer=csv.writer(file)
        writer.writerow(["head","lane","from_fraction","to_fraction","printed_contrast","registration_min","registration_max","native_contrast"])
        writer.writerows(csv_rows)
    result=dict(native_kernel=NATIVE_ID,source_pdf_sha256=protocol["pdf_sha256"],native_lane_means=native.mean(axis=1).tolist(),
                native_first_tenth_of_each_lane=native[:,:2].mean(axis=1).tolist(),
                native_brush_remaining_fraction_after_load_and_four_strokes=brush_remaining,heads=results,
                evidence="Printed single-coat optical contrast with one entry normalization. Twenty bins per lane, two real brush heads, 27 registration variations per head. Native mass fractions are simulations.")
    store(OUT/"robot-depletion.json",result)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdf",type=Path)
    run(p.parse_args().pdf)
