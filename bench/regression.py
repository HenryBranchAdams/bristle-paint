"""Report native build identity, decoded image drift and physically targeted regressions."""
from contextlib import closing, contextmanager
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import sqlite3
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


def exported_layers(folder,ordered_aging=False):
    from paint import measure
    from measurement import npy_header

    doc, labels = study(1, "deep", True)
    if ordered_aging:
        doc["format"]="bristle-paint/2"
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
        unobserved_image=png(brush.pixels(crop))
    with zipfile.ZipFile(bundle) as archive:
        assert archive.read("appearance.png")==unobserved_image
        for name, samples in fields.items():
            expected = npy_header("<f4", (h, w)) + struct.pack(f"<{w*h}f", *samples)
            assert archive.read(name+".npy") == expected, name
    errors = dict.fromkeys(columns, 0.0)
    interleaved=0
    for pixel, (begin, end) in enumerate(zip(offsets, offsets[1:])):
        indexes = range(begin, end)
        sequence=list(kind[begin:end])
        if ordered_aging:
            if any(a!=0 and b==0 for a,b in zip(sequence,sequence[1:])): interleaved+=1
            sequence=[k for k in sequence if k!=0]
        if any(ordered[k]>ordered[n] for k,n in zip(sequence,sequence[1:])):
            raise AssertionError("layers are out of ground-to-air order")
        for name, (values, required_kind) in columns.items():
            total = math.fsum(values[j] for j in indexes if required_kind is None or kind[j] == required_kind)
            errors[name] = max(errors[name], abs(total - fields[name][pixel]))
    assert max(errors.values()) < 2e-5 and max(fields["buried_tracer"]) > 0
    if ordered_aging: assert interleaved>0
    return dict(revision=stop, cells=w*h, entries=len(amounts), interleaved=interleaved, max_depth_errors=errors)


def ordered_wait_control():
    doc=dict(format="bristle-paint/2",canvas=dict(width=48,height=32),brushes={"flat":10},
             open_seconds=60,wet_rework={"full_contact_depth":.75},footprint="cell_integral")
    stroke={"op":"stroke","points":[[0,9,16,.7,90],[320,38,16,.7,90]]}
    states=[]
    for count in (1,60):
        with Engine(doc) as brush:
            brush.record_layers()
            for color,tag in (("#2249ac",1),("#bd4025",0)):
                brush.apply(dict(op="load",color=color,tracer=tag,amount=.85))
                brush.apply(stroke)
            for _ in range(count):
                brush.apply(dict(op="wait",seconds=300/count))
            states.append((brush.pixels(),brush.layers(),{name:brush.surface(name) for name in
                ("amount","tracer","mobile","bound","bound_tracer","mobile_tracer")}))
    first,second=states
    assert first[1]["layer_offsets"]==second[1]["layer_offsets"]
    assert first[1]["layer_kind"]==second[1]["layer_kind"]
    errors={}
    for group,fields in ((1,("layer_amount","layer_donor")),(2,first[2].keys())):
        for key in fields:
            errors[key]=max(abs(a-b) for a,b in zip(first[group][key],second[group][key]))
    assert max(errors.values())<2e-6
    pixels=differences(first[0],second[0])
    assert pixels["different_pixels"]==0
    return dict(cells=48*32,entries=len(first[1]["layer_kind"]),decoded=pixels,maximum_errors=errors)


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


def cli(*args, requests=()):
    reply = subprocess.run([sys.executable, str(ROOT/"paint.py"), *map(str,args)],
                           input="".join(json.dumps(r)+"\n" for r in requests), text=True,
                           check=True, capture_output=True)
    rows = [json.loads(line) for line in reply.stdout.splitlines()]
    if any(row.get("ok") is False for row in rows): raise AssertionError(rows)
    return rows


def recent_journals(folder, commits=None):
    fixtures = ROOT / "tests/fixtures/recent-journals"
    if commits is None:
        commits = ("103c61a", "1bc74b1", "4eb9aa2", "22cf148", "9932012", "e0a9c84", "3401af7", "d8686f4", "7a98f47",
                   "153ca3c", "b665839", "6629e56", "1e09027", "0f061e6")
    receipts = {}
    for commit in commits:
        original = folder / f"{commit}.sqlite"
        original.write_bytes(gzip.decompress((fixtures / f"{commit}.sqlite.gz").read_bytes()))
        with closing(sqlite3.connect(original)) as db:
            meta = db.execute("SELECT config,engine,identity FROM meta").fetchone()
            history = db.execute("SELECT * FROM events ORDER BY rev").fetchall()
        final_revision, _, _, _, final_digest = history[-1]
        legacy_config, legacy_engine, _ = meta
        document = dict(json.loads(legacy_config), actions=[json.loads(row[2]) for row in history])
        if document.get("tools"):
            follow = dict(op="stroke", tool="knife", points=[[0,79,63,.77,90], [210,102,65,.76,90]])
        else:
            follow = dict(op="stroke", points=[[0,49,51,.34,90],[125,84,50,.68,90],[160,90,50,0,90]])
        with Engine(document) as brush:
            for action in document["actions"]:
                brush.apply(action)
            expected = brush.pixels()
            original_stats = brush.stats()
            brush.apply(follow)
            appended = brush.pixels()
            next_stats = brush.stats()
        if document.get("tools"):
            assert all(tool["donor"] > 1 for tool in original_stats["tools"].values())
            assert next_stats["tools"]["knife"]["load"] < original_stats["tools"]["knife"]["load"]
        else:
            assert original_stats["brushes"]["flat"]["picked_up_coat"] > 0
        quit_request = {"op": "quit"}
        reopened = cli("serve", original, requests=[quit_request])[0]
        assert reopened["revision_id"] == final_digest
        for key, expected_value in original_stats.items():
            assert reopened[key] == expected_value, (commit, "reopen", key, expected_value, reopened[key])
        with closing(sqlite3.connect(original)) as db:
            assert db.execute("SELECT config,engine,identity FROM meta").fetchone() == meta
            assert db.execute("SELECT * FROM events ORDER BY rev").fetchall() == history
        branch = folder / f"{commit}-continued.sqlite"
        cli("fork", original, final_revision, branch)
        before, received, _ = cli("serve", branch, requests=[
            dict(follow, id="next-pull", if_revision=final_revision, if_revision_id=final_digest), quit_request])
        assert before["revision_id"] == final_digest
        assert received["revision"] == final_revision + 1
        for key, expected_value in next_stats.items():
            assert received[key] == expected_value, (commit, "continuation", key, expected_value, received[key])
        initial = differences(expected, decode_engine_png(Path(reopened["image"]).read_bytes()))
        after = differences(appended, decode_engine_png(Path(received["image"]).read_bytes()))
        assert initial["different_pixels"] == 0, (commit, "reopen", initial)
        assert after["different_pixels"] == 0, (commit, "continuation", after)
        with closing(sqlite3.connect(branch)) as db:
            assert db.execute("SELECT config,engine FROM meta").fetchone() == meta[:2]
            rows = db.execute("SELECT * FROM events ORDER BY rev").fetchall()
            assert rows[:-1] == history
            assert json.loads(rows[-1][2]) == follow
            assert received["revision_id"] == digest((final_digest+"\n"+rows[-1][2]).encode()) == rows[-1][-1]
        receipts[commit] = dict(history_engine=legacy_engine, revision_id=final_digest,
                                continued_revision_id=received["revision_id"], reopened=initial, continued=after)
    return receipts


def tip_affinity_wait():
    """Follow a partial two-color charge through one rest and repeated shorter rests."""
    feed = dict(wet_length_widths=1, recharge_seconds=.16)
    study = dict(format="bristle-paint/1", canvas=dict(width=64,height=48), brushes={"flat":25,"edge":25},
                 brush_feed={"by_brush":{"flat":feed,"edge":feed}})

    def read(affinity, segments):
        chosen = dict(study, brush_feed={"by_brush":{"flat":dict(feed,tip_affinity=affinity),"edge":feed}})
        with Engine(chosen) as brush:
            for tool in ("flat","edge"):
                brush.apply(dict(op="load",brush=tool,color="#993c2c",amount=.19,tip_fraction=0))
                brush.apply(dict(op="load",brush=tool,color="#2d61ba",amount=.04,tip_fraction=1,tracer=1,mode="topup"))
            for _ in range(segments):
                brush.apply(dict(op="wait",seconds=.24/segments))
            readings = {name:brush.brush_inventory(name)["stores"] for name in ("flat","edge")}
            stats = brush.stats()
            for name, stores in readings.items():
                tag = math.fsum(row["native_donor_volume"] for row in stores.values())
                assert tag>0
                assert math.isclose(math.fsum(v["native_volume"] for v in stores.values()),
                                    stats["brushes"][name]["load"], rel_tol=0,abs_tol=2e-4)
            assert abs(stats["balance_error"])<.0002
            assert math.isclose(math.fsum(row["native_donor_volume"] for stores in readings.values() for row in stores.values()),
                                stats["tracer"]["supplied"],rel_tol=0,abs_tol=.0002)
        return readings

    stock = read(1.,1)
    preferred = read(2.,1)
    divided = read(2.,12)
    assert preferred["edge"] == stock["edge"]
    assert preferred["flat"]["tip"]["native_volume"] > stock["flat"]["tip"]["native_volume"]
    for brush, stores in preferred.items():
        for key, values in stores.items():
            for metric, value in values.items():
                assert math.isclose(value,divided[brush][key][metric],rel_tol=0,abs_tol=.0002)
    return dict(stock_tip=stock["flat"]["tip"],partial_fill_tip=preferred["flat"]["tip"],
                split_rest_equivalent_within_native_precision=True,separate_brush_profile=True)


def checkpoint_journal(folder):
    folder.mkdir()
    prior = ROOT / "tests/fixtures/recent-journals/3401af7.sqlite.gz"
    source = folder / "previous.sqlite"
    source.write_bytes(gzip.decompress(prior.read_bytes()))
    study_path = folder / "checkpoint-study.json"
    cli("export", source, study_path)
    doc = json.loads(study_path.read_text())
    doc["brushes"]["edge"] = 9
    doc["brush_feed"]["tip_affinity"] = 2.
    doc["leveling"] = json.loads((ROOT / "studies/artist-flat.json").read_text())["leveling"]
    doc["actions"].extend([dict(op="load", brush="edge", color="#613487", amount=.35, tracer=1),
                           dict(op="wait", seconds=.04)])
    study_path.write_text(json.dumps(doc))
    journal = folder / "active.sqlite"
    quit_request = dict(op="quit")
    options = ("--context", "--checkpoint-mib", 16)
    _, checkpoint, _ = cli("serve", journal, "--study", study_path, *options,
                           requests=[dict(op="checkpoint"), quit_request])
    start = checkpoint["revision"]
    assert start == len(doc["actions"])
    cache = Path(checkpoint["checkpoint"])
    assert cache.stat().st_size == checkpoint["bytes"]

    cli("serve", journal, "--context", requests=[
        dict(op="wait", seconds=.1, id="suffix", if_revision=start), quit_request])
    cold = folder / "cold.sqlite"
    shutil.copyfile(journal, cold)
    follow = dict(op="stroke", brush="edge", id="edge-edit", if_revision=start+1, preview=False,
                  points=[[0,32,35,0,90],[65,45,35,.53,90],[220,77,42,.39,83],[261,83,44,0,82]])
    crop = [4,8,86,48]
    actions = [follow, dict(op="observe", crop=crop, paint_summary=True),
               dict(op="inventory", brush="edge", bins=5), dict(op="measure", crop=crop), quit_request]
    prior_ready, prior_edit, prior_view, prior_inventory, prior_fields, _ = cli(
        "serve", cold, "--context", requests=actions)
    ready, resumed, view, inventory, material, _ = cli("serve", journal, *options, requests=actions)
    assert ready["revision_id"] == prior_ready["revision_id"]
    assert resumed.pop("checkpoint_status") == {"status":"restored","revision":start}
    assert resumed == prior_edit and inventory == prior_inventory
    assert Path(view.pop("image")).read_bytes() == Path(prior_view.pop("image")).read_bytes()
    assert view == prior_view
    assert Path(material["measurement"]).read_bytes() == Path(prior_fields["measurement"]).read_bytes()

    branch = folder / "branch.sqlite"
    cli("fork", journal, start+2, branch)
    shutil.copy2(cache, branch.with_name(branch.name + ".checkpoint"))
    _, foreign, _ = cli("serve", branch, *options, requests=[actions[2], quit_request])
    assert foreign.pop("checkpoint_status")["status"] == "ignored"
    assert foreign == inventory

    damaged = bytearray(cache.read_bytes())
    damaged[-14] ^= 1
    cache.write_bytes(damaged)
    failed_read = subprocess.run([sys.executable, str(ROOT/"paint.py"), "serve", str(journal),
                                  "--context", "--checkpoint-mib", "16", "--progress"],
                                 input="".join(json.dumps(a)+"\n" for a in (actions[2], quit_request)), text=True, capture_output=True, check=True)
    _, fallback, closed = [json.loads(line) for line in failed_read.stdout.splitlines()]
    assert closed["closed"] and fallback.pop("checkpoint_status")["status"] == "ignored"
    assert f"Replaying saved painting 0/{start+2}" in failed_read.stderr
    assert f"Replaying saved painting {start+2}/{start+2}" in failed_read.stderr
    assert fallback == inventory
    assert not list(folder.glob(".bristle-checkpoint-*"))
    return dict(revision=start, checkpoint_bytes=checkpoint["bytes"], replayed_suffix=1,
                exact_edit_and_material=True, rejected_foreign_cache=True, corrupted_cache_replayed=True,
                progress_on_stderr=True)


