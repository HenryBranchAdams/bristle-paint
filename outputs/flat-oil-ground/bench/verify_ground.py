"""Independent numerical controls and a portable journal round trip for a measured substrate."""
import argparse
import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

import numpy as np

from pack_ground import ROOT, attach
from engine import Engine, NATIVE_ID
sys.path.insert(0, str(ROOT.parent/"paint-physics/bench"))
from verify import cli


def transfer_weights(source, dest):
    # Integrate two independent unit-interval partitions.
    src = np.linspace(0.,1.,source+1)
    target = np.linspace(0.,1.,dest+1)
    return np.maximum(0.,np.minimum(target[1:,None],src[None,1:])-
                      np.maximum(target[:-1,None],src[None,:-1])) * dest


def control_document(z, datum=0):
    base=dict(format="bristle-paint/1",canvas=dict(width=27,height=18),seed=700,
              brushes={"flat":8},actions=[
                  {"op":"load","brush":"flat","color":"#2440b5","amount":.31,"tracer":1},
                  {"op":"stroke","brush":"flat","points":[[0,2,8,0,90],[50,6,8,.26,90],[205,23,9,.18,60],[250,25,9,0,50]]}],
              leveling={"capillary_rate":.002,"yield_threshold":.02})
    return attach(base,z,"metrology control",(.2*27/z.shape[1],.2*18/z.shape[0]),.2,datum,500.,40.)


def raster_controls():
    y,x=np.mgrid[:7,:11]
    z=(80*((x+2*y)%4)-90+3*x-2*y).astype("<f4")
    expected=transfer_weights(7,18) @ z @ transfer_weights(11,27).T
    doc=control_document(z)
    other=control_document(z+2048,2048)
    with Engine(doc) as e, Engine(other) as shifted:
        observed=np.asarray(e.surface("ground_um")).reshape(18,27)
        error=float(abs(observed-expected).max())
        assert error<1e-5 and abs(observed.mean(dtype=float)-z.mean(dtype=float))<1e-5
        for a in doc["actions"]:
            e.apply(a)
            shifted.apply(a)
        assert e.pixels()==shifted.pixels() and e.stats()==shifted.stats()
        for name in ("ground_um","firm_surface_um","free_surface_um","amount","mobile","tracer"):
            assert e.surface(name)==shifted.surface(name)
        free=np.asarray(e.surface("free_surface_um"))
        ground=np.asarray(e.surface("ground_um"))
        paint=np.asarray(e.surface("amount"))
        assert abs(free-ground-40*paint).max()<.00003
    return dict(max_area_average_error_um=error, source_mean_um=float(z.mean(dtype=float)),
                native_mean_um=float(observed.mean(dtype=float)), change_of_vertical_datum_exact=True),doc


def native_controls(tmp):
    exe=tmp/"controls"
    subprocess.run([shutil.which("c++") or "c++","-std=c++17","-O2",str(ROOT/"bench/ground_math.cpp"),"-o",str(exe)],check=True)
    result=json.loads(subprocess.check_output([str(exe)],text=True))
    assert result["flat_free_surface"]["max_interface_change"]==result["arrested"]["max_interface_change"]==0
    moving=result["uniform_thickness"]
    assert moving["final_rms"]<moving["initial_rms"] and moving["minimum_paint"]>0
    assert max(abs(moving[v]) for v in ("volume_error","donor_error"))<1e-9
    for case in ("bare_valley","lifted_above_liquid"):
        assert sum(result[case].values())==0
    liquid, set_paint=result["liquid_in_valley"],result["set_coat_in_valley"]
    assert liquid["picked_donor"]>0 and liquid["maximum_immersed"]>0 and liquid["maximum_firm"]==0
    assert set_paint["picked_donor"]==set_paint["maximum_immersed"]==0 and set_paint["maximum_firm"]>0
    return result


