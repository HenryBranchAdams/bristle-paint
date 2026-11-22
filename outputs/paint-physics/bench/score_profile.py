"""Compare a registered wet-height prediction with a line scan at its actual acquisition times."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import tempfile
import zipfile

import numpy as np
from capture_pair import measure, write_pair


def compare(capture, prediction):
    with zipfile.ZipFile(capture) as archive:
        reference=json.loads(archive.read("relief.json"))
        samples=list(csv.DictReader(io.StringIO(archive.read("profiles.csv").decode())))
        with archive.open("height_um.npy") as source:
            shape=np.load(source,allow_pickle=False).shape
    time=np.asarray(prediction["model_time_s"],dtype=float)
    fields=np.asarray(prediction["paint_height_um"],dtype=float)
    if time.ndim!=1 or len(time)==0 or not np.isfinite(time).all() or (np.diff(time)<=0).any() or time[0]<0:
        raise ValueError("model times must increase strictly from a nonnegative value")
    if fields.shape!=(len(time),*shape):
        raise ValueError("model and capture must share a registered painted raster")
    if str(prediction["sample_id"].item())!=reference["identity"]["sample_id"]:
        raise ValueError("the registered prediction identifies a different specimen")
    predicted_origin=str(prediction["time_origin"].item()) if "time_origin" in prediction else None
    measured_origin=reference.get("time_origin")
    if predicted_origin and measured_origin and predicted_origin!=measured_origin:
        raise ValueError("different release clocks must be aligned before scoring")
    pitch=np.asarray(prediction["pitch_xy_mm"])
    if pitch.shape!=(2,) or not np.allclose(pitch,reference["painted_pitch_xy_mm"],rtol=1e-9,atol=0):
        raise ValueError("model and capture need matching pixel pitches")
    counts=dict(point=0,window=0,untimed=0,outside_model_time=0,missing_model_height=0)
    result=[]
    errors,interval_errors=[],[]
    for row in samples:
        y=int(row["row"])
        gx=float(row["x_mm"])/pitch[0]
        x=round(gx)
        if not 0<=x<shape[1] or not 0<=y<shape[0] or abs(gx-x)>1e-6:
            raise ValueError("sample falls outside the registered grid")
        record=dict(row=y,x_mm=float(row["x_mm"]),measured_um=float(row["height_um"]))
        result.append(record)
        sample_t=row.get("sample_elapsed_s")
        if sample_t:
            start=end=float(sample_t)
        elif row.get("line_start_s") and row.get("line_end_s"):
            start,end=float(row["line_start_s"]),float(row["line_end_s"])
        elif row.get("line_elapsed_s"):
            start=end=float(row["line_elapsed_s"])
        else:
            record["timing"]="untimed"
            counts["untimed"]+=1
            continue
        record.update(start_s=start,end_s=end)
        if start<time[0] or end>time[-1]:
            record["timing"]="outside_model_time"
            counts["outside_model_time"]+=1
            continue
        # Endpoints and all interior knots exactly bound the piecewise-linear history.
        probes=np.r_[start,time[(time>start)&(time<end)],end]
        model=np.interp(probes,time,fields[:,y,x])
        if not np.isfinite(model).all():
            record["timing"]="missing_model_height"
            counts["missing_model_height"]+=1
            continue
        low,high=float(model.min()),float(model.max())
        kind="point" if start==end else "window"
        record.update(timing=kind,model_low_um=low,model_high_um=high)
        counts[kind]+=1
        found=record["measured_um"]
        if kind=="point":
            error=low-found
            errors.append(error)
            record["prediction_minus_measured_um"]=error
        else:
            gap=max(0.,low-found,found-high)
            interval_errors.append(gap)
            record["distance_outside_window_um"]=gap
    return dict(sample_id=reference["identity"]["sample_id"],counts=counts,
                point_rmse_um=float(np.sqrt(np.mean(np.square(errors)))) if errors else None,
                window_mae_outside_um=float(np.mean(interval_errors)) if interval_errors else None,
                model_times_s=time.tolist(),capture_time_origin=measured_origin,prediction_time_origin=predicted_origin),result


def verify():
    y,x=np.indices((13,65))
    painted_rows=np.zeros_like(x,dtype=bool)
    painted_rows[3:11,3:62]=True
    times=np.array([8.,14.,20.,26.])
    amplitudes=np.array([14.,9.,5.,2.])
    pattern=np.cos(2*np.pi*x/64)
    fields=np.array([(50+a*pattern)*painted_rows for a in amplitudes])
    direction=dict(start=8,end=26,sweep="uniform_x_increasing")
    windows={"4":direction,"5":dict(direction,sweep="uniform_x_decreasing"),"6":dict(start=8,end=26),
             "7":dict(start=17,end=17),"10":dict(start=48,end=60)}
    truth=np.full_like(x,17.,dtype=float)
    for j,d in ((4,1),(5,-1),(6,1)):
        truth[j]=17 + d*(x[j]/64-.5)*18
    painted=(50+np.interp(truth,times,amplitudes)*pattern)*painted_rows
    p=np.array([[0,0],[64,0],[64,12],[0,12]],dtype=float)
    arrays=dict(ground_um=np.zeros_like(painted),painted_um=painted,coupon=painted_rows,
                stationary_reference=~painted_rows,painted_fiducials_xy=p,ground_fiducials_xy=p)
    meta=dict(sample_id="manufactured-fast-ripple",brush_id="synthetic",paint_lot="synthetic",support_id="flat",
              phase="release",elapsed_since_release_s=17.,painted_pitch_xy_mm=[.05,.05],
              sections=list(range(4,11)),section_times_s={"4":17.,"5":17.,"6":17.,"9":17.},section_windows_s=windows,
              time_origin="end_of_stroke")
    pack=dict(sample_id=np.array(meta["sample_id"]),pitch_xy_mm=np.array([.05,.05]),model_time_s=times,paint_height_um=fields,
              time_origin=np.array("end_of_stroke"))
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)/"test.zip"
        summary,h,valid=measure(arrays,meta)
        write_pair(target,summary,h,valid,meta)
        timed,records=compare(target,pack)
        assert timed["counts"]==dict(point=236,window=59,untimed=59,outside_model_time=59,missing_model_height=0)
        assert timed["point_rmse_um"]<1e-12 and timed["window_mae_outside_um"]<1e-12
        first=[r for r in records if r["row"]==4][0];reverse=[r for r in records if r["row"]==5][0]
        assert first["start_s"]==8+18*3/64 and reverse["start_s"]==26-18*3/64
        bad_window=dict(windows,**{"4":dict(start=21,end=28)})
        original=target.read_bytes()
        try: write_pair(target,summary,h,valid,dict(meta,section_windows_s=bad_window))
        except ValueError: assert target.read_bytes()==original
        else: raise AssertionError("time outside line window was accepted")
        for stale in (dict(pack,sample_id=np.array("different-coupon")),dict(pack,time_origin=np.array("start_of_stroke"))):
            try: compare(target,stale)
            except ValueError: pass
            else: raise AssertionError("different specimen or timing reference was accepted")
        missing=fields.copy()
        missing[:,4,4]=np.nan
        assert compare(target,dict(pack,paint_height_um=missing))[0]["counts"]["missing_model_height"]==1
        # Compare exactly the same two directional lines under the common-midpoint assumption.
        midpoint=dict(meta,sections=[4,5],section_times_s={"4":17.,"5":17.},section_windows_s={})
        write_pair(target,summary,h,valid,midpoint)
        wrong,_=compare(target,pack)
        assert wrong["point_rmse_um"]>1.
    return dict(evidence="manufactured 18-second sweeps over the same relaxing ripple",with_timing=timed,
                midpoint_on_two_sweeps_rmse_um=wrong["point_rmse_um"],mismatched_specimen_rejected=True,
                partial_field_counted=True,inconsistent_window_preserves_existing_output=True)


def store(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        scratch=Path(temp)/"score.json"
        scratch.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")
        os.replace(scratch,path)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    control=sub.add_parser("verify")
    control.add_argument("output",type=Path)
    score=sub.add_parser("compare")
    for name in ("registered_capture","prediction","output"):
        score.add_argument(name,type=Path)
    args=parser.parse_args()
    if args.command=="verify":
        store(args.output,verify())
    else:
        with np.load(args.prediction,allow_pickle=False) as prediction:
            summary,rows=compare(args.registered_capture,prediction)
        store(args.output,dict(summary=summary,samples=rows))
