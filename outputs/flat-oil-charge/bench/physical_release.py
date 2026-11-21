"""Score the published flat-brush balance table and the two serial water discharge graphs."""
import argparse
import copy
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "evidence"
sys.path.insert(0, str(HERE.parent / "agent"))
from engine import Engine, NATIVE_ID


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def flat_table(protocol):
    with (HERE / "grobert-flat-brushes.csv").open() as stream:
        measured = {r["brush"]: {k: (v if k in ("brush", "filament") else float(v))
                                 for k, v in r.items()} for r in csv.DictReader(stream)}
    rows = []
    for first, second in protocol["pairs"]:
        dev, held = measured[first], measured[second]
        area_ratio = (held["width_mm"] * held["thickness_mm"]) / (dev["width_mm"] * dev["thickness_mm"])
        charge = dev["pickup_g"] * area_ratio
        frac = dev["four_cycle_release_g"] / dev["pickup_g"]
        rows.append(dict(development=first, held=second, same_filament=dev["filament"] == held["filament"],
                         measured_charge_g=held["pickup_g"], predicted_charge_g=charge,
                         fixed_charge_g=dev["pickup_g"],
                         envelope_charge_g=charge * held["bristle_length_mm"] / dev["bristle_length_mm"],
                         measured_release_g=held["four_cycle_release_g"], predicted_release_g=frac * charge,
                         release_given_measured_charge_g=frac * held["pickup_g"],
                         measured_remaining_g=held["pickup_g"]-held["four_cycle_release_g"]))
    comparisons = {"predicted_charge_g":"measured_charge_g", "fixed_charge_g":"measured_charge_g",
                   "envelope_charge_g":"measured_charge_g", "predicted_release_g":"measured_release_g",
                   "release_given_measured_charge_g":"measured_release_g"}
    errors = {k:float(np.mean([abs(r[k]-r[actual]) for r in rows])) for k,actual in comparisons.items()}
    return dict(rows=rows, three_held_heads_mae_g=errors), measured


def retrace(held, widths, pressure, spec, *, study_settings=None, tip_fraction=None, coat_fraction=None):
    width = held["width_mm"]
    pitch = spec["mm_per_unit"]
    travel = width * widths
    left, right = width / pitch, (width + travel) / pitch
    middle = width / pitch
    density = spec["density_mg_per_mm3"]
    start_mg = 1000 * held["pickup_g"]
    study = dict(format="bristle-paint/1", seed=spec["seed"], open_seconds=spec["open_seconds"],
                 canvas=dict(width=round(right+left), height=round(2*middle), paper="#ffffff"),
                 brushes=dict(flat=width / pitch), footprint="cell_integral",
                 charge_calibration=dict(mm_per_unit=pitch, paint_unit_um=spec["paint_unit_um"],
                        base_density_mg_per_mm3=density, capacity_mm3=dict(flat=start_mg/density)),
                 actions=[dict(op="load", color="#314d87", mass_mg=start_mg)])
    if study_settings:
        study.update(study_settings)
    if tip_fraction is not None:
        study["actions"][0]["tip_fraction"]=tip_fraction
    if coat_fraction is not None:
        study["actions"][0]["coat_fraction"]=coat_fraction
    on_brush, on_paper, errors = [], [], []
    for i in range(spec["directional_traversals"]):
        x0,x1 = (right,left) if i%2 else (left,right)
        study["actions"].append(dict(op="stroke", brush="flat", points=[
            [0,x0,middle,pressure,90],[1000*travel/spec["speed_mm_per_s"],x1,middle,pressure,90]]))
    with Engine(study) as e:
        for action in study["actions"]:
            e.apply(action)
            mass = e.weigh()
            on_brush.append(mass["brushes"]["flat"]["total_mg"]/1000)
            on_paper.append(mass["on_canvas"]["total_mg"]/1000)
            errors.append(abs(mass["balance_error"]["total_mg"]))
    assert abs(on_brush[0]*1000-start_mg) < .003 and max(errors) < .04
    return study, dict(held=held["brush"], pressure=pressure, travel_mm=travel,
                       brush_g_after_load_and_each_pass=on_brush, canvas_g_after_load_and_each_pass=on_paper,
                       peak_abs_balance_error_mg=max(errors), observed_four_cycle_release_g=held["four_cycle_release_g"])


def legacy_retrace(study,spec):
    previous=HERE.parents[1]/"flat-oil-layers/agent/paint.py"
    doc=copy.deepcopy(study)
    del doc["charge_calibration"]
    load=doc["actions"][0]
    del load["mass_mg"]
    load["amount"]=1
    grams_per_unit=spec["mm_per_unit"]**2 * spec["paint_unit_um"] * spec["density_mg_per_mm3"] / 1e6
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        write(folder/"old.json",doc)
        r=subprocess.run([sys.executable,str(previous),"render",str(folder/"old.json"),str(folder/"old.png")],
                         capture_output=True,text=True,check=True)
        state=json.loads(r.stdout)
    return dict(pressure=doc["actions"][1]["points"][0][3],
                travel_mm=abs(doc["actions"][1]["points"][1][1]-doc["actions"][1]["points"][0][1])*spec["mm_per_unit"],
                previously_assumed_full_charge_g=state["supplied"]*grams_per_unit,
                previous_canvas_g=state["on_paper"]*grams_per_unit,previous_image_sha256=state["image_sha256"])