def squeeze_journal(folder, study_name="live-squeeze/enabled.json", workable=False, routing=None,
                    optical_depth_scale=None, footprint=None, wet_exchange=None, tuft_surface=None,
                    light=None, drying_clock=None, swept_pressure_um=None, min_conducting_film_um=None,
                    pressure_relief=None, swept_pressure_scope=None):
    folder.mkdir(exist_ok=True)
    from engine import config_of
    doc = json.loads((ROOT/"outputs/paint-physics/evidence"/study_name).read_text())
    if drying_clock is not None:
        doc["format"] = "bristle-paint/2"
        doc["wet_rework"]["drying_clock"] = drying_clock
    if routing:
        doc["wet_rework"]["squeeze_routing"] = routing
    if pressure_relief is not None:
        doc["wet_rework"]["pressure_relief"] = pressure_relief
        for overrides in ({"pressure_relief":"unsupported"},{"squeeze_routing":"gap"}):
            try:
                config_of(dict(doc,wet_rework={**doc["wet_rework"],**overrides}))
            except ValueError:
                continue
            raise AssertionError("accepted an invalid pressure relief setting")
    if min_conducting_film_um is not None:
        doc["wet_rework"]["min_conducting_film_um"]=min_conducting_film_um
    if swept_pressure_um is not None:
        doc["wet_rework"]["swept_pressure_um"] = swept_pressure_um
        for overrides in ({"swept_pressure_um":0},{"squeeze_routing":"gap"}):
            try:
                config_of(dict(doc,wet_rework={**doc["wet_rework"],**overrides}))
            except ValueError:
                continue
            raise AssertionError("accepted an invalid swept-pressure setting")
    if swept_pressure_scope is not None:
        doc["wet_rework"]["swept_pressure_scope"] = swept_pressure_scope
        unknown_scope = dict(doc["wet_rework"], swept_pressure_scope="unsupported")
        missing_step = dict(doc["wet_rework"])
        missing_step.pop("swept_pressure_um")
        for bad in (unknown_scope, missing_step):
            try:
                config_of(dict(doc, wet_rework=bad))
            except ValueError:
                continue
            raise AssertionError("accepted an invalid swept-pressure scope")
    if light is not None:
        doc["canvas"]["light"] = light
    if tuft_surface is not None:
        doc["canvas"]["ground_map"]["tuft_surface"] = tuft_surface
    if wet_exchange is not None:
        doc["wet_exchange"] = wet_exchange
    if footprint is not None:
        doc["footprint"] = footprint
    if optical_depth_scale is not None:
        doc["optical_depth_scale"]=optical_depth_scale
    if workable:
        doc["wet_rework"]["pickup_layers"] = "workable"
    edits = doc["actions"]
    fork_at = next(i for i, action in enumerate(edits) if action.get("brush")=="receiver")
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
    if light is not None:
        other = dict(light, azimuth_deg=light["azimuth_deg"]-180)
        crop = [11, 7, 13, 16]
        messages = [dict(op="observe", crop=crop, light=lamp) for lamp in (light,other,light)]
        _,a,b,repeated,_ = cli("serve", branch, requests=[*messages,quit_request])
        assert a==repeated and a["image"]!=b["image"]
        assert a["revision_id"]==b["revision_id"]==observed["revision_id"]
        with Engine(doc) as replay:
            for action in edits: replay.apply(action)
            assert Path(b["image"]).read_bytes()==png(replay.pixels(crop,light=other))
    return dict(fork_at=fork_at,end_revision=observed["revision"],revision_id=observed["revision_id"],
                image_sha256=direct["image_sha256"],balance_error=weight["balance_error"])


def wipe_range_control():
    # The spatial mask for a full wipe is the complement of a load into the
    # same empty band. Use a two-color fill to check the donor ledger as well.
    from engine import HAIR_FIELDS
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    load=dict(doc["actions"][0], tracer=.4, donor_color="#c46146", tip_fraction=.6)
    stride=len(HAIR_FIELDS)
    errors=[]
    for feather in (0.,.08):
        band=dict(range=[.18,.64],feather=feather)
        with Engine(doc) as all_paint, Engine(doc) as wiped:
            # Use a full tip/belly load with fixed store shares: partial
            # loading can otherwise hit a single store's capacity early.
            uniform=dict(load,amount=.01,coat_fraction=.15)
            all_paint.apply(uniform)
            wiped.apply(uniform)
            before=all_paint.hair_states("flat")
            wiped.apply(dict(op="wipe",fraction=0.,**band))
            assert before==wiped.hair_states("flat")
            wiped.apply(dict(op="wipe",fraction=.75,**band))
            after=wiped.hair_states("flat")
            assert before!=after
            receipt=wiped.stats()
            for name in ("tip","belly","skin"):
                offset=HAIR_FIELDS.index(name)
                # Sufficiently small band loads stay in the linear regime.
                with Engine(doc) as selected:
                    selected.apply(dict(uniform,**band))
                    landed=selected.hair_states("flat")[offset::stride]
                expected=[a-.75*b for a,b in zip(before[offset::stride],landed)]
                errors.extend(abs(a-b) for a,b in zip(after[offset::stride],expected))
            assert abs(receipt["tracer"]["wiped"]-.4*receipt["wiped"])<2e-5
            assert abs(receipt["balance_error"])<2e-5
            for invalid in ([.6,.2], [True,.8], [0,1,1], [-.1,.5]):
                try:
                    wiped.apply(dict(op="wipe",range=invalid))
                except ValueError:
                    assert wiped.hair_states("flat")==after
                else:
                    raise AssertionError("invalid wipe interval accepted")
            all_paint.apply(dict(op="wipe"))
            wiped.apply(dict(op="wipe",range=[0,1]))
            assert wiped.hair_states("flat")==all_paint.hair_states("flat")
    assert max(errors)<2e-5
    return dict(max_store_error=max(errors),feathers=[0,.08])


def cached_preview_journal(folder):
    from contextlib import closing
    from unittest.mock import patch
    from paint import Session, new_session

    from engine import binding
    binding()
    with patch("engine._BINDING",None):
        path=folder/"cached-preview.sqlite"
        doc=dict(format="bristle-paint/2", canvas=dict(width=48,height=24), brushes={"flat":8})
        new_session(path,doc)
        load=dict(op="load",brush="flat",color="#204d88",amount=.75,id="load",if_revision=0)
        stroke=dict(op="stroke",brush="flat",points=[[0,5,12,.5,90],[75,35,12,.5,90],[100,39,12,0,90]],
                    id="pull",if_revision=1)
        view=dict(op="observe",crop=[5,7,35,10],view_divisor=2)
        with closing(Session(path)) as writer, closing(Session(path)) as reader:
            writer.handle(load)
            writer.handle(stroke)
            first=writer.handle(view)
            with patch("paint.Engine",side_effect=AssertionError("a cached preview must not create a native engine")):
                assert reader.handle(view)==first
                # A second client appends a wait. The next cached read must see its new revision.
                writer.handle(dict(op="wait",seconds=.5,id="wait",if_revision=2))
                last=writer.handle(view)
                assert reader.handle(view)==last and last["revision"]==3
                context=reader.handle({"op":"context","action_revision":2})
                assert context["revision_id"]==last["revision_id"]
                assert context["canvas"]["pixels_per_unit"]==1 and context["brushes_px"]=={"flat":8}
                assert [row["op"] for row in context["recent_actions"]]==["load","stroke","wait"]
                selected=context["selected_action"]
                assert selected["action"]=={k:v for k,v in stroke.items() if k not in ("id","if_revision")}
                assert selected["parent_revision"]==1
                assert selected["parent_revision_id"]==context["recent_actions"][0]["revision_id"]
                moved=reader.handle(dict(op="move-stroke",stroke=selected["action"],by_widths=[0,.25]))
                assert moved["stroke"]["points"][0][2]==14
                original_stats=writer.db.execute("SELECT stats FROM events WHERE rev=3").fetchone()["stats"]
                writer.db.execute("UPDATE events SET stats=? WHERE rev=3", ('{}',))
                try:
                    assert reader.handle(view)==last
                finally:
                    writer.db.execute("UPDATE events SET stats=? WHERE rev=3", (original_stats,))
                duplicate = reader.handle(dict(stroke, preview=False, if_revision_id="old parent"))
                assert duplicate["repeated"] and duplicate["revision"] == 2
                duplicate_image = reader.handle(stroke)
                assert duplicate_image["image"] == writer.preview_path(2, None, 1, None)[0].as_posix()
                for message, expected in (
                    (dict(load, color="#202020"), "request id already used"),
                    (dict(op="wait", seconds=1, id="stale", if_revision=2), "current revision is 3"),
                    (dict(op="wait", seconds=1, id="stale-parent", if_revision=3,
                          if_revision_id=duplicate["revision_id"]), "parent revision id differs"),
                ):
                    try:
                        reader.handle(message)
                    except ValueError as error:
                        assert expected in str(error)
                    else:
                        raise AssertionError("a stale edit changed the journal")
                assert reader._engine is None and reader.revision == 0
                old=writer.db.execute("SELECT action FROM events WHERE rev=1").fetchone()["action"]
                writer.db.execute("UPDATE events SET action=? WHERE rev=1", ('{}',))
                try:
                    for message in (view, {"op":"context","action_revision":2}, dict(stroke, preview=False),
                                    dict(op="wait", seconds=1, id="stale", if_revision=2)):
                        try:
                            reader.handle(message)
                        except ValueError as error:
                            assert "stored gesture history" in str(error)
                        else:
                            raise AssertionError("a cached command accepted a broken gesture chain")
                finally:
                    writer.db.execute("UPDATE events SET action=? WHERE rev=1", (old,))
            observed=reader.handle(dict(view,paint_summary=True))
            assert observed.pop("paint_summary")["positive_cells"]>0 and observed==last
            original=reader.handle(dict(stroke,preview=False))
            assert original["repeated"] and original["revision"]==2
            try:
                reader.handle(dict(op="wait",seconds=1,id="stale",if_revision=2))
            except ValueError as error:
                assert "current revision is 3" in str(error)
            else:
                raise AssertionError("an observation bypassed the edit revision guard")
        preview=Path(last["image"])
        saved_png=preview.read_bytes()
        sidecar=writer.observation_path(preview)
        receipt=json.loads(sidecar.read_text())
        receipt["native"]="foreign renderer"
        sidecar.write_text(json.dumps(receipt))
        preview.write_bytes(b"foreign preview")
        with closing(Session(path)) as moved:
            assert moved.handle(view)==last
            assert moved.revision==3
        assert json.loads(sidecar.read_text())["native"]!="foreign renderer"
        assert preview.read_bytes()==saved_png
        sidecar.unlink()
        with closing(Session(path)) as old_cache:
            assert old_cache.handle(view)==last
            assert old_cache.revision==3 and sidecar.is_file()
        with closing(Session(path)) as unavailable, patch("paint.local_observation_key",return_value=None):
            assert unavailable.handle(view)==last
            assert unavailable.revision==3
        with closing(Session(path)) as missing:
            result=missing.handle(dict(view,view_divisor=3))
            assert result["revision_id"]==last["revision_id"] and result["image"]!=last["image"]
            assert missing.revision==3
        standalone=cli("context",path,"--action",2)[0]
        welcome,live,_=cli("serve",path,"--context",requests=[
            {"op":"context","action_revision":2},{"op":"quit"}])
        assert standalone==context and live==dict(context,ok=True)
        assert welcome["selected_action"] is None and welcome["revision_id"]==context["revision_id"]
        assert "image" not in welcome
        return dict(first_revision=first["revision"],last_revision=last["revision"],revision_id=last["revision_id"])


