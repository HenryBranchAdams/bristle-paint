"""Report native build identity, decoded image drift and physically targeted regressions."""
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"engine"))
from engine import ENGINE_ID, NATIVE_ID, Engine, png
from finite_film import read_stack, vector
from rework_trials import study


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decode_engine_png(data):
    # The headless PNG writer emits unfiltered, noninterlaced 8-bit RGB. Compare
    # decoded samples so zlib differences are visible independently of RGB drift.
    if not data.startswith(b"\x89PNG\r\n\x1a\n"): raise ValueError("invalid reference PNG")
    chunks=[]
    at=8
    while at<len(data):
        length,kind=struct.unpack_from(">I4s",data,at)
        body=data[at+8:at+8+length]
        if kind==b"IHDR":
            w,h,depth,color,comp,filt,interlace=struct.unpack(">IIBBBBB",body)
            if (depth,color,comp,filt,interlace)!=(8,2,0,0,0):
                raise ValueError("expected the engine's RGB8 reference image")
        if kind==b"IDAT": chunks.append(body)
        at+=12+length
    raw=zlib.decompress(b"".join(chunks))
    pitch=w*3+1
    if len(raw)!=h*pitch or any(raw[y*pitch] for y in range(h)):
        raise ValueError("expected an unfiltered headless reference")
    return w,h,b"".join(raw[y*pitch+1:(y+1)*pitch] for y in range(h))