def water_curves(protocol, delta_path, weight_path):
    for path, key in ((delta_path,"delta_image_sha256"),(weight_path,"weight_image_sha256")):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=protocol[key]:
            raise ValueError(f"expected original author figure for {key}")
    a=np.array(Image.open(delta_path).convert("RGB")).astype(int)
    blue=(a[:,:,2]-a[:,:,0]>80) & (a[:,:,0]<160) & (a[:,:,2]>200)
    weight=np.array(Image.open(weight_path).convert("L"))
    k=protocol["development_intervals_per_brush"]
    curves, all_rows={}, []
    for name, top, bottom, y100, y10, xmax, count, y0, yend, dy_per_g in (
        ("Cotman synthetic",25,363,138,251,20,16,95.5,231,820),
        ("Artists' Water Colour sable",425,760,537,649,30,26,411.5,556.5,246)):
        ys,xs=np.where(blue[top:bottom,56:])
        cols=np.unique(xs)
        groups=np.split(cols,np.flatnonzero(np.diff(cols)>1)+1)
        if len(groups)!=count:
            raise ValueError("the plotted symbol count changed")
        px=np.array([xs[np.isin(xs,group)].mean()+56 for group in groups])
        py=np.array([ys[np.isin(xs,group)].mean()+top for group in groups])
        intervals=np.rint((px-55)*xmax/382).astype(int)
        np.testing.assert_array_equal(intervals,np.arange(1,count+1))
        unrounded=100*10**((y100-py)/(y10-y100))
        mg=np.rint(unrounded)
        slope,intercept=np.polyfit(intervals[:k],np.log(mg[:k]),1)
        predicted=np.exp(intercept+slope*intervals)
        const=np.exp(np.mean(np.log(mg[:k])))
        # Independently registered black crosses in the absolute-weight plot.
        x0=round(60+354/xmax)
        xend=round(60+354*(count+1)/xmax)
        for x,y in ((x0,y0),(xend,yend)):
            assert (weight[round(y)-2:round(y)+3,x-2:x+3]<80).sum()>=5
        cumulative_from_absolute=1000*(yend-y0)/dy_per_g
        pixel_band=1000*4/dy_per_g  # ±2 px on either absolute-weight endpoint.
        assert abs(cumulative_from_absolute-mg.sum())<pixel_band+count*.5
        held=mg[k:]
        curves[name]=dict(first_absolute_weight_count=1,last_absolute_weight_count=count+1,
                          measured_intervals=count,development_intervals=k,measured_later_loss_mg=held.sum(),
                          exponential_later_loss_mg=predicted[k:].sum(),constant_later_loss_mg=const*len(held),
                          exponential_later_mae_mg=float(np.mean(abs(predicted[k:]-held))),
                          constant_later_mae_mg=float(np.mean(abs(const-held))),
                          exponential_mass_retention_per_interval=float(np.exp(slope)),
                          sum_of_deltas_mg=mg.sum(), independent_absolute_weight_change_mg=cumulative_from_absolute,
                          registration_band_for_absolute_difference_mg=pixel_band,
                          absolute_weight_endpoints_xy_px=[[x0,y0],[xend,yend]])
        all_rows.extend(dict(brush=name,interval=int(i),role="development" if i<=k else "held",
                             figure_x_px=float(x),figure_y_px=float(y),digitized_mg=float(raw),released_mg=int(m),
                             exponential_mg=float(p)) for i,x,y,raw,m,p in zip(intervals,px,py,unrounded,mg,predicted))
    with (OUT/"water-per-stroke.csv").open("w",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=all_rows[0])
        writer.writeheader()
        writer.writerows(all_rows)
    return curves


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--delta-plot",type=Path)
    p.add_argument("--weight-plot",type=Path)
    p.add_argument("--flat",action="store_true")
    args=p.parse_args()
    spec=json.loads((HERE/"release-protocol.json").read_text())
    if args.flat:
        comparison, heads=flat_table(spec["flat"])
        native=spec["flat"]["native_sensitivity"]
        runs,old_runs=[],[]
        for head in spec["flat"]["held"]:
            for widths in native["travel_in_brush_widths"]:
                for pressure in native["pressure"]:
                    study, result=retrace(heads[head],widths,pressure,native)
                    runs.append(result)
                    if head==spec["flat"]["held"][0]:
                        # All three large heads have identical geometry in the previous width-only brush.
                        old_runs.append(legacy_retrace(study,native))
                    if head=="E" and widths==3 and pressure==.5:
                        write(OUT/"flat-E-eight-traversals.json",study)
        write(OUT/"flat-emulsion.json",dict(kernel=NATIVE_ID,component_prediction=comparison,previous_flat_oil_layers=old_runs,
                                            native_sensitivity=runs,evidence=spec["flat"]["native_interpretation"]))
    if args.delta_plot or args.weight_plot:
        if not args.delta_plot or not args.weight_plot:
            p.error("supply both original mass plots")
        write(OUT/"water-discharge.json",water_curves(spec["water"],args.delta_plot,args.weight_plot))


if __name__=="__main__":
    main()