def revise_stroke_journal(folder):
    source = folder/"revision-source.sqlite"
    fixture = ROOT/"tests/fixtures/recent-journals/9932012.sqlite.gz"
    source.write_bytes(gzip.decompress(fixture.read_bytes()))
    later = [
        {"op":"stroke", "id":"first-follow-up", "if_revision":5, "preview":False,
         "points":[[0,51,49,0,90],[28,56,50,.6,90],[158,91,51,0,90]]},
        {"op":"wait", "id":"between-marks", "if_revision":6, "seconds":.18},
        {"op":"stroke", "id":"second-follow-up", "if_revision":7, "preview":False,
         "points":[[0,50,10,0,90],[31,56,10,.61,90],[168,91,10,0,90]]},
    ]
    cli("serve",source,"--context",requests=[*later,{"op":"quit"}])
    context = cli("context",source,"--action",5)[0]
    output = folder/"stroke-comparison"
    geometry = folder/"move.json"
    geometry.write_text(json.dumps({"op":"move-stroke","by_widths":[0,.25]}))
    original_bytes = source.read_bytes()
    crop = (4,5,88,54)

    def revise(destination, change, head):
        return ("revise-stroke",source,destination,"--at",5,*change,
                "--if-revision-id",head,"--crop",*crop)

    command = (*revise(output,("--edit-file",geometry),context["revision_id"]), "--full", "--progress")
    completed = subprocess.run([sys.executable,str(ROOT/"paint.py"),*map(str,command)],
                               capture_output=True,text=True,check=True)
    result = json.loads(completed.stdout)
    notices = completed.stderr.splitlines()
    assert notices[0]=="Replaying original 0/8" and "Replaying original 8/8" in notices
    assert "Replaying revised 0/8" in notices and "Replaying revised 8/8" in notices
    assert notices[-1]=="Writing native comparisons"
    branch = Path(result["revised_journal"])
    assert json.loads(Path(result["report"]).read_text()) == result
    assert result["parent_revision_id"] == context["selected_action"]["parent_revision_id"]
    assert result["source_revision_id"] == context["revision_id"]
    assert result["history_engine"] == context["history_engine"]
    assert [row["revision"] for row in result["strokes"]] == [5,6,8]
    assert all(not row["after_load_or_wipe"] for row in result["strokes"])
    assert [frame["revision"] for frame in result["frames"]] == [5,8]
    assert all(frame["changed_pixels"]>0 for frame in result["frames"])
    with closing(sqlite3.connect(source)) as a, closing(sqlite3.connect(branch)) as b:
        assert a.execute("SELECT config,engine FROM meta").fetchone() == b.execute("SELECT config,engine FROM meta").fetchone()
        original = a.execute("SELECT * FROM events ORDER BY rev").fetchall()
        revised = b.execute("SELECT * FROM events ORDER BY rev").fetchall()
        assert original[:4] == revised[:4]
        assert [row[2] for row in original[5:]] == [row[2] for row in revised[5:]]
        assert original[4][2] != revised[4][2]
        assert revised[-1][-1] == result["revised_revision_id"]
    for name,session in (("original",source),("revised",branch)):
        path = folder/f"revision-{name}.json"
        cli("export",session,path)
        doc = json.loads(path.read_text())
        frames = {frame["revision"]:frame for frame in result["frames"]}
        with Engine(doc) as brush:
            for at,action in enumerate(doc["actions"],1):
                brush.apply(action)
                if at in frames:
                    frame = frames[at]
                    data = Path(frame["images"][name]).read_bytes()
                    assert data == png(brush.pixels(crop))
                    assert decode_engine_png(Path(frame["images"]["comparison"]).read_bytes())[:2] == (2*crop[2]+8,crop[3])
            assert Path(result["full_images"][name]).read_bytes() == png(brush.pixels())
    assert source.read_bytes() == original_bytes
    receipt = Path(result["report"]).read_bytes()
    invalid = '{"op":"stroke","points":[[0,5,5,0.5,0],[0,12,12,0.6,0]]}'
    for rejected, expected in (
        (command,"destination already exists"),
        (revise(folder/"stale",("--edit-file",geometry),"old-head"),"source revision id differs"),
        (revise(folder/"invalid",("--edit",invalid),context["revision_id"]),"revised replay failed at revision 5"),
    ):
        failed = subprocess.run([sys.executable,str(ROOT/"paint.py"),*map(str,rejected)],
                                capture_output=True,text=True)
        assert failed.returncode==1 and expected in failed.stderr, failed.stderr
    assert Path(result["report"]).read_bytes() == receipt
    assert not any((folder/name).exists() for name in ("invalid","stale"))
    assert not list(folder.glob(".bristle-revision-*"))
    assert source.read_bytes() == original_bytes
    return dict(edited_revision=5,compared_revisions=[5,8],revised_revision_id=result["revised_revision_id"],
                full_images_match=True)


def oil_journal(folder):
    # Compare the leveled studio with its checked-in fast counterpart. Reopen
    # the preceding artist starter separately against its original settings.
    from engine import config_of, default_surface_light, reduce_view
    artist=json.loads((ROOT/"studies/artist-flat.json").read_text())
    study=json.loads((ROOT/"studies/studio-oil.json").read_text())
    study["canvas"]["light"] = default_surface_light()
    study["leveling"] = artist["leveling"]
    study["wet_rework"].pop("pressure_solver")
    study["wet_rework"].pop("buried_optics")
    parent,branch=folder/"blank-oil.sqlite",folder/"oil-fork.sqlite"
    empty=cli("serve",parent,"--oil",requests=[dict(op="quit")])[0]
    assert empty["revision"]==0 and empty["supplied"]==0
    load=dict(study["actions"][0],id="blue",if_revision=0)
    stroke=dict(study["actions"][1],id="pull",if_revision=1)
    cli("serve",parent,requests=[load,dict(op="quit")])
    cli("fork",parent,1,branch)
    last=cli("serve",parent,"--oil",requests=[stroke,dict(op="quit")])[1]
    replay=cli("serve",branch,requests=[stroke,dict(op="observe",view_divisor=4),dict(op="quit")])
    assert replay[1]["revision_id"]==last["revision_id"] and last["revision"]==2
    path=folder/"oil-export.json"
    cli("export",branch,path)
    exported=json.loads(path.read_text())
    assert config_of(exported)==config_of(study) and exported["actions"]==study["actions"][:2]
    assert exported["wet_tip_shape"]=="exterior_fraction"
    assert exported["bundle_contact"]=={"drive":"previous_contact"}
    fast=folder/"oil-fast.sqlite"
    fast_doc=folder/"oil-fast.json"
    crop=[35,40,80,32]
    responses=cli("serve",fast,"--oil-fast",requests=[
        load,stroke,dict(op="observe",crop=crop,view_divisor=2,paint_summary=True),dict(op="quit")])
    report=responses[-2]["paint_summary"]
    assert responses[-2]["revision"]==len(exported["actions"])
    cli("export",fast,fast_doc)
    recipe=json.loads(fast_doc.read_text())
    fast_config = {k: v for k, v in exported.items() if k != "leveling"}
    assert recipe == dict(fast_config, wet_rework=dict(fast_config["wet_rework"], pressure_solver="fast",
                                                      buried_optics="ordered"))
    with Engine(recipe) as fast_brush:
        for action in recipe["actions"]: fast_brush.apply(action)
        cell_heights=fast_brush.surface("amount",crop)
        assert report["positive_cells"]==sum(h>0 for h in cell_heights)
        assert report["native_volume"]==math.fsum(cell_heights)/fast_brush.pixels_per_unit**2
        assert report["native_mobile_volume"]==math.fsum(fast_brush.surface("mobile",crop))/fast_brush.pixels_per_unit**2
    reopened=cli("serve",fast,requests=[dict(op="observe",crop=crop,paint_summary=True),dict(op="quit")])[-2]
    assert reopened["paint_summary"]==report and reopened["revision_id"]==responses[-2]["revision_id"]
    prior = dict(config_of(artist), actions=artist["actions"][:2])
    old_fast = {k: v for k, v in prior.items() if k != "leveling"}
    previous_fast_doc = folder/"prior-oil-fast.json"
    previous_fast_doc.write_text(json.dumps(old_fast))
    previous_fast = folder/"prior-oil-fast.sqlite"
    old_fast_id = cli("serve",previous_fast,"--study",previous_fast_doc,requests=[dict(op="quit")])[0]["revision_id"]
    assert cli("serve",previous_fast,"--oil-fast",requests=[dict(op="quit")])[0]["revision_id"] == old_fast_id
    previous_fast_export = folder/"prior-oil-fast-export.json"
    cli("export",previous_fast,previous_fast_export)
    assert json.loads(previous_fast_export.read_text()) == old_fast
    # Reopening a prior starter with --oil must retain its saved setup.
    previous = {k: v for k, v in prior.items() if k != "bundle_contact"}
    old_file=folder/"prior-flat.json"
    old_file.write_text(json.dumps(previous))
    old_db=folder/"prior-flat.sqlite"
    initial=cli("serve",old_db,"--study",old_file,requests=[dict(op="quit")])[0]
    again=cli("serve",old_db,"--oil",requests=[dict(op="quit")])[0]
    assert initial["revision_id"]==again["revision_id"]
    cli("export",old_db,old_file)
    assert json.loads(old_file.read_bytes())==previous
    for bundle in ("previous_contact",{},{"drive":"other"},
                   {"drive":"previous_contact","rest_seconds":0},{"drive":"previous_contact","rest_seconds":True}):
        try: config_of(dict(exported,bundle_contact=bundle))
        except ValueError: continue
        raise AssertionError("invalid bundle contact accepted")
    earlier=dict(exported)
    earlier.pop("wet_tip_shape")
    with Engine(earlier) as control:
        for action in earlier["actions"]: control.apply(action)
        original=control.pixels()[2]
    with Engine(exported) as brush:
        for action in exported["actions"]: brush.apply(action)
        pixels=brush.pixels()
        assert original!=pixels[2]
        assert png(pixels)==Path(last["image"]).read_bytes()
        assert png(reduce_view(pixels,4))==Path(replay[2]["image"]).read_bytes()
    return dict(empty_revision=empty["revision"],replayed_revision_id=last["revision_id"],
                support=exported["canvas"]["ground_map"]["sample_id"],
                tuft_surface=exported["canvas"]["ground_map"]["tuft_surface"],
                surface_response=exported["canvas"]["ground_map"]["surface_response"],
                wet_tip_shape=exported["wet_tip_shape"],earlier_rgb=digest(original),current_rgb=digest(pixels[2]))


def local_edge_journal(folder):
    load = dict(op="load", brush="flat", color="#9ec9fa", amount=.38, tracer=1, tip_fraction=1,
                coat_fraction=.15, range=[.70,.96])
    far = dict(load, color="#ab4f2b", amount=.95, tracer=0, tip_fraction=0, coat_fraction=0, range=[0,.22])
    pull = dict(op="stroke", brush="flat", points=[
        [0,28,50,.05,90,.85], [28.8,39.5,50,.20,90,.85],
        [460.5,254.7,50,.20,90,.85], [487.1,268,50,0,90,.85],
    ])
    original, branch = folder/"edge.sqlite", folder/"edge-spare-paint.sqlite"
    quit_request = dict(op="quit")
    cli("serve",original,"--oil-fast",requests=[dict(load,id="working-edge",if_revision=0),quit_request])
    cli("fork",original,1,branch)
    mark = cli("serve",original,requests=[dict(pull,id="paint",if_revision=1),quit_request])[1]
    charged, same = cli("serve",branch,requests=[
        dict(far,id="opposite-edge",if_revision=1), dict(pull,id="paint",if_revision=2), quit_request])[1:3]
    assert charged["brushes"]["flat"]["load"] > mark["brushes"]["flat"]["load"]
    assert mark["tracer"]["last_deposited"] > 0
    assert mark["last_stroke"]["deposited"] == same["last_stroke"]["deposited"]
    image_hash = digest(Path(mark["image"]).read_bytes())
    assert image_hash == digest(Path(same["image"]).read_bytes())
    assert max(abs(row["balance_error"]) for row in (mark,same)) < .001
    doc = folder/"edge-export.json"
    cli("export",branch,doc)
    assert json.loads(doc.read_text())["brush_feed"]["light_contact"] == "local"
    replay = cli("render",doc,folder/"edge-replay.png")[0]
    assert replay["image_sha256"] == image_hash
    return dict(deposited=mark["last_stroke"]["deposited"],image_sha256=image_hash,replay_matches=True)


def lift_off_control():
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    assert doc["wet_rework"]["contact_boundary"]=="lift_off"
    # Turn back over fresh paint after an airborne translation and roll.
    points=[[0,125,95,.12,90],[50,128,95,.62,90],[200,155,95,.62,90],
            [240,155,95,0,90],[260,156,96,0,86],[280,157,97,0,82],
            [325,155,96,0,90],[365,155,96,.58,90],[490,125,95,.58,90],[540,121,96,0,90]]
    rows=[]
    for breaks in ([],[3],[4],[6],[3,4,5,6]):
        ends=[0,*breaks,len(points)-1]
        with Engine(doc) as b:
            b.apply(dict(doc["actions"][0],amount=.72,range=[0,.5]))
            b.apply(dict(doc["actions"][3],amount=.72,range=[.5,1]))
            pickup=0
            for lo,hi in zip(ends,ends[1:]):
                segment=[[t-points[lo][0],*pose] for t,*pose in points[lo:hi+1]]
                ticks=[]
                b.apply(dict(op="stroke",brush="flat",points=segment),observer=ticks.append,interval_ms=2)
                assert ticks[0]==0 and ticks[-1]==segment[-1][0]
                assert all(x<y for x,y in zip(ticks,ticks[1:]))
                pickup+=b.stats()["tracer"]["last_picked_up"]
            assert pickup>0
            def snapshot():
                assert abs(b.stats()["balance_error"])<.001
                return [digest(b.pixels()[2]),digest(b.surface("amount")),digest(b.surface("tracer")),
                        digest(b.hair_states("flat"))]
            states=[snapshot()]
            for action in doc["actions"][5:7]:
                b.apply(action)
                states.append(snapshot())
            rows.append((pickup,states))
    assert all(row==rows[0] for row in rows)
    hover=[]
    for intervals in (1,16):
        # Repeated zero poses sample the same motionless 64 ms in flight.
        still=[[240+64*k/intervals,155,95,0,90] for k in range(1,intervals+1)]
        poses=points[:4]+still+[[340,155,95,.58,90],[474,135,95,.58,90],[524,131,96,0,90]]
        with Engine(doc) as b:
            b.apply(doc["actions"][0])
            b.apply(dict(op="stroke",points=poses))
            hover.append((b.stats()["tracer"]["on_brushes"]["flat"],b.pixels()))
    held_diff=abs(hover[0][0]-hover[1][0])
    drift=differences(hover[0][1],hover[1][1])
    assert held_diff<.001 and drift["max_channel_delta"]<=1 and drift["different_pixels"]<.001*b.width*b.height
    return dict(airborne_splits=len(rows)-1,blue_pickup=rows[0][0],return_and_print_hashes=rows[0][1],
                hover_subdivision_blue_difference=held_diff,hover_rgb_drift=drift)