def differences(a,b):
    if a[:2]!=b[:2]: raise ValueError("image dimensions differ")
    w,h,left=a
    right=b[2]
    changed=channels=maximum=total=0
    first=[]
    if left!=right:
        for i in range(0,len(left),3):
            d=[abs(left[i+k]-right[i+k]) for k in range(3)]
            if max(d):
                changed+=1
                channels+=sum(x!=0 for x in d)
                maximum=max(maximum,*d)
                total+=sum(d)
                if len(first)<8:
                    first.append(dict(x=(i//3)%w,y=i//(3*w),expected=list(left[i:i+3]),actual=list(right[i:i+3])))
    return dict(width=w,height=h,different_pixels=changed,different_channels=channels,max_channel_delta=maximum,
                mean_absolute_channel_delta=total/(3*w*h),examples=first)


def public_reworking():
    cases={}
    for case in ("shallow","deep","set","wiped","absent"):
        doc,_=study(1,case,True)
        with Engine(doc) as b:
            for a in doc["actions"]: b.apply(a)
            mass=b.weigh()
            if max(map(abs,mass["balance_error"].values()))>=.0003: raise AssertionError("mass ledger")
            factor=b.volume_unit_mm3*b.charge["donor_density_mg_per_mm3"]
            cases[case]=[sum(b.surface("tracer",[i*75,0,75,75]))*factor for i in (1,2)]
    for i in (0,1):
        assert cases["deep"][i]>cases["shallow"][i]>0
        assert all(cases[k][i]==0 for k in ("set","wiped","absent"))
    return cases


def exported_layers(folder):
    from paint import measure
    from measurement import npy_header

    doc, labels = study(1, "deep", True)
    stop = labels.index("rework underpaint")
    # Observe the painted coupon just after the second cover, while the blue is buried.
    crop = [0, 0, 75, 75]
    bundle = folder / "covered.zip"
    measure(doc, bundle, through=stop, crop=crop, layers=True)
    w, h, offsets, amounts, donors = read_stack(bundle)
    with zipfile.ZipFile(bundle) as archive:
        kind = vector(archive, "layer_kind", "B", "|u1")
        metadata = json.loads(archive.read("metadata.json"))
        assert metadata["layers"]["kinds"][3] == "buried coat"
        assert "mobile_tracer.npy" in archive.namelist()
    assert w * h == len(offsets) - 1 and len(kind) == len(amounts)
    ordered = {0: 0, 3: 1, 1: 2, 2: 3}
    columns = dict(amount=(amounts, None), tracer=(donors, None),
                   bound=(amounts, 0), bound_tracer=(donors, 0),
                   buried=(amounts, 3), buried_tracer=(donors, 3))
    with Engine(doc) as brush:
        for action in doc["actions"][:stop]:
            brush.apply(action)
        fields = {name: brush.surface(name, crop) for name in (*columns, "mobile", "mobile_tracer")}
    with zipfile.ZipFile(bundle) as archive:
        for name, samples in fields.items():
            expected = npy_header("<f4", (h, w)) + struct.pack(f"<{w*h}f", *samples)
            assert archive.read(name+".npy") == expected, name
    errors = dict.fromkeys(columns, 0.0)
    for pixel, (begin, end) in enumerate(zip(offsets, offsets[1:])):
        indexes = range(begin, end)
        if any(ordered[kind[j]] > ordered[kind[j+1]] for j in range(begin, end - 1)):
            raise AssertionError("layers are out of ground-to-air order")
        for name, (values, required_kind) in columns.items():
            total = math.fsum(values[j] for j in indexes if required_kind is None or kind[j] == required_kind)
            errors[name] = max(errors[name], abs(total - fields[name][pixel]))
    assert max(errors.values()) < 2e-5 and max(fields["buried_tracer"]) > 0
    return dict(revision=stop, cells=w*h, entries=len(amounts), max_depth_errors=errors)


def previous_journal(folder, archived_program, path):
    # Build the journal with the preceding released CLI. Its revision digests must
    # survive a fork served by the active engine, with identical decoded pixels.
    original = folder / "previous.sqlite"
    branch = folder / "continued.sqlite"
    def command(program, *args, requests=()):
        performed = subprocess.run([sys.executable, str(program), *map(str, args)],
            input="".join(json.dumps(r)+"\n" for r in requests), capture_output=True, text=True, check=True)
        answers = [json.loads(line) for line in performed.stdout.splitlines()]
        if any(answer.get("ok") is False for answer in answers):
            raise AssertionError(answers)
        return answers[0]
    quit_request = [{"op": "quit"}]
    old = command(archived_program, "serve", original, "--study", path, requests=quit_request)
    command(ROOT/"paint.py", "fork", original, old["revision"], branch)
    replay = command(ROOT/"paint.py", "serve", branch, requests=quit_request)
    assert replay["revision_id"] == old["revision_id"]
    drift = differences(decode_engine_png(Path(old["image"]).read_bytes()),
                        decode_engine_png(Path(replay["image"]).read_bytes()))
    assert drift["different_pixels"] == 0
    return dict(revision=replay["revision"], history_id=replay["revision_id"], decoded=drift)


def squeeze_journal(folder,study_name="live-squeeze/enabled.json"):
    folder.mkdir(exist_ok=True)
    from engine import config_of
    doc = json.loads((ROOT/"outputs/paint-physics/evidence"/study_name).read_text())
    edits = doc["actions"]
    fork_at = next(i for i, action in enumerate(edits) if action.get("brush")=="receiver")
    def cli(*args, requests=()):
        reply = subprocess.run([sys.executable, str(ROOT/"paint.py"), *map(str,args)],
                               input="".join(json.dumps(r)+"\n" for r in requests), text=True,
                               check=True, capture_output=True)
        rows = [json.loads(line) for line in reply.stdout.splitlines()]
        if any(row.get("ok") is False for row in rows): raise AssertionError(rows)
        return rows
    study = folder/"squeeze.json"
    study.write_text(json.dumps(doc))
    parent, branch = folder/"squeeze.sqlite", folder/"print.sqlite"
    quit_request = {"op":"quit"}
    original = cli("serve",parent,"--study",study,requests=[{"op":"weigh"},quit_request])
    cli("fork",parent,fork_at,branch)
    requests = [dict(a,id=f"edit-{i}",if_revision=i) for i,a in enumerate(edits[fork_at:],fork_at)]
    responses = cli("serve",branch,requests=[*requests,requests[-1],{"op":"weigh"},{"op":"observe"},quit_request])
    assert responses[-4]["repeated"]
    assert responses[1]["last_stroke"]["displaced_volume"]>0
    weight, observed = responses[-3:-1]
    assert original[1]==weight
    assert original[0]["revision_id"]==observed["revision_id"]
    exported = folder/"squeeze-export.json"
    cli("export",branch,exported)
    assert json.loads(exported.read_text())==dict(config_of(doc),actions=edits)
    direct = cli("render",exported,folder/"squeeze-replay.png")[0]
    assert direct["image_sha256"]==digest(Path(observed["image"]).read_bytes())
    return dict(fork_at=fork_at,end_revision=observed["revision"],revision_id=observed["revision_id"],
                image_sha256=direct["image_sha256"],balance_error=weight["balance_error"])


def run(strict_reference=False,performance=False):
    compiler=os.environ.get("CXX") or shutil.which("c++")
    if not compiler: raise ValueError("C++17 compiler required")
    version=subprocess.run([compiler,"--version"],check=True,capture_output=True,text=True).stdout.splitlines()[0]
    study_root=ROOT/"outputs/flat-oil-color-texture"
    archived_program = ROOT / "outputs/flat-oil-dip/agent/paint.py"
    receipt=dict(kernel=NATIVE_ID,engine=ENGINE_ID,platform=platform.platform(),architecture=platform.machine(),
                 python=platform.python_version(),compiler=version,images={})
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        exe=folder/"wet-layers"
        subprocess.run([compiler,"-std=c++17","-O2","-fno-fast-math","-ffp-contract=off",
                        str(ROOT/"tests/wet_rework.cpp"),"-o",str(exe)],check=True)
        receipt["kernel_control"]=subprocess.run([str(exe)],check=True,capture_output=True,text=True).stdout.strip()
        for name in ("loaded-pull","dry-tail","wet-crossing"):
            path=study_root/"studies"/(name+".json")
            source=(study_root/"evidence/revised"/(name+".png")).read_bytes()
            legacy=folder/(name+".png")
            subprocess.run([sys.executable,str(archived_program),"render",str(path),str(legacy)],
                           check=True,capture_output=True)
            document = json.loads(path.read_bytes())
            with Engine(document) as active:
                for a in document["actions"]: active.apply(a)
                current=active.pixels()
            old=decode_engine_png(legacy.read_bytes())
            stored=decode_engine_png(source)
            same=differences(old,current)
            drift=differences(stored,old)
            receipt["images"][name]=dict(current_vs_archived_on_this_host=same,archived_on_this_host_vs_stored=drift,
                stored_vs_current=differences(stored,current),stored_png_sha256=digest(source),
                archived_png_sha256=digest(legacy.read_bytes()),current_png_sha256=digest(png(current)),
                current_decoded_sha256=digest(current[2]))
        receipt["squeeze_journal"] = squeeze_journal(folder)
        receipt["pressure_journal"] = squeeze_journal(folder/"pressure","pressure-rim/pressure/enabled.json")
        receipt["covered_layer_export"] = exported_layers(folder)
        receipt["previous_journal"] = previous_journal(folder, archived_program, study_root/"studies/wet-crossing.json")
    receipt["two_clean_prints_donor_mg"]=public_reworking()
    receipt["passed"]=all(r["current_vs_archived_on_this_host"]["different_pixels"]==0 and
        (not strict_reference or r["stored_vs_current"]["different_pixels"]==0) for r in receipt["images"].values())
    if performance:
        from performance import benchmark
        receipt["performance"]=benchmark()
    return receipt
