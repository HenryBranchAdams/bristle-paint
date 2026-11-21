"""Exercise named-paint measurement through the CLI, live journal, fork and existing swatch replays."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from PIL import Image

from loaded_reference import OUT as SCANS, PAD, ROOT, optical_blue, save, sha

RESULTS = ROOT.parent/"paint-physics/evidence/weighed-oil-mixtures"
sys.path.insert(0,str(ROOT/"agent"))
sys.path.insert(0,str(ROOT.parent/"paint-physics/bench"))
import colorimetry as cie
import oil_mixture


def command(*args,stdin=None,check=True):
    return subprocess.run(["python3",str(ROOT/"agent/paint.py"),*map(str,args)],input=stdin,text=True,
                          capture_output=True,check=check)


def messages(session,study,requests):
    result = command("serve",session,"--study",study,stdin="".join(json.dumps(item)+"\n" for item in requests))
    hello,*responses = [json.loads(line) for line in result.stdout.splitlines()]
    assert hello["ok"] and len(responses)==len(requests)
    return responses


def published_blue_scores():
    rows = {r["recipe"]:r for r in json.loads((RESULTS/"evaluation.json").read_text())["samples"]}
    def measured(name):
        return np.array(rows[name]["measured_chart_srgb"],float)
    r,b = measured("100 CR"),measured("100 CB")
    out = []
    for key,mass in [("74 CR 26 CB",.26),("26.3 CR 73.7 CB",.737)]:
        out.append(dict(blue_weighed_mass_fraction=mass,
                        blue_camera_score_white_reference=float(optical_blue(measured(key),np.full(3,255.),r,b)),
                        blue_camera_score_measured_titanium_white_reference=float(optical_blue(measured(key),measured("100 TW"),r,b))))
    return out


def check_palette():
    palette,_ = oil_mixture.calibration()
    paints = palette["paints"]
    xyz = cie.daylight(palette["wavelength_nm"])
    share = np.linspace(0,1,4*oil_mixture.STEPS+1)
    index = np.rint(share*oil_mixture.STEPS).astype(int)
    largest = 0
    for a,donor in paints.items():
        for b,receiver in paints.items():
            factors = np.column_stack([share*donor["density_g_per_ml"],(1-share)*receiver["density_g_per_ml"]])
            k,s = (np.array([donor[key],receiver[key]]) for key in ("relative_absorption","relative_scattering"))
            ratio = (factors@k)/(factors@s)
            reflected = 1/(1+ratio+np.sqrt(ratio*(2+ratio)))
            expected = np.rint(255*np.clip(cie.srgb(reflected@xyz.T),0,1)).astype(int)
            table = np.frombuffer(b"".join(oil_mixture.color_table(a,b)),dtype="u1").reshape(-1,3)
            np.testing.assert_array_equal(table,expected[::4])
            largest = max(largest,int(np.abs(table[index]-expected).max()))
    assert largest <= 1
    return dict(ordered_paint_pairs=len(paints)**2,fractions_per_pair=len(share),
                all_lookup_nodes_match_independent_integration=True,
                max_rgb_code_error_including_bin_interiors=largest)


def main():
    path = SCANS/"studies/14.json"
    doc = json.loads(path.read_text())
    w,h = doc["canvas"]["width"],doc["canvas"]["height"]
    crop = [PAD,PAD,w-2*PAD,h-2*PAD]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        plain,proof = folder/"plain.zip",folder/"proof.zip"
        common_args = ["--crop",*crop]
        for dest,suffix in [(plain,[]),(proof,["--opaque-pair","CB","CR"])]:
            command("measure",path,dest,*common_args,*suffix)
        with zipfile.ZipFile(plain) as a,zipfile.ZipFile(proof) as b:
            base_meta,add_meta = [json.loads(z.read("metadata.json")) for z in (a,b)]
            assert add_meta.pop("opaque_pair")["codes"]==["CB","CR"]
            del add_meta["fields"]["opaque_mixture"]
            assert base_meta==add_meta
            assert set(b.namelist())==set(a.namelist())|{"opaque_mixture.png"}
            original_fields = sorted(set(a.namelist())-{"metadata.json"})
            for n in original_fields:
                assert a.read(n)==b.read(n)
        request = dict(op="measure",crop=crop)
        inputs = [request,dict(request,opaque_pair=["CB","CR"]),dict(request,opaque_pair=["CR","CB"]),
                  dict(request,opaque_pair=["cb","cr"]),dict(request,opaque_pair=["unknown","CR"]),
                  dict(request,opaque_pair="CB"),request]
        db = folder/"session.db"
        records = messages(db,path,inputs)
        assert [r["ok"] for r in records] == [True,True,True,True,False,False,True]
        destinations = [Path(records[i]["measurement"]) for i in (0,1,2,3,6)]
        assert len({r["revision_id"] for r in records if r["ok"]})==1
        assert destinations[0]==destinations[4] and destinations[1]==destinations[3]
        assert len(set(destinations))==3
        assert sha(plain)==sha(destinations[0]) and sha(proof)==sha(destinations[1])
        with zipfile.ZipFile(destinations[1]) as ab,zipfile.ZipFile(destinations[2]) as ba:
            assert ab.read("opaque_mixture.png")!=ba.read("opaque_mixture.png")
            assert ab.read("appearance.png")==ba.read("appearance.png")
        fork = folder/"branch.db"
        command("fork",db,len(doc["actions"]),fork)
        again = messages(fork,path,[inputs[1]])[0]
        assert sha(Path(again["measurement"]))==sha(proof)

        for at in (0,2):
            dest=folder/f"revision-{at}.zip"
            command("measure",path,dest,"--at",at,*common_args,"--opaque-pair","CB","CR")
            with zipfile.ZipFile(dest) as z:
                amount=np.load(io.BytesIO(z.read("amount.npy")))
                tracer=np.load(io.BytesIO(z.read("tracer.npy")))
                np.testing.assert_allclose(tracer,amount,rtol=2e-6,atol=2e-7)
                painting=np.asarray(Image.open(io.BytesIO(z.read("opaque_mixture.png"))))
                assert np.all(painting[amount==0]==255)
                if at==2:
                    assert amount.max()>0 and np.unique(painting[amount>0],axis=0).shape==(1,3)
        legacy_doc = json.loads(path.read_text())
        for action in legacy_doc["actions"]:
            action.pop("tracer",None)
        legacy_path = folder/"untagged-study.json"
        legacy_path.write_text(json.dumps(legacy_doc))
        dest = folder/"untagged.zip"
        command("measure",legacy_path,dest,*common_args,"--opaque-pair","CB","CR")
        with zipfile.ZipFile(dest) as z:
            amount = np.load(io.BytesIO(z.read("amount.npy")))
            donor = np.load(io.BytesIO(z.read("tracer.npy")))
            proof_rgb = np.asarray(Image.open(io.BytesIO(z.read("opaque_mixture.png"))))
            receiver = np.frombuffer(oil_mixture.color_table("CB","CR")[0],dtype="u1")
            assert amount.max()>0 and np.all(donor==0) and np.all(proof_rgb[amount>0]==receiver)
        current = json.loads((ROOT/"evidence/revised/receipt.json").read_text())
        for name,entry in current["marks"].items():
            out = folder/(name+".png")
            command("render",ROOT/"studies"/(name+".json"),out)
            assert sha(out)==entry["image_sha256"]
        source = RESULTS/"14-2x.study.json"
        reference = RESULTS/"14-2x.material.zip"
        with zipfile.ZipFile(reference) as z:
            figure_crop = json.loads(z.read("metadata.json"))["crop_xywh"]
        replayed = folder/"figure-2x.zip"
        command("measure",source,replayed,"--crop",*figure_crop,"--opaque-pair","CB","CR")
        assert sha(replayed)==sha(reference)
        saved = dict(plain_zip_sha256=sha(plain),paired_zip_sha256=sha(proof),
                     original_cli_and_journal_identical=True,fork_reopened_identical=True,
                     standard_fields_identical=original_fields,
                     invalid_codes_rejected_without_edit=True,blank_and_pure_donor_pass=True,
                     legacy_untagged_study_shows_pure_receiving_paint=True,
                     figure_replay=dict(study_sha256=sha(source),bundle_sha256=sha(replayed),crop_xywh=figure_crop),
                     preferred_swatches_reproduced={k:v["image_sha256"] for k,v in current["marks"].items()},
                     measured_optical_scores=published_blue_scores(),palette_checks=check_palette())
        save(RESULTS/"public-checks.json",saved)


if __name__=="__main__":
    main()