def contact_clock_control(folder):
    doc=json.loads((ROOT/"studies/artist-flat.json").read_text())
    assert doc["pose_sampling"]=="contact_clock"
    doc["brushes"]["flat"]=50
    for dx in (0.,.00001,.01,-.01):
        # An approaching flat followed by a 330 ms slow drift, then a release.
        pts=[[0,129,24,0,0],[100,129,24,.76,0],[430,129+dx,24,.76,0],[562,129+dx,24,0,0]]
        study=dict(doc,actions=[doc["actions"][3],dict(op="stroke",brush="flat",points=pts)])
        with Engine(study) as b:
            b.apply(study["actions"][0])
            snapshots=[]
            clocks=[]
            def record(t):
                clocks.append(t)
                if t in (100,430,562): snapshots.append(b.canvas_amount())
            b.apply(study["actions"][1],observer=record,interval_ms=.1)
            assert len(snapshots)==3 and abs(b.stats()["balance_error"])<.001
        if dx==0:
            reference=snapshots
            times=clocks
        assert clocks==times and max(abs(a-z) for a,z in zip(snapshots,reference))<.003
    # Very long near-stationary contact has bounded sample count and ends on
    # the authored time. Airborne travel cannot produce paint.
    bare=dict(format="bristle-paint/2",canvas=dict(width=48,height=32),brushes=dict(flat=4),
              pose_sampling="contact_clock")
    with Engine(bare) as b:
        times=[]
        b.apply(dict(op="stroke",points=[[0,12,12,.75,0],[3600000,12.00001,12,.75,0]]),
                observer=times.append,interval_ms=.1)
        assert 100<len(times)<250 and times[-1]==3600000 and all(z>a for a,z in zip(times,times[1:]))
    with Engine(bare) as b:
        b.apply(dict(op="load",color="#cc6030",amount=.8))
        b.apply(dict(op="stroke",points=[[0,12,12,0,0],[3600000,12.00001,12,0,0]]))
        assert b.canvas_amount()==0
    study_file=folder/"clock.json"
    study_file.write_text(json.dumps(study))
    parent,branch=folder/"clock-parent.sqlite",folder/"clock-fork.sqlite"
    cli("serve",parent,"--study",study_file,requests=[dict(op="quit")])
    cli("fork",parent,1,branch)
    edit=dict(study["actions"][1],id="press",if_revision=1)
    last=cli("serve",branch,requests=[edit,dict(op="quit")])[1]
    direct=cli("render",study_file,folder/"clock-direct.png")[0]
    assert digest(Path(last["image"]).read_bytes())==direct["image_sha256"]
    return dict(press_hold_release=reference,long_hold_samples=len(times),
                image_sha256=direct["image_sha256"],kernel=NATIVE_ID)


def shaped_release_control(folder):
    from pose_clock import interpolate, read_path, sample, shape_lift

    doc=json.loads((ROOT/"studies/artist-oil.json").read_bytes())
    # A stationary release after an earlier touch, with brush roll and lean.
    pts=[[0,12,20,1,0],[10,15,22,0,0],[20,22,30,.8,175,.2],
         [35,22,30,.8,179,.2],[75,22,30,0,-165,.4],[85,40,30,0,-165,.4]]
    act=dict(op="stroke",brush="flat",points=pts)
    changed,r=shape_lift(act,doc,33,.5)
    assert r["start_ms"]==42 and r["lift_off_ms"]==75
    assert changed["points"][:4]==pts[:4] and changed["points"][-2:]==pts[-2:]
    original=read_path(pts,doc["canvas"])[1]
    times=[p[0] for p in original]
    shaped=read_path(changed["points"],doc["canvas"])[1]
    for p in shaped:
        old=sample(original,times,p[0])
        for k in (0,1,2,4,5):
            assert math.isclose(p[k],old[k],abs_tol=1e-10)
        assert p[3]+1e-10>=old[3]
    assert shape_lift(act,doc,33,1)[0]==act
    split=pts[:4]+[list(interpolate(original[3],original[4],55))]+pts[4:]
    again=read_path(shape_lift(dict(act,points=split),doc,33,.5)[0]["points"],doc["canvas"])[1]
    for t in range(76):
        p1=sample(shaped,[p[0] for p in shaped],t)
        p2=sample(again,[p[0] for p in again],t)
        assert all(math.isclose(x,y,abs_tol=1e-10) for x,y in zip(p1,p2))
    # Compress the original pressure timeline only. Check both a moving
    # corner and a stationary roll, including a wrapped angle and a hover.
    travel=dict(act,points=[*pts[:4],[54,46,36,.51,-172,.12],*pts[4:]])
    for gesture in (act,travel):
        orig_path=read_path(gesture["points"],doc["canvas"])[1]
        orig_times=[p[0] for p in orig_path]
        for exponent in (1.,.5):
            base,_=shape_lift(gesture,doc,33,exponent)
            base_path=read_path(base["points"],doc["canvas"])[1]
            base_times=[p[0] for p in base_path]
            shifted,receipt=shape_lift(gesture,doc,33,exponent,.5)
            assert receipt["release_start_ms"]==58.5
            delayed=read_path(shifted["points"],doc["canvas"])[1]
            delayed_times=[p[0] for p in delayed]
            for t in [j/4 for j in range(341)]:
                geometry=sample(orig_path,orig_times,t)
                current=sample(delayed,delayed_times,t)
                ref=t if t<=42 or t>=75 else max(42,75-2*(75-t))
                expected=sample(base_path,base_times,ref)[3]
                assert math.isclose(current[3],expected,abs_tol=1e-10)
                assert all(math.isclose(current[k],geometry[k],abs_tol=1e-10) for k in (0,1,2,4,5))
    for fraction in (1.,-.1,float("nan"),True):
        try: shape_lift(act,doc,33,1,fraction)
        except ValueError: continue
        raise AssertionError("accepted an invalid pressure hold")
    for path,duration,power in ((pts[:4],33,.5),(pts,0,1),(pts,10,0),(pts[-1:],33,.5)):
        try: shape_lift(dict(act,points=path),doc,duration,power)
        except ValueError: continue
        raise AssertionError("accepted an invalid timed release")
    source=ROOT/"studies/artist-oil.json"
    after=folder/"shaped-lift.json"
    revision=5
    cli("shape-lift",source,after,"--at",revision, "--last-ms",75,"--exponent",.5,"--hold-fraction",.5)
    edited=json.loads(after.read_bytes())
    wanted,receipt=shape_lift(doc["actions"][revision-1],doc,75,.5,.5)
    assert edited==dict(doc,actions=[*doc["actions"][:revision-1],wanted,*doc["actions"][revision:]])
    parent,branch=folder/"shape-parent.sqlite",folder/"shape-branch.sqlite"
    args=dict(op="shape-lift",stroke=doc["actions"][revision-1],last_ms=75,exponent=.5,hold_fraction=.5)
    orig,suggestion,observed,_=cli("serve",parent,"--study",source,requests=[args,dict(op="observe"),dict(op="quit")])
    assert orig["revision_id"]==observed["revision_id"] and suggestion["stroke"]==wanted
    cli("fork",parent,revision-1,branch)
    commands=[dict(action,id=f"shape-{i}",if_revision=i)
              for i,action in enumerate(edited["actions"][revision-1:],revision-1)]
    cli("serve",branch,requests=[*commands,dict(op="quit")])
    replay=cli("serve",branch,requests=[dict(op="quit")])[0]
    direct=cli("render",after,folder/"shaped-lift.png")[0]
    assert digest(Path(replay["image"]).read_bytes())==direct["image_sha256"]
    return dict(**receipt,edited_revision=revision,final_revision=replay["revision"],image_sha256=direct["image_sha256"])


def move_stroke_control(folder):
    from pose_clock import move_stroke

    source = ROOT/"studies/artist-flat.json"
    doc = json.loads(source.read_bytes())
    stroke = doc["actions"][4]
    shift = [.75,.25]
    wanted, receipt = move_stroke(stroke,doc,shift)
    assert receipt["offset_px"] == [45,15]
    assert wanted["points"] == [[ms,x+45,y+15,*tail] for ms,x,y,*tail in stroke["points"]]
    mixed = dict(op="stroke",points=[[0,-3,4,0,190],[17,7,9,1,-179,.3],[28,7,9,0,181]])
    assert json.dumps(move_stroke(mixed,doc,[0.,0.])[0]) == json.dumps(mixed)
    other = dict(doc, brushes={"small":20})
    assert move_stroke(mixed,other,[1,-1])[0]["points"][1] == [17,27,-11,1,-179,.3]
    for bad in ([0], [True,0], [0,float("nan")], [70,-70]):
        try:
            move_stroke(mixed,doc,bad)
        except ValueError:
            continue
        raise AssertionError("invalid stroke offset accepted")

    output = folder/"moved.json"
    cli("move-stroke",source,output,"--at",5,"--by-widths",*shift)
    edited = json.loads(output.read_bytes())
    assert edited == dict(doc,actions=[*doc["actions"][:4],wanted,*doc["actions"][5:]])
    parent,branch = folder/"place-parent.sqlite",folder/"place-edit.sqlite"
    preview = dict(op="move-stroke",stroke=stroke,by_widths=shift)
    initial,proposed,unchanged,_ = cli("serve",parent,"--study",source,
                                      requests=[preview,dict(op="observe"),dict(op="quit")])
    assert proposed["stroke"]==wanted and initial["revision_id"]==unchanged["revision_id"]
    cli("fork",parent,4,branch)
    steps = [dict(a,id=f"place-{i}",if_revision=i) for i,a in enumerate(edited["actions"][4:],4)]
    rows = cli("serve",branch,requests=[*steps,dict(op="observe"),dict(op="quit")])
    deposits = []
    for revision in (5,6,7):
        direct = cli("render",output,folder/"moved.png","--at",revision)[0]
        original = cli("render",source,folder/"prior.png","--at",revision)[0]
        assert direct["tracer"] == rows[revision-4]["tracer"]
        assert abs(direct["balance_error"]) < .003
        def received(reading):
            t = reading["tracer"]
            return t["last_deposited"]-t["last_picked_up"]
        deposits.append([received(original),received(direct)])
    assert all(abs(a-b)>1e-5 for a,b in deposits)
    reopened = cli("serve",branch,requests=[dict(op="quit")])[0]
    final = cli("render",output,folder/"moved.png")[0]
    assert digest(Path(reopened["image"]).read_bytes()) == final["image_sha256"]
    return dict(**receipt, edited_revision=5, original_and_moved_net_donor=deposits,
                final_revision=reopened["revision"], image_sha256=final["image_sha256"])


def pressure_edit_control(folder):
    from pose_clock import set_pressure

    source=ROOT/"studies/artist-flat.json"
    doc=json.loads(source.read_bytes())
    original=doc["actions"][4]
    mixed=dict(op="stroke",points=[[0,3,3,0,175],[50,3,3,.8,-175,.5],
                                    [80,8,9,0,5],[120,12,13,.4,32,.6],[160,20,30,0,32]])
    before=json.dumps(mixed)
    edited,_=set_pressure(mixed,doc,.6)
    expected=[[*point[:3],pressure,*point[4:]] for point,pressure in
              zip(mixed["points"],(0.,.6,0.,.3,0.))]
    assert edited["points"]==expected and json.dumps(mixed)==before
    assert set_pressure(edited,doc,.6)[0]==edited
    air,_=set_pressure(mixed,doc,0)
    assert all(p[3]==0 for p in air["points"]) and set_pressure(air,doc,0)[0]==air
    for action,peak in ((air,.1),(mixed,-.1),(mixed,1.01),(mixed,True),(mixed,float("nan")),
                        (dict(mixed,brush="missing"),.5)):
        try: set_pressure(action,doc,peak)
        except ValueError: continue
        raise AssertionError("invalid pressure edit accepted")

    revised,receipt=set_pressure(original,doc,.31)
    dest=folder/"pressure.json"
    cli("set-pressure",source,dest,"--at",5,"--peak",.31)
    actions=[*doc["actions"][:4],revised,*doc["actions"][5:]]
    assert json.loads(dest.read_bytes())==dict(doc,actions=actions)
    parent,branch=folder/"pressure-parent.sqlite",folder/"pressure-branch.sqlite"
    ready,preview,observation,_=cli("serve",parent,"--study",source,
        requests=[dict(op="set-pressure",stroke=original,peak=.31),dict(op="observe"),dict(op="quit")])
    assert preview["stroke"]==revised and ready["revision_id"]==observation["revision_id"]
    cli("fork",parent,4,branch)
    steps=[dict(a,id=f"pressure-{i}",if_revision=i) for i,a in enumerate(actions[4:],4)]
    rows=cli("serve",branch,requests=[*steps,dict(op="observe"),dict(op="quit")])
    final=cli("render",dest,folder/"pressure.png")[0]
    assert final["image_sha256"]==digest(Path(rows[-2]["image"]).read_bytes())
    return dict(**receipt, image_sha256=final["image_sha256"])


