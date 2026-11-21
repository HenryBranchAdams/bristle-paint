"""Read identical material from three crossing replays and compare two opaque oil mixing laws."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from PIL import Image

from loaded_reference import OUT as SCANS, PAD, PROTOCOL, ROOT, Pair, archive, fitted, save, sha, smudges
from loaded_results import arrays, clean_window
sys.path.insert(0,str(ROOT.parent/"paint-physics/bench"))
import colorimetry as cie
import oil_mixtures as oil


RESULTS = oil.OUT
PAIR = ("CB","CR")


def models():
    palette = json.loads((ROOT/"agent/materials/winton-opaque.json").read_text())
    evaluation = json.loads((RESULTS/"evaluation.json").read_text())
    paints = [palette["paints"][name] for name in PAIR]
    rho = np.array([p["density_g_per_ml"] for p in paints])
    k,s = [np.array([p[field] for p in paints]) for field in ("relative_absorption","relative_scattering")]
    chips = np.array([next(row["measured_chart_srgb"] for row in evaluation["samples"]
                           if row["recipe"]=="100 "+name) for name in PAIR])
    # A dense, independent reference for the public lookup, its endpoints and the bin interiors.
    tag = np.linspace(0,1,32769)
    volumes = np.column_stack([tag,1-tag])
    mass = volumes*rho
    mass /= mass.sum(axis=1)[:,None]
    spectra = oil.predict(mass,k,s)
    xyz = spectra@cie.daylight(oil.WAVE).T
    native = oil.native(chips,volumes)
    codes = np.rint(255*np.clip(cie.srgb(xyz),0,1)).astype("u1")
    before = np.rint(255*native).astype("u1")
    delta = cie.delta_e00(cie.lab(xyz),cie.lab(cie.srgb_to_xyz(native)))
    return rho,codes,before,delta


def box(values, scale):
    h,w = values.shape[:2]
    return values.reshape(h//scale,scale,w//scale,scale,*values.shape[2:]).mean(axis=(1,3),dtype=float)


def paint(cli,doc,dest,crop):
    args = ["python3",str(cli),"measure",str(doc),str(dest),"--crop",*map(str,crop),"--opaque-pair",*PAIR]
    return json.loads(subprocess.run(args,check=True,text=True,capture_output=True).stdout)


def trial(folder, pair, scale, reference, simulations, models):
    rho,calibrated,native,delta = models
    index = pair.index
    name = f"{index:02d}"
    input_doc = json.loads((SCANS/"studies"/f"{name}.json").read_text())
    scaled = smudges.scale_doc(input_doc,scale,True)
    data = (json.dumps(scaled,separators=(",",":"),sort_keys=True)+"\n").encode()
    (folder/"gesture.json").write_bytes(data)
    receipt = json.loads((SCANS/f"after/{scale}x"/f"{name}.json").read_text())
    assert receipt["study_sha256"] == hashlib.sha256(data).hexdigest()
    w,h = pair.size
    crop = [scale*PAD,scale*PAD,scale*w,scale*h]
    output = folder/"material.zip"
    operation = paint(ROOT/"agent/paint.py",folder/"gesture.json",output,crop)
    with zipfile.ZipFile(output) as z:
        meta = json.loads(z.read("metadata.json"))
        assert meta["kernel"]==PROTOCOL["versions"]["after"] and meta["revision_id"]==operation["revision_id"]
        amount,donor = [np.load(io.BytesIO(z.read(field+".npy"))) for field in ("amount","tracer")]
        ordinary,proof = [Image.open(io.BytesIO(z.read(field+".png"))).convert("RGB") for field in ("appearance","opaque_mixture")]
    saved = arrays(SCANS/f"after/{scale}x"/f"{name}.npz")
    sampled = {}
    for key,plane in [("amount",amount),("tracer",donor)]:
        sampled[key] = smudges.sample(box(plane,scale),pair.wake_xy)
        # The previous study stored float32 registered samples on the camera grid.
        np.testing.assert_array_equal(sampled[key].astype("f4"),saved[key])
    covered = amount>0
    fraction = np.clip(np.divide(donor,amount,out=np.zeros_like(donor),where=covered),0,1)
    indices = np.rint((len(native)-1)*fraction.astype(float)).astype(int)
    current_proof = np.asarray(proof)
    assert np.all(current_proof[~covered]==255)
    mismatch = int(abs(current_proof[covered].astype(int)-calibrated[indices[covered]].astype(int)).max())
    assert mismatch<=1
    mass_blue = donor*rho[0]
    mass_total = mass_blue+np.maximum(amount-donor,0)*rho[1]
    mixed = covered & (mass_blue>.05*mass_total) & (mass_blue<.95*mass_total)
    def sample(plane):
        return smudges.sample(box(plane,scale),pair.wake_xy)
    weights = sample(mixed)
    difference = sample(mixed*delta[indices])
    windows = {}
    for label,bounds in [("near",(.125,1)),("far",(1,2))]:
        mask,_ = clean_window(reference,simulations,*bounds,.04)
        total = sample(mass_total)[mask].sum()
        mixed_area = weights[mask].sum()
        windows[label] = dict(tagged_share_of_paint_mass=float(sample(mass_blue)[mask].sum()/total),
                              mixed_area_fraction_of_camera_window=float(weights[mask].mean()),
                              mean_optical_law_delta_e_on_mixed_cells=float(difference[mask].sum()/mixed_area) if mixed_area else None)
    if scale == 2:
        small = ordinary.resize(pair.size,Image.Resampling.BOX)
        previous = Image.open(SCANS/"after/2x"/f"{name}-crossing.png").convert("RGB")
        np.testing.assert_array_equal(small,previous)
        raw_native = np.full_like(current_proof,255)
        raw_native[covered] = native[indices[covered]]
        Image.fromarray(raw_native).resize(pair.size,Image.Resampling.BOX).save(RESULTS/f"{name}-native-opaque.png")
        proof.resize(pair.size,Image.Resampling.BOX).save(RESULTS/f"{name}-calibrated-opaque.png")
        if index==PROTOCOL["first_registration_examples"][0]:
            shutil.copyfile(output,RESULTS/f"{name}-2x.material.zip")
            (RESULTS/f"{name}-2x.study.json").write_bytes(data)
    return dict(index=index,scale=scale,study_sha256=receipt["study_sha256"],bundle_sha256=sha(output),
                max_channel_difference_vs_dense_independent_lookup=mismatch,
                registered_paint_and_tracer_match_archive=True,windows=windows)


def main():
    model = models()
    fit = fitted()
    rows = []
    with archive() as data,tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        for i in PROTOCOL["first_registration_examples"]:
            name = f"{i:02d}"
            pair = Pair(data,i,fit["source_widths"])
            reference = arrays(SCANS/"photographs"/f"{name}.npz")
            simulations = {f"{version}-{scale}":arrays(SCANS/version/f"{scale}x"/f"{name}.npz")
                           for scale in (1,2,4) for version in ("before","after")}
            for s in (1,2,4):
                rows.append(trial(folder,pair,s,reference,simulations,model))
            print(f"Public proof matched the archived fields at three scales for crossing {i}",flush=True)
    save(RESULTS/"registered-crossings.json",dict(pigment_codes=list(PAIR),mixed_mass_fraction_interval=[.05,.95],
         endpoint_source="Winton measured pure paint in both opaque mixing laws",
         material_source="RealBrush paths replayed by the preferred engine. Pigment identities in the original scans are unknown.",
         rows=rows))


if __name__=="__main__":
    main()