def journal_controls(tmp, doc):
    def call(*args, **kwargs):
        return cli(ROOT/"agent",*args,**kwargs)
    source=tmp/"stroke.json"
    source.write_text(json.dumps(doc))
    packed=tmp/"packed.json"
    input_plane=tmp/"control.npy"
    g=doc["canvas"]["ground_map"]
    z=np.frombuffer(base64.b64decode(g["height_um_f32le"]),dtype="<f4").reshape(g["height"],g["width"])
    np.save(input_plane,z)
    original=deepcopy(doc)
    del original["canvas"]["ground_map"]
    original_path=tmp/"bare.json"
    original_path.write_text(json.dumps(original))
    subprocess.run([sys.executable,str(ROOT/"bench/pack_ground.py"),str(original_path),str(input_plane),str(packed),
                    "--sample-id",g["sample_id"],"--pitch-mm",*map(str,g["pitch_mm"]),
                    "--mm-per-unit",".2","--datum-um","0","--full-indent-um","500","--paint-unit-um","40"],check=True)
    persisted=json.loads(packed.read_text())
    assert persisted==doc
    # The packed study alone must survive moving or removing the external raster.
    input_plane.rename(tmp/"unrelated-filename.npy")
    direct=tmp/"direct.png"
    expected=tmp/"expected.zip"
    call("render",packed,direct)
    # Use exactly the serialized numeric types for hash comparison.
    call("measure",packed,expected)
    db=tmp/"journal.sqlite"
    response=call("serve",db,"--study",packed,messages=[dict(op="observe"),dict(op="measure")])
    assert Path(response[-2]["image"]).read_bytes()==direct.read_bytes()
    assert Path(response[-1]["measurement"]).read_bytes()==expected.read_bytes()
    fork=tmp/"fork.sqlite"
    call("fork",db,1,fork)
    call("serve",fork,messages=[dict(persisted["actions"][1],id="cross")])
    exported=tmp/"export.json"
    call("export",fork,exported)
    actual=tmp/"actual.zip"
    call("measure",exported,actual)
    assert expected.read_bytes()==actual.read_bytes()
    target=tmp/"contact.zip"
    call("measure",packed,target,"--trace-ms",12)
    with zipfile.ZipFile(target) as archive:
        header=archive.read("contact.csv").splitlines()[0].decode().split(",")
        assert header[-1]=="immersed_only_tips"
        assert all(n+".npy" in archive.namelist() for n in ("ground_um","firm_surface_um","free_surface_um"))
    trace=tmp/"events.zip"
    call("trace",packed,trace,"--sample-ms",10)
    with zipfile.ZipFile(trace) as archive:
        meta=json.loads(archive.read("metadata.json"))
        assert "3" in meta["contact_states"] and meta["events"]>0
    old=expected.read_bytes()
    for key,value in (("pitch_mm",[.1,.1]),("full_indent_um",0),("height_um_f32le","@@")):
        invalid=deepcopy(doc)
        invalid["canvas"]["ground_map"][key]=value
        source.write_text(json.dumps(invalid))
        call("measure",source,expected,success=False)
        assert expected.read_bytes()==old
    invalid=deepcopy(doc)
    invalid["canvas"]["ground_map"]["height_um_f32le"]=base64.b64encode(np.full(z.shape,np.nan,dtype="<f4").tobytes()).decode()
    source.write_text(json.dumps(invalid)); call("measure",source,expected,success=False)
    assert expected.read_bytes()==old
    return dict(self_contained_export=True, journal_fork_restart_image_and_material_exact=True,
                mapped_contact_columns=header, transfer_events=meta["events"], malformed_inputs_preserved_bundle=4,
                measurement_sha256=hashlib.sha256(old).hexdigest())


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    out=parser.parse_args().output
    with tempfile.TemporaryDirectory() as directory:
        tmp=Path(directory)
        raster, document=raster_controls()
        result=dict(kernel=NATIVE_ID, native=native_controls(tmp), sampling=raster, public=journal_controls(tmp,document))
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