def retime_control(folder):
    from pose_clock import read_path, retime_stroke, sample

    source=ROOT/"studies/artist-flat.json"
    doc=json.loads(source.read_bytes())
    original=doc["actions"][4]
    args=dict(start_ms=250, end_ms=485, speed=.5)
    wanted,receipt=retime_stroke(original,doc,**args)
    assert receipt["new_end_ms"]==720 and receipt["duration_ms"]==770

    # Verify contents of a stop, rotation across 180 degrees, lean, an
    # airborne segment, and both new boundary knots on the original clock.
    mixed=dict(op="stroke",points=[[0,1,2,.7,175],[100,1,2,.7,-175,.5],
                                    [180,35,26,0,5,1],[250,42,32,0,32]])
    path=read_path(mixed["points"],doc["canvas"])[1]
    for start,stop,speed in ((40,222,3.),(0,250,.25),(100,180,1.)):
        action,_=retime_stroke(mixed,doc,start,stop,speed)
        changed=read_path(action["points"],doc["canvas"])[1]
        for t in range(251):
            mapped=min(t,start)+max(0,min(t,stop)-start)/speed+max(0,t-stop)
            a=sample(path,[p[0] for p in path],t)
            b=sample(changed,[p[0] for p in changed],mapped)
            assert all(math.isclose(x,y,abs_tol=1e-9) for x,y in zip(a[1:],b[1:]))
    assert retime_stroke(mixed,doc,35,140,1)[0]==mixed
    for bad in ((30,30,1),(0,251,1),(5,100,0),(5,100,-1),(5,100,1e-15),(5,100,1e30)):
        try: retime_stroke(mixed,doc,*bad)
        except ValueError: continue
        raise AssertionError("invalid retiming accepted")

    after=folder/"retimed.json"
    cli("retime",source,after,"--at",5,"--start-ms",250,"--end-ms",485,"--speed",.5)
    edited=json.loads(after.read_bytes())
    assert edited==dict(doc,actions=[*doc["actions"][:4],wanted,*doc["actions"][5:]])
    parent,branch=folder/"speed-parent.sqlite",folder/"speed-branch.sqlite"
    preview=dict(op="retime",stroke=original,**args)
    prior,suggestion,observed,_=cli("serve",parent,"--study",source,
                                     requests=[preview,dict(op="observe"),dict(op="quit")])
    assert prior["revision_id"]==observed["revision_id"] and suggestion["stroke"]==wanted
    cli("fork",parent,4,branch)
    steps=[dict(a,id=f"retime-{i}",if_revision=i) for i,a in enumerate(edited["actions"][4:],4)]
    rows=cli("serve",branch,requests=[*steps,dict(op="observe"),dict(op="quit")])
    final=cli("render",after,folder/"retimed.png")[0]
    assert final["image_sha256"]==digest(Path(rows[-2]["image"]).read_bytes())
    return dict(**receipt, edited_revision=5, final_revision=rows[-2]["revision"],
                image_sha256=final["image_sha256"])


def taper_control(folder):
    from measurement import region_mass
    from pose_clock import taper_stroke

    config = {"canvas": {"width": 100, "height": 100}, "brushes": {"flat": 10}}
    points = [[0,0,1,0,170,0], [5,5,1,1,175,0], [10,10,1,0,180,0],
              [20,20,1,0,170,0], [25,25,1,1,170,0], [45,45,1,1,-170,.4],
              [50,50,1,0,-165,.5], [55,70,1,0,-160,.5]]
    act = dict(op="stroke", points=points)
    prepared, receipt = taper_stroke(act, config, 1)
    revised = prepared["points"]
    assert revised[:5] == points[:5] and revised[-2:] == points[-2:]
    assert all(math.isclose(a,b,abs_tol=1e-12) for a,b in zip(revised[5], [40,40,1,1,-175,.3]))
    assert revised[6][3] == .5 and receipt["lift_off_ms"] == 50
    assert taper_stroke(prepared,config,1)[0] == prepared
    for scale in (2,4):
        scaled = dict(op="stroke",points=[[t,x*scale,y*scale,p,r,l] for t,x,y,p,r,l in points])
        scaled_config = {"canvas": {"width": 100*scale, "height": 100*scale}, "brushes": {"flat": 10*scale}}
        out,_ = taper_stroke(scaled,scaled_config,1)
        assert out["points"] == [[t,x*scale,y*scale,p,r,l] for t,x,y,p,r,l in revised]
    for invalid, widths in ((act,0), (dict(op="stroke", points=points[:1]),1),
                            (dict(op="stroke",points=[[0,1,1,1,0],[1,1,1,0,0]]),1)):
        try:
            taper_stroke(invalid,config,widths)
        except ValueError:
            continue
        raise AssertionError("expected invalid taper input to be rejected")

    source = ROOT/"outputs/paint-physics/evidence/pressure-rim/pressure/enabled.json"
    doc = json.loads(source.read_bytes())
    edit_at = 10
    revised_path = folder/"lift.json"
    cli("taper",source,revised_path,"--at",edit_at,"--widths",.35,"--from-pressure",.85)
    edited = json.loads(revised_path.read_bytes())
    expected,_ = taper_stroke(doc["actions"][edit_at-1],doc,.35,.85)
    assert expected != doc["actions"][edit_at-1]
    assert edited == dict(doc, actions=[*doc["actions"][:edit_at-1],expected,*doc["actions"][edit_at:]])
    journal, branch = folder/"lift-parent.sqlite", folder/"lift-edited.sqlite"
    prepare = dict(op="taper",stroke=doc["actions"][edit_at-1],widths=.35,from_pressure=.85)
    original, suggestion, observed, _ = cli("serve",journal,"--study",source,
        requests=[prepare,dict(op="observe"),dict(op="quit")])
    assert suggestion["stroke"] == expected and observed["revision_id"] == original["revision_id"]
    cli("fork",journal,edit_at-1,branch)
    requests = [dict(a,id=f"taper-{i}",if_revision=i) for i,a in enumerate(edited["actions"][edit_at-1:],edit_at-1)]
    replay = cli("serve",branch,requests=[*requests,requests[-1],dict(op="weigh"),dict(op="quit")])
    assert replay[-3]["repeated"]
    weight = replay[-2]
    assert max(map(abs,weight["balance_error"].values())) < .0003
    restarted = cli("serve",branch,requests=[dict(op="quit")])[0]
    direct = cli("render",revised_path,folder/"lift-replay.png")[0]
    assert digest(Path(restarted["image"]).read_bytes()) == direct["image_sha256"]
    landings = {}
    for label, trial in (("original",doc),("tapered",edited)):
        with Engine(trial) as brush:
            for action in trial["actions"]:
                brush.apply(action)
            landings[label] = [region_mass(brush,[left,0,150,150])["donor_mg"] for left in (200,400)]
            whole = region_mass(brush,None)
            assert abs(whole["donor_mg"]-brush.weigh()["on_canvas"]["donor_mg"]) < .00001
    assert min(landings["tapered"]) > 0 and landings["original"] != landings["tapered"]
    return dict(fork_revision=edit_at-1, edited_revision=edit_at, final_revision=restarted["revision"],
                image_sha256=direct["image_sha256"], balance_mg=weight["balance_error"],
                two_clean_prints_donor_mg=landings, geometry_scales=[1,2,4])


def orientation_control(folder):
    from orientation import orient_stroke

    # Cross the angle wrap, reverse, then accumulate a full revolution.
    angles = [170,-170,150,-100,10,120,-130]
    source = dict(op="stroke",points=[[i*20,i+1,10,.6,a,.3] for i,a in enumerate(angles)])
    cfg = dict(canvas=dict(width=32,height=32),brushes=dict(flat=10))
    expected = [170,180,160,215,270,325,380]
    revised,receipt = orient_stroke(source,cfg,.5)
    assert [r[4] for r in revised["points"]]==expected
    assert all(r[:4]+r[5:]==o[:4]+o[5:] for r,o in zip(revised["points"],source["points"]))
    assert orient_stroke(source,cfg,1)[0]==source
    assert [p[4] for p in orient_stroke(source,cfg,0)[0]["points"]]==[170]*len(angles)
    for bad in (-.01,1.1,True,float("nan")):
        try:
            orient_stroke(source,cfg,bad)
        except ValueError:
            continue
        raise AssertionError("invalid rotation fraction accepted")
    doc = dict(format="bristle-paint/1", **cfg, actions=[dict(op="load",brush="flat",color="#1645af"),source])
    study,output = folder/"turn.json",folder/"edited-turn.json"
    study.write_text(json.dumps(doc))
    cli("orient",study,output,"--rotation-fraction",.5)
    assert json.loads(output.read_text())==dict(doc, actions=[doc["actions"][0],revised])
    before,edit,after,_ = cli("serve",folder/"turn.sqlite","--study",study,
        requests=[dict(op="orient",stroke=source,rotation_fraction=.5),dict(op="observe"),dict(op="quit")])
    assert edit["stroke"]==revised and before["revision_id"]==after["revision_id"]
    return receipt


def turn_lift_control(folder):
    from orientation import turn_lift_stroke
    from pose_clock import read_path

    cfg = dict(canvas=dict(width=90,height=32), brushes=dict(flat=10))
    # The first contact and flight precede a second contact, then an airborne exit.
    source = dict(op="stroke",points=[[0,4,16,.3,0],[10,8,16,0,0],[20,20,16,0,0],
                                      [40,40,16,.7,170],[60,60,16,0,-80],[70,70,16,0,-80]])
    revised, receipt = turn_lift_stroke(source,cfg,1,150)
    _,path,_ = read_path(revised["points"],cfg["canvas"])
    assert path[-2][4]==430 and path[-1][4]==430
    assert revised["points"][:4] == source["points"][:4]
    boundary=next(row for row in path if row[0]==50)
    assert boundary[1:5]==(50,16,.35,225)
    assert all(len(row)==5 for row in revised["points"])
    assert turn_lift_stroke(source,cfg,1,0)[0]==source
    for i in range(1,len(path)):
        assert abs(path[i][4]-path[i-1][4])<=179
    prefix = dict(op="stroke",points=[[0,4,16,.3,620,.3],[10,8,16,0,800,.3],
                                      [20,20,16,0,620,.1],[40,40,16,.7,670,0],[60,60,16,0,710,.4]])
    turned,_=turn_lift_stroke(prefix,cfg,1,90)
    assert turned["points"][:4]==prefix["points"][:4] and turned["points"][-1][5]==.4
    negative,_=turn_lift_stroke(source,cfg,100,-180)
    _,negative_path,_=read_path(negative["points"],cfg["canvas"])
    assert negative_path[-1][4]==100
    study,output=folder/"turn-at-lift.json",folder/"edited-lift.json"
    doc=dict(format="bristle-paint/1",**cfg,actions=[dict(op="load",color="#1645af"),source])
    study.write_text(json.dumps(doc))
    cli("turn-lift",study,output,"--widths",1,"--degrees",150)
    assert json.loads(output.read_text())["actions"][-1]==revised
    before,edit,after,_=cli("serve",folder/"finish.sqlite","--study",study,
        requests=[dict(op="turn-lift",stroke=source,widths=1,degrees=150),dict(op="observe"),dict(op="quit")])
    assert edit["stroke"]==revised and before["revision_id"]==after["revision_id"]
    return receipt


def tip_profile_control(folder):
    from engine import HAIR_FIELDS, config_of
    from material_grid import regrid

    ground = dict(sample_id="level plane",width=1,height=1,pitch_mm=[6.4,6.4],
                  mm_per_unit=.2,full_indent_um=500,paint_unit_um=40,datum_um=0,
                  height_um_f32le="AAAAAA==")
    cfg = dict(format="bristle-paint/1",canvas=dict(width=32,height=32,ground_map=ground),
               brushes=dict(flat=10,other=9),seed=3)
    knots=[[0,-50],[.5,50],[1,150]]
    probe = dict(op="stroke", points=[[0,16,16,.1,0],[10,17,16,.1,0]])
    doc = dict(cfg,tip_recession_um={"flat":knots},actions=[probe])
    counts = []
    for scale in (1,2,4):
        scaled=regrid(doc,scale)
        with Engine(scaled) as brush, Engine(regrid(cfg,scale)) as plain:
            assert brush.tip_profile("other")==plain.tip_profile("other")
            profile=brush.tip_profile("flat")
            expected=[i for i,(u,h) in enumerate(profile) if -50+200*u < 50.]
            assert all(abs(h-(-50+200*u))<1e-5 for u,h in profile)
            seen = []
            def sample(ms):
                contacts = brush.hair_states("flat")[4::len(HAIR_FIELDS)]
                seen.append([i for i,contact in enumerate(contacts) if contact==1])
            brush.apply(scaled["actions"][0],observer=sample,interval_ms=1)
            assert seen and all(row==expected for row in seen)
            counts.append(len(expected))
    assert len(set(counts))==1
    for invalid in ([[.1,0],[1,2]], [[0,0],[0,2],[1,0]], [[0,0],[1,float("nan")]]):
        try:
            config_of(dict(doc,tip_recession_um={"flat":invalid}))
        except ValueError:
            continue
        raise AssertionError("invalid tip profile accepted")
    saved=folder/"tip-profile.json"
    saved.write_text(json.dumps(doc))
    listed=cli("inventory",saved,"--brush","flat","--tip-profile")[0]["tip_recession_um"]
    state,reading,_=cli("serve",folder/"tip-profile.sqlite","--study",saved,
        requests=[dict(op="inventory",brush="flat",tip_profile=True),dict(op="quit")])
    assert reading["tip_recession_um"]==listed
    assert state["revision_id"]==reading["revision_id"]
    with Engine(dict(doc,tip_recession_um=listed)) as restored, Engine(doc) as original:
        assert restored.tip_profile("flat")==original.tip_profile("flat")
    return dict(pressing_by_scale=counts, sampled_hairs=len(profile),profile_roundtrip=True)


def bend_replay(folder):
    from bend_memory import controls, study
    from engine import config_of
    doc = study(3,10.5,1,1.25,scale=2)
    for value in ({"unknown":1}, {"flat":-1}, {"flat":float("nan")}, {}):
        try:
            config_of(dict(doc,retained_bend_mm=value))
        except ValueError:
            continue
        raise AssertionError("invalid residual bend accepted")
    checks = controls()
    saved = folder/"bent.json"
    saved.write_text(json.dumps(doc))
    parent, fork = folder/"bend.sqlite", folder/"bend-fork.sqlite"
    quit_request = {"op":"quit"}
    original = cli("serve",parent,"--study",saved,requests=[{"op":"observe"},quit_request])[1]
    cli("fork",parent,1,fork)
    remaining = [dict(action,id=f"stamp-{i}",if_revision=i) for i,action in enumerate(doc["actions"][1:],1)]
    restored = cli("serve",fork,requests=[*remaining, {"op":"observe"},quit_request])[-2]
    assert original["revision_id"]==restored["revision_id"]
    assert Path(original["image"]).read_bytes()==Path(restored["image"]).read_bytes()
    expected = cli("render",saved,folder/"bent-print.png")[0]
    assert expected["image_sha256"]==digest(Path(restored["image"]).read_bytes())
    return dict(print_half_offsets_mm={k:r["print_mm"] for k,r in checks.items()},
                fork_after_conditioning=1, revision_id=restored["revision_id"], image_sha256=expected["image_sha256"])


def transverse_inventory(folder):
    source = ROOT/"outputs/paint-physics/evidence/pressure-rim/pressure/enabled.json"
    doc = json.loads(source.read_bytes())
    # Begin with one side of a clean tuft carrying tagged paint and a
    # different mass density for each paint. Exercise empty bins and idle feed.
    doc["charge_calibration"]["base_density_mg_per_mm3"] = 1.1
    doc["charge_calibration"]["donor_density_mg_per_mm3"] = 1.8
    base = dict(op="load",brush="receiver",mass_mg=.4,tip_fraction=.8,coat_fraction=.1)
    doc["actions"] = [dict(base,range=[0,.45],tracer=1,color="#1338ba"),
                      dict(base,range=[.55,1],tracer=0,color="#e3684b"),
                      dict(op="wait",seconds=.2)]
    study = folder/"banded.json"
    study.write_text(json.dumps(doc))
    brush = "receiver"
    public = cli("inventory",study,"--brush",brush,"--bins",2)[0]
    halves = public["across"]
    assert abs(halves[0]["total"]["donor_mg"]-.4)<1e-5 and halves[1]["total"]["donor_mg"]==0
    assert abs(halves[1]["total"]["base_mg"]-.4)<1e-5 and abs(halves[0]["total"]["base_mg"])<1e-7
    session = folder/"bands.sqlite"
    rows = cli("serve",session,"--study",study,requests=[
        dict(op="inventory",brush=brush,bins=2),dict(op="inventory",brush=brush,bins=128),
        dict(op="inventory",brush=brush),dict(op="observe"),dict(op="quit")])
    assert dict(ok=True,**public)==rows[1]
    assert all(row["revision_id"]==public["revision_id"] for row in rows[:5])
    assert "across" not in rows[3]
    assert rows[1]["stores"]==rows[2]["stores"]==rows[3]["stores"]
    for count,bands in ((2,halves),(128,rows[2]["across"])):
        assert len(bands)==count
        for name,store in public["stores"].items():
            for key,value in store.items():
                assert math.isclose(math.fsum(b["stores"][name][key] for b in bands),value,abs_tol=1e-10)
    assert any(b["hairs"]==0 for b in rows[2]["across"])
    return dict(brush=brush, fractions=[b["range"] for b in halves],
                total_mg=[b["total"]["total_mg"] for b in halves], donor_mg=[b["total"]["donor_mg"] for b in halves])


def two_paint_load(folder):
    from film_view import FilmView
    palette = ROOT/"outputs/paint-physics/evidence/flick-optics/lapis-and-lake.json"
    doc = dict(format="bristle-paint/1", canvas=dict(width=48,height=32), brushes={"flat":8},
               charge_calibration=dict(mm_per_unit=.1,paint_unit_um=40,base_density_mg_per_mm3=1.,
                                       donor_density_mg_per_mm3=2.), seed=7)
    base, donor = "#dea6ab", "#212647"
    stroke = dict(op="stroke",brush="flat",points=[[0,5,10,.8,90],[140,42,18,.5,72]])
    load = dict(op="load",brush="flat",mode="topup",amount=.4,color=base)
    def render(loads):
        with Engine(doc) as brush:
            film = FilmView(brush,palette,loads)
            for action in [*loads,stroke]:
                brush.apply(action)
            return brush.pixels()[2],film.pixels()[2]
    for fraction,paint in ((0,base),(1,donor)):
        assert render([dict(load,tracer=fraction,color=paint)]) == render([
            dict(load,tracer=fraction,donor_color=donor)])
    mix = dict(load,donor_color=donor,tracer=.5)
    premixed = render([mix])
    sequential = render([dict(load,amount=.2,tracer=0),dict(load,amount=.2,tracer=1,color=donor)])
    for a,b in zip(premixed,sequential):
        assert max(abs(x-y) for x,y in zip(a,b)) <= 1
    with Engine(doc) as brush:
        for invalid in (dict(load,donor_color=donor),dict(mix,tracer=-.1),dict(mix,donor_color="bad")):
            try:
                brush.apply(invalid)
            except ValueError:
                pass
            else:
                raise AssertionError("invalid two-paint charge accepted")
        assert brush.weigh()["supplied"]["total_mg"] == 0
        for invalid in (dict(load,tracer=.5),dict(mix,color=donor,donor_color=base)):
            try:
                FilmView(brush,palette,[invalid])
            except ValueError:
                pass
            else:
                raise AssertionError("ambiguous optical pair accepted")
        weighed=dict(mix,mass_mg=.01)
        del weighed["amount"]
        brush.apply(weighed)
        held=brush.weigh()["brushes"]["flat"]
        assert abs(held["total_mg"]-.01)<1e-7 and abs(held["donor_mg"]-.01*2/3)<1e-7
    source, parent, fork = folder/"two-paint.json",folder/"two-paint.sqlite",folder/"two-paint-fork.sqlite"
    source.write_text(json.dumps(dict(doc,actions=[mix,stroke])))
    cli("serve",parent,"--study",source,requests=[dict(op="quit")])
    cli("fork",parent,1,fork)
    restored=cli("serve",fork,requests=[dict(stroke,id="pull"),dict(op="observe"),dict(op="quit")])[-2]
    assert decode_engine_png(Path(restored["image"]).read_bytes())[2]==premixed[0]
    image=folder/"two-paint-film.png"
    cli("render",source,image,"--film-palette",palette)
    assert decode_engine_png(image.read_bytes())[2]==premixed[1]
    return dict(weighed_mix=held, native_rgb_sha256=digest(premixed[0]), film_rgb_sha256=digest(premixed[1]))


def canvas_origin_control(folder):
    from carry import follow
    doc = dict(format="bristle-paint/2", canvas=dict(width=64, height=40),
               brushes={"flat": 9, "other": 7}, open_seconds=60,
               wet_rework=dict(full_contact_depth=.6),
               charge_calibration=dict(mm_per_unit=.1, paint_unit_um=40,
                                       base_density_mg_per_mm3=1.1, donor_density_mg_per_mm3=1.8))
    load = dict(op="load", brush="flat", amount=.8, color="#b64e39", donor_color="#344c89")
    pull = dict(op="stroke", brush="flat", points=[[0, 6, 19, .8, 90], [240, 55, 19, .7, 90]])
    reload = dict(op="load", brush="flat", color=load["color"], donor_color=load["donor_color"],
                  tracer=.75, mass_mg=.002, mode="topup")
    actions = [dict(load, tracer=.2), pull, dict(load, tracer=.85), pull, dict(op="wait", seconds=15),
               dict(pull, brush="other"), reload, pull, dict(op="wait", seconds=13),
               dict(op="wipe", brush="other", fraction=.4), dict(op="wipe", brush="flat")]
    doc["actions"] = actions
    after = 5
    rect = (0, 0, 64, 40)
    parts = [(0, 0, 64, 19), (0, 19, 64, 21)]
    outputs = [follow(doc, after, None, crop, rect) for crop in (rect, *parts)]
    with Engine(doc) as plain, Engine(doc) as shadow:
        for i, action in enumerate(actions, 1):
            plain.apply(action)
            shadow.apply(action)
            if i == after:
                labels = plain.surface("tracer")
                amounts = plain.surface("amount")
                assert sum(plain.surface("bound")) > 0
                for result, (_, y, width, height) in zip(outputs, [rect, *parts]):
                    marked = result["stages"][0]["marked"]
                    region = slice(y * width, (y + height) * width)
                    assert abs(marked["native_volume"] - math.fsum(amounts[region])) < 1e-5
                    assert abs(marked["native_tagged_volume"] - math.fsum(labels[region])) < 1e-5
                assert shadow.lib.bp_begin_origin(shadow.handle, *parts[0], False)
            assert plain.pixels() == shadow.pixels()
            for field in ("amount", "mobile", "bound"):
                assert plain.surface(field) == shadow.surface(field)
        assert outputs[0]["stages"][1]["on_brushes"]["other"]["mass_mg"] > 0
    for whole, top, bottom in zip(*(result["stages"] for result in outputs)):
        for key in ("on_canvas", "in_receiver", "wiped", "marked", "picked_up", "deposited", *doc["brushes"]):
            group = [s["on_brushes"] if key in doc["brushes"] else s for s in (whole, top, bottom)]
            if key in group[0]:
                total, a, b = [g[key] for g in group]
                for unit in total:
                    assert math.isclose(total[unit], a[unit]+b[unit], rel_tol=3e-6, abs_tol=1e-6)
        for name in doc["brushes"]:
            for unit, total in whole["on_brushes"][name].items():
                stock = whole["brush_stores"][name]
                assert math.isclose(total, sum(v[unit] for v in stock.values()), rel_tol=1e-6, abs_tol=1e-8)
        assert abs(whole["balance_error"]["native_volume"]) < 2e-7 * whole["marked"]["native_volume"]
    assert follow(doc, 0, len(actions), None, None)["stages"][-1]["on_canvas"]["native_volume"] == 0
    source, journal, fork = (folder/n for n in ("origin.json", "origin.sqlite", "origin-fork.sqlite"))
    source.write_text(json.dumps(doc))
    query = dict(op="carry", after=after, source=list(parts[0]), at=8, routes=True)
    expected = cli("carry", source, "--after", after, "--at", 8, "--source", *parts[0], "--routes")[0]
    regular = follow(doc, after, 8, parts[0])
    for ordinary, observed in zip(regular["stages"], expected["stages"]):
        assert ordinary == {k: v for k, v in observed.items() if k != "routes"}
        if observed["op"] == "stroke":
            routes = observed["routes"]
            for unit in observed["deposited"]:
                outgoing = sum(q[unit] for k, q in routes.items() if k != "pickup")
                assert math.isclose(outgoing, observed["deposited"][unit], rel_tol=3e-6, abs_tol=1e-7)
                assert math.isclose(routes["pickup"][unit], observed["picked_up"][unit], rel_tol=3e-6, abs_tol=1e-7)
    _, before, actual, later, _ = cli("serve", journal, "--study", source,
                                   requests=[dict(op="observe"), query, dict(op="observe"), dict(op="quit")])
    assert before == later
    assert all(actual[k] == v for k, v in expected.items())
    cli("fork", journal, 8, fork)
    again = cli("serve", fork, requests=[query, dict(op="quit")])[-2]
    assert all(again[k] == v for k, v in expected.items())
    # Use a brush that already holds mixed paint, mark it one store at a time,
    # then follow it through a second brush's pass, a fresh top-up and wipes.
    with Engine(doc) as brush:
        for event in actions[:after]:
            brush.apply(event)
        stocks=brush.brush_inventory("flat")["stores"]
    for store, inventory in stocks.items():
        series=follow(doc,after,brush_store=["flat",store],routes=True)["stages"]
        initial=series[0]["marked"]
        assert series[0]["on_canvas"]["native_volume"]==0
        assert series[0]["on_brushes"]["other"]["native_volume"]==0
        for key in ("native_volume","native_tagged_volume"):
            field="native_volume" if key=="native_volume" else "native_donor_volume"
            assert math.isclose(initial[key],inventory[field],rel_tol=1e-6,abs_tol=1e-7)
            for stage in series:
                assert abs(stage["balance_error"][key])<1e-6*max(1,initial[key])
                if "routes" in stage:
                    outgoing=sum(q[key] for k,q in stage["routes"].items() if k!="pickup")
                    assert math.isclose(outgoing,stage["deposited"][key],rel_tol=3e-6,abs_tol=1e-7)
    query=dict(op="carry",after=after,at=8,brush_store=["flat","tip"],routes=True)
    response=cli("carry",source,"--after",after,"--at",8,"--brush-store","flat","tip","--routes")[0]
    _,before,measured,later,_=cli("serve",fork,requests=[dict(op="observe"),query,dict(op="observe"),dict(op="quit")])
    assert before==later and all(measured[k]==v for k,v in response.items())
    assert response["source_xywh"] is None and response["brush_store"]==query["brush_store"]
    assert response["stages"][0]["marked"]["native_tagged_volume"]>0
    assert response["stages"][-1]["deposited"]["native_volume"]>0
    return dict(revision_id=expected["revision_id"], marked=outputs[0]["stages"][0]["marked"],
                peak_native_balance_error=max(abs(s["balance_error"]["native_volume"]) for s in outputs[0]["stages"]))


def check_physical_backings(folder, path, palette, bundle):
    from backings import linear
    from finite_film import Material

    data = json.loads(palette.read_text())
    scale = json.loads(path.read_text())["charge_calibration"]["paint_unit_um"]
    material = Material(data,*data["native_pair"])
    w,_,offsets,amounts,tags = read_stack(bundle)
    crop = (7,8,19,11)
    backed = folder/"physical-backing.zip"
    observation = cli("backings",path,backed,"--crop",*crop,"--film-palette",palette)[0]
    session = folder/"um-session.sqlite"
    query = dict(op="backings",crop=crop,film_palette=data)
    replies = cli("serve",session,"--study",path,requests=[query,dict(op="backings",crop=crop),query,dict(op="quit")])
    assert Path(replies[1]["measurement"]).read_bytes()==backed.read_bytes()
    assert replies[1]["measurement"]!=replies[2]["measurement"]
    assert replies[3]==replies[1]
    with zipfile.ZipFile(backed) as bundle_file:
        meta=json.loads(bundle_file.read("metadata.json"))
        assert replies[1]["window"]==observation["window"]==meta["window"]
        window=meta["window"]
        assert window["sites"]==window["defined_ratios"]==crop[2]*crop[3]
        cells=[y*w+x for y in range(crop[1],crop[1]+crop[3]) for x in range(crop[0],crop[0]+crop[2])]
        mean_um=scale*sum(sum(amounts[offsets[i]:offsets[i+1]]) for i in cells)/len(cells)
        assert abs(mean_um-window["mean_thickness_um"])<1e-4
        assert meta["film_palette_sha256"]==digest(bundle_file.read("film-palette.json"))
        assert json.loads(bundle_file.read("film-palette.json"))==data and meta["paint_unit_um"]==scale
        signals = {}
        for arm in ("dark","light"):
            signals[arm] = []
            _,_,bare_rgb=decode_engine_png(bundle_file.read(arm+"-bare.png"))
            pixels=bytearray()
            for index, cell in enumerate(cells):
                rgb = [linear(v) for v in bare_rgb[3*index:3*index+3]]
                for j in range(offsets[cell],offsets[cell+1]):
                    rgb = material.coat(rgb,min(1,tags[j]/amounts[j]),scale*amounts[j])
                pixels.extend(material.rgb(rgb))
                signals[arm].append(sum(wt*v for wt,v in zip((.2126,.7152,.0722),rgb)))
            assert pixels==decode_engine_png(bundle_file.read(arm+"-coated.png"))[2]
        count=crop[2]*crop[3]
        ratios=struct.unpack(f"<{count}f",bundle_file.read("contrast_ratio.npy")[-4*count:])
        expected=[b/w for b,w in zip(signals["dark"],signals["light"])]
        assert max(abs(a-b) for a,b in zip(ratios,expected))<2e-7
        assert window["fraction_below_ratio_098"]==sum(v<.98 for v in ratios)/count


def physical_paint_depth(folder):
    from backings import linear
    from film_view import FilmView
    from finite_film import Material, project
    from measurement import npy_header
    from paint import measure

    palette = ROOT/"outputs/paint-physics/evidence/brush-hiding/dry-neutral.json"
    data = json.loads(palette.read_text())
    names = data["native_pair"]
    donor, base = [data["paints"][k]["load_color"] for k in names]
    material = Material(data,*names)
    doc = dict(format="bristle-paint/2",canvas=dict(width=48,height=32),brushes={"flat":8},
               actions=[dict(op="load",brush="flat",color=base,donor_color=donor,tracer=.35,amount=.8),
                        dict(op="stroke",brush="flat",points=[[0,4,12,.8,90],[100,40,15,.6,85]])])
    with Engine(doc) as e:
        try:
            FilmView(e,palette,doc["actions"])
        except ValueError as exc:
            assert "paint_unit_um" in str(exc)
        else:
            raise AssertionError("accepted unscaled physical paint")
    hashes = {}
    for scale in (20,80):
        d = dict(doc,charge_calibration=dict(mm_per_unit=.1,paint_unit_um=scale,base_density_mg_per_mm3=1.))
        path,bundle = folder/"um.json",folder/"um.zip"
        path.write_text(json.dumps(d))
        with Engine(d) as e:
            bare = e.pixels(albedo=True)[2]
        measure(d,bundle,layers=True)
        w,h,offsets,amounts,tags = read_stack(bundle)
        live, card = folder/"live-um.png",folder/"card-um.png"
        cli("render",path,live,"--film-palette",palette)
        reply = cli("film",bundle,palette,card,"--pair",*names)[0]
        assert reply["paint_unit_um"]==scale
        for result,stock in ((live,True),(card,False)):
            pixels = bytearray()
            for cell,(start,end) in enumerate(zip(offsets,offsets[1:])):
                rgb = [linear(v) for v in bare[3*cell:3*cell+3]] if stock else data["backings"]["white"]
                for j in range(start,end):
                    rgb = material.coat(rgb,min(1,tags[j]/amounts[j]),scale*amounts[j])
                pixels.extend(material.rgb(rgb))
            if stock:
                with Engine(d) as canvas:
                    for action in d["actions"]:
                        canvas.apply(action)
                    # The public film render lights the independently calculated diffuse film.
                    lit = canvas.illuminate(bytes(pixels), canvas.current_light())
                    assert lit != pixels
                    pixels = lit
            assert (w,h,pixels)==decode_engine_png(result.read_bytes())
        # The same physical stack can be recorded at half the micrometres per unit.
        scaled = folder/"um-rescaled.zip"
        with zipfile.ZipFile(bundle) as src, zipfile.ZipFile(scaled,"w") as dest:
            for key in ("layer_offsets","layer_amount","layer_donor"):
                raw = src.read(key+".npy")
                if key != "layer_offsets":
                    vals = [2*v for v in (amounts if key=="layer_amount" else tags)]
                    raw = npy_header("<f8",(len(vals),)) + struct.pack(f"<{len(vals)}d",*vals)
                dest.writestr(key+".npy",raw)
            meta = json.loads(src.read("metadata.json"))
            del meta["charge_calibration"]
            meta["ground_map"] = dict(paint_unit_um=scale/2)
            dest.writestr("metadata.json",json.dumps(meta))
        for order in ("deposited","reversed","premixed"):
            a,b = folder/"scaled-a.png",folder/"scaled-b.png"
            project(bundle,palette,a,names,order=order)
            project(scaled,palette,b,names,order=order)
            assert a.read_bytes()==b.read_bytes()
        hashes[scale] = digest(live.read_bytes())
    assert hashes[20]!=hashes[80]
    check_physical_backings(folder,path,palette,bundle)
    return hashes


def material_views(folder):
    from engine import config_of, reduce_view
    from material_grid import regrid
    # Equal amounts of black and white mix to 188 in sRGB. The partial block
    # at the right contains just the blue material pixel.
    mixed = reduce_view((3, 1, bytearray([0,0,0,255,255,255,0,0,255])), 2)
    assert mixed == (2, 1, bytes([188,188,188,0,0,255]))
    base = dict(format="bristle-paint/1", canvas=dict(width=37,height=21),
                seed=19, brushes={"flat":5}, actions=[
                    dict(op="load", brush="flat", color="#0e48f6", tracer=1, amount=.7),
                    dict(op="stroke", brush="flat", points=[[0,-1,8,.7,60,.2],[120,28,12,.1,41,-.2]])])
    assert json.dumps(regrid(base,1)) == json.dumps(base)
    shared = dict(base, actions=[*base["actions"], base["actions"][1]])
    same_gesture_twice = regrid(shared, 8)
    assert same_gesture_twice == regrid(json.loads(json.dumps(shared)), 8)
    restored = regrid(same_gesture_twice, 1)
    assert restored["actions"] == shared["actions"]
    assert restored["canvas"] == dict(shared["canvas"], pixels_per_unit=1)
    source, fine = folder/"coarse.json", folder/"fine.json"
    source.write_text(json.dumps(base))
    cli("regrid", source, fine, "--pixels-per-unit", 8)
    study = json.loads(fine.read_text())
    assert study["actions"][0] == base["actions"][0]
    assert regrid(study,1)["actions"] == base["actions"]
    assert study["canvas"]["width"]==296 and study["brushes"]["flat"]==40
    frame, motion = folder/"reduced-frames", folder/"reduced-motion"
    rendered = cli("render",fine,folder/"reduced.png","--view-divisor",8,"--frames",frame,
                   "--motion",motion,"--fps",12)[0]
    cli("render",fine,folder/"native.png")
    native = decode_engine_png((folder/"native.png").read_bytes())
    reduced = decode_engine_png((folder/"reduced.png").read_bytes())
    assert reduce_view(native,8)==reduced and reduced[:2]==(37,21)
    for path in [*frame.glob("*.png"), *motion.glob("*.png")]:
        assert decode_engine_png(path.read_bytes())[:2]==(37,21)
    assert (frame/"00002.png").read_bytes()==(folder/"reduced.png").read_bytes()
    # A retry may request a different image of the same committed stroke.
    parent, branch = folder/"grid.sqlite", folder/"grid-branch.sqlite"
    quit_request = dict(op="quit")
    cli("serve",parent,"--study",fine,requests=[quit_request])
    cli("fork",parent,1,branch)
    action = dict(study["actions"][1],id="wet-line",view_divisor=8)
    crop = [5, 3, 33, 17]
    responses = cli("serve",branch,requests=[action,dict(action,view_divisor=1),
        dict(op="observe",crop=crop,view_divisor=4), dict(op="observe",crop=crop),quit_request])
    _, small, full, cropped, native_crop, _ = responses
    assert full["repeated"] and small["revision_id"] == full["revision_id"] == cropped["revision_id"]
    assert decode_engine_png(Path(small["image"]).read_bytes()) == reduced
    assert decode_engine_png(Path(full["image"]).read_bytes()) == native
    assert reduce_view(decode_engine_png(Path(native_crop["image"]).read_bytes()),4) == decode_engine_png(
        Path(cropped["image"]).read_bytes())
    exported = folder/"view-export.json"
    cli("export", branch, exported)
    assert json.loads(exported.read_text()) == dict(config_of(study), actions=study["actions"])
    palette = ROOT/"outputs/paint-physics/evidence/track-ground/blue-film.json"
    cli("render", fine, folder/"film-full.png", "--film-palette", palette)
    cli("render", fine, folder/"film-small.png", "--film-palette", palette, "--view-divisor", 8)
    assert reduce_view(decode_engine_png((folder/"film-full.png").read_bytes()), 8) == decode_engine_png(
        (folder/"film-small.png").read_bytes())
    odd_grid = dict(base, canvas=dict(base["canvas"], pixels_per_unit=2))
    try:
        regrid(odd_grid,1)
    except ValueError as exc:
        assert "whole cells" in str(exc)
    else:
        raise AssertionError("regridding changed the physical extent")
    return dict(material_size=list(native[:2]), view_size=list(reduced[:2]), crop=crop,
                reduced_sha256=rendered["image_sha256"], revision_id=small["revision_id"],
                shared_gesture_regrid=True)


def surface_replay_control(folder):
    from base64 import b64encode
    from measurement import npy_header

    w, h = 96, 80
    heights = [float((x * 3 + (y % 5) * 7) % 21) for y in range(h) for x in range(w)]
    ground = dict(sample_id="Synthetic prepared relief", width=w, height=h, pitch_mm=[.05, .05],
                  mm_per_unit=.2, datum_um=3, full_indent_um=500, paint_unit_um=40,
                  height_um_f32le=b64encode(struct.pack(f"<{len(heights)}f", *heights)).decode())
    lamp = dict(azimuth_deg=210, elevation_deg=22, ambient=.45)
    doc = dict(format="bristle-paint/2", canvas=dict(width=w, height=h, pixels_per_unit=4,
               ground_map=ground, light=lamp), brushes={"flat": 29},
               leveling=dict(capillary_rate=.003, yield_threshold=.00001))
    actions = [dict(op="load", color="#22458e", tracer=1, amount=.8),
               dict(op="stroke", points=[[0, 29, 8, .66, 0], [180, 30, 65, 0, 10]]),
               dict(op="wipe"), dict(op="load", color="#b84c21", amount=.7),
               dict(op="stroke", points=[[0, 4, 33, .62, 85], [170, 44, 33, .60, 85],
                                         [260, 62, 39, 0, 42]]),
               dict(op="wait", seconds=.26),
               dict(op="stroke", points=[[0, 49, 37, .53, 83]])]
    doc["actions"] = actions
    source = folder / "surface-replay.json"
    source.write_text(json.dumps(doc))
    journal = folder / "surface-replay.sqlite"
    cli("serve", journal, "--study", source, requests=[dict(op="quit")])
    original_journal = journal.read_bytes()
    crop = [0, 14, 65, 44]
    halo = [0, 13, 66, 46]
    options = ["--crop", *crop, "--after", 2, "--every-ms", 65]
    from_study, from_journal = [folder / f"surface-replay-{kind}.zip" for kind in ("study", "journal")]
    expected = cli("texture-replay", source, from_study, *options)[0]
    actual = cli("texture-replay", journal, from_journal, *options, "--journal")[0]
    assert expected["end_revision_id"] == actual["end_revision_id"]
    assert from_study.read_bytes() == from_journal.read_bytes()
    assert journal.read_bytes() == original_journal

    def height_blob(brush, name):
        values = brush.surface(name, halo)
        raw = struct.pack(f"<{len(values)}f", *values)
        return npy_header("<f4", (halo[3], halo[2])) + raw

    with zipfile.ZipFile(from_journal) as archive, Engine(doc) as brush:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["crop_xywh"] == crop and manifest["height_xywh"] == halo
        assert manifest["light"] == lamp and manifest["pitch_um"] == 50.
        frames = manifest["frames"]
        assert archive.read("ground_um.npy") == height_blob(brush, "ground_um")
        assert frames[0]["revision"] == 2 and frames[0]["phase"] == "start"
        assert frames[-1]["revision"] == 7 and frames[-1]["local_ms"] == 0
        assert all(a["time_ms"] <= b["time_ms"] for a, b in zip(frames, frames[1:]))
        assert frames[-1]["time_ms"] == 520
        starts = [frame for frame in frames if frame["phase"] == "stroke-start"]
        assert len(starts) == 1 and starts[0]["revision"] == 5
        assert starts[0]["time_ms"] == starts[0]["local_ms"] == frames[0]["time_ms"] == 0
        assert starts[0]["albedo_rgb_sha256"] != frames[0]["albedo_rgb_sha256"]
        with Engine(doc) as touching:
            for action in actions[:4]:
                touching.apply(action)

            def touchdown(ms):
                if ms == 0:
                    stem = starts[0]["folder"]
                    assert archive.read(stem + "/albedo.png") == png(touching.pixels(crop, albedo=True))
                    assert archive.read(stem + "/free_surface_um.npy") == height_blob(touching, "free_surface_um")

            touching.apply(actions[4], observer=touchdown, interval_ms=65)
        boundary = {frame["revision"]: frame for frame in frames
                    if frame["phase"] == "start" or frame["phase"].endswith("-end")}
        assert set(boundary) == {2, 5, 6, 7}
        for revision, action in enumerate(actions, 1):
            brush.apply(action)
            if revision in boundary:
                frame = boundary[revision]
                stem = frame["folder"]
                color = brush.pixels(crop, albedo=True)
                assert archive.read(stem + "/albedo.png") == png(color)
                assert archive.read(stem + "/free_surface_um.npy") == height_blob(brush, "free_surface_um")
                assert archive.read(stem + "/directional.png") == png(brush.pixels(crop, light=lamp))
        assert manifest["final_stats"] == brush.stats()
        for operation in ("stroke", "wait"):
            assert len({f["height_f32le_sha256"] for f in frames if f["phase"] == operation}) > 1

    broken = folder / "surface-replay-broken.sqlite"
    shutil.copyfile(journal, broken)
    with closing(sqlite3.connect(broken)) as db:
        db.execute("UPDATE events SET digest=? WHERE rev=5", ("0" * 64,))
        db.commit()
    rejected = folder / "surface-replay-rejected.zip"
    try:
        cli("texture-replay", broken, rejected, *options, "--journal")
    except subprocess.CalledProcessError as exc:
        assert "stored gesture history" in exc.stderr and not rejected.exists()
    else:
        raise AssertionError("texture export accepted a damaged journal")
    return dict(frames=actual["frames"], crop=crop, height_crop=halo, checked_boundaries=list(boundary),
                end_revision_id=actual["end_revision_id"], touchdown_frame=True, identical_study_and_journal=True)


def archived_image(folder, study_root, archived_program, name):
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
    return dict(current_vs_archived_on_this_host=same,archived_on_this_host_vs_stored=drift,
        stored_vs_current=differences(stored,current),stored_png_sha256=digest(source),
        archived_png_sha256=digest(legacy.read_bytes()),current_png_sha256=digest(png(current)),
        current_decoded_sha256=digest(current[2]))


@contextmanager
def regression_workspace(evidence, receipt):
    with tempfile.TemporaryDirectory() as tmp:
        if evidence is not None:
            evidence.mkdir(parents=True)
        try:
            yield Path(tmp)
        except Exception:
            if evidence is not None:
                (evidence / "partial.json").write_text(json.dumps(receipt, indent=2) + "\n")
                shutil.copytree(tmp, evidence / "failed-work")
            raise


def run(strict_reference=False,performance=False,*,failure_evidence=None):
    compiler=os.environ.get("CXX") or shutil.which("c++")
    if not compiler: raise ValueError("C++17 compiler required")
    version=subprocess.run([compiler,"--version"],check=True,capture_output=True,text=True).stdout.splitlines()[0]
    study_root=ROOT/"outputs/flat-oil-color-texture"
    archived_program = ROOT / "outputs/flat-oil-dip/agent/paint.py"
    receipt=dict(kernel=NATIVE_ID,engine=ENGINE_ID,platform=platform.platform(),architecture=platform.machine(),
                 python=platform.python_version(),compiler=version,images={})
    with regression_workspace(failure_evidence, receipt) as folder:
        receipt["ranged_wipe"]=wipe_range_control()
        exe=folder/"wet-layers"
        subprocess.run([compiler,"-std=c++17","-O2","-fno-fast-math","-ffp-contract=off",
                        str(ROOT/"tests/wet_rework.cpp"),"-o",str(exe)],check=True)
        receipt["kernel_control"]=subprocess.run([str(exe)],check=True,capture_output=True,text=True).stdout.strip()
        for name in ("loaded-pull","dry-tail","wet-crossing"):
            receipt["images"][name] = archived_image(folder, study_root, archived_program, name)
        receipt["squeeze_journal"] = squeeze_journal(folder)
        receipt["pressure_journal"] = squeeze_journal(folder/"pressure","pressure-rim/pressure/enabled.json")
        receipt["pressure_relief_journal"] = squeeze_journal(folder/"pressure-relief","pressure-rim/pressure/enabled.json",
            pressure_relief="set_underpaint")
        receipt["swept_pressure_journal"] = squeeze_journal(folder/"swept-pressure","pressure-rim/pressure/enabled.json",swept_pressure_um=25)
        receipt["conducting_film_journal"] = squeeze_journal(folder/"conducting-film","pressure-rim/pressure/enabled.json",swept_pressure_um=25,min_conducting_film_um=.1)
        receipt["gap_journal"] = squeeze_journal(folder/"gap", "pressure-rim/pressure/enabled.json", routing="gap")
        receipt["sliding_journal"] = squeeze_journal(folder/"slide", "pressure-rim/pressure/enabled.json", routing="sliding-gap")
        receipt["layered_slide_journal"] = squeeze_journal(folder/"layer-slide","pressure-rim/pressure/enabled.json",routing="layered-slide")
        receipt["layered_flow_journal"] = squeeze_journal(folder/"layer-flow","pressure-rim/pressure/enabled.json",routing="layered-flow")
        receipt["workable_layer_journal"] = squeeze_journal(folder/"workable", "ferrule-turn/turned-crossing.json", workable=True)
        receipt["firm_tuft_journal"] = squeeze_journal(folder/"firm-tuft", "pressure-rim/pressure/enabled.json", tuft_surface="firm_at_touchdown")
        receipt["deposition_clock_journal"] = squeeze_journal(folder/"deposition-clock", "pressure-rim/pressure/enabled.json",
            drying_clock="deposition")
        receipt["surface_light_journal"] = squeeze_journal(folder/"surface-light", "pressure-rim/pressure/enabled.json",
            light=dict(azimuth_deg=135,elevation_deg=25,ambient=.4))
        assert receipt["surface_light_journal"]["image_sha256"] != receipt["pressure_journal"]["image_sha256"]
        assert receipt["surface_light_journal"]["balance_error"] == receipt["pressure_journal"]["balance_error"]
        receipt["swept_footprint_journal"] = squeeze_journal(folder/"swept-footprint", "pressure-rim/pressure/enabled.json", footprint="swept_cell_integral")
        assert receipt["swept_footprint_journal"]["image_sha256"] != receipt["pressure_journal"]["image_sha256"]
        receipt["thin_film_pressure_journal"] = squeeze_journal(folder/"thin-film-pressure",
            "pressure-rim/pressure/enabled.json", swept_pressure_um=50, swept_pressure_scope="thin_film")
        receipt["integrated_pickup_journal"] = squeeze_journal(folder/"integrated-pickup", "pressure-rim/pressure/enabled.json", footprint="swept_cell_integral", wet_exchange="integrated_coated_contact")
        assert receipt["integrated_pickup_journal"]["image_sha256"] != receipt["swept_footprint_journal"]["image_sha256"]
        receipt["optical_depth_journal"] = squeeze_journal(folder/"optical-depth","pressure-rim/pressure/enabled.json",routing="pressure",optical_depth_scale=2)
        assert receipt["optical_depth_journal"]["image_sha256"]!=receipt["pressure_journal"]["image_sha256"]
        assert receipt["optical_depth_journal"]["balance_error"]==receipt["pressure_journal"]["balance_error"]
        receipt["material_views"] = material_views(folder)
        receipt["surface_replay"] = surface_replay_control(folder)
        receipt["taper"] = taper_control(folder)
        receipt["cached_preview_journal"] = cached_preview_journal(folder)
        receipt["revise_stroke"] = revise_stroke_journal(folder)
        receipt["oil_journal"] = oil_journal(folder)
        receipt["local_edge_journal"] = local_edge_journal(folder)
        receipt["contact_clock"] = contact_clock_control(folder)
        receipt["lift_off"] = lift_off_control()
        receipt["shape_lift"] = shaped_release_control(folder)
        receipt["set_pressure"] = pressure_edit_control(folder)
        receipt["retime"] = retime_control(folder)
        receipt["move_stroke"] = move_stroke_control(folder)
        receipt["orientation"] = orientation_control(folder)
        receipt["turn_lift"] = turn_lift_control(folder)
        receipt["tip_profile"] = tip_profile_control(folder)
        receipt["bend_memory"] = bend_replay(folder)
        receipt["transverse_inventory"] = transverse_inventory(folder)
        receipt["canvas_origin"] = canvas_origin_control(folder)
        receipt["two_paint_load"] = two_paint_load(folder)
        receipt["physical_paint_depth"] = physical_paint_depth(folder)
        receipt["covered_layer_export"] = exported_layers(folder)
        receipt["ordered_layer_export"] = exported_layers(folder,ordered_aging=True)
        receipt["ordered_wait"] = ordered_wait_control()
        receipt["tip_affinity_wait"] = tip_affinity_wait()
        receipt["previous_journal"] = previous_journal(folder, archived_program, study_root/"studies/wet-crossing.json")
        receipt["recent_journals"] = recent_journals(folder)
        receipt["checkpoint_journal"] = checkpoint_journal(folder/"checkpoint")
        receipt["two_clean_prints_donor_mg"]=public_reworking()
    receipt["passed"]=all(r["current_vs_archived_on_this_host"]["different_pixels"]==0 and
        (not strict_reference or r["stored_vs_current"]["different_pixels"]==0) for r in receipt["images"].values())
    if performance:
        from performance import benchmark
        receipt["performance"]=benchmark()
    return receipt
