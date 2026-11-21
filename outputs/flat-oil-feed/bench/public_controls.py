"""Check the public replay, saved journals, passive paint motion and Taylor's groove limit."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

from experiment import COLOR, OUT, PHYSICS, PREVIOUS, ROOT, engine, save, selected, sha


def command(release, *args, stdin=None):
    result = subprocess.run([sys.executable, str(release/"agent/paint.py"), *map(str,args)],
                            input=stdin, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def idle_store_check(doc):
    """The donor finishes a pull and waits while the second brush moves in air."""
    selected_brush = selected()
    doc = dict(doc, brush_feed=dict(by_brush=dict(donor=selected_brush)))
    def stores(brush):
        samples = np.asarray(brush.hair_states("donor")).reshape(-1,len(engine.HAIR_FIELDS))
        return samples[:,6:].copy()
    def after(pause, interval, watching, other):
        with engine.Engine(doc) as b:
            for action in doc["actions"][:2]:
                b.apply(action)
            start = stores(b)
            touched = np.asarray(b.surface("amount")).copy()
            reports = []
            def observe(ms):
                state = stores(b)
                np.testing.assert_array_equal(state,stores(b))
                reports.append((ms, state))
            idle = dict(op="wait", seconds=pause)
            if other:
                idle = dict(op="stroke", brush="receiver", points=[[0,20,20,0,0],[1000*pause,80,20,0,0]])
            b.apply(idle, observer=observe if watching else None, interval_ms=interval)
            end = stores(b)
            np.testing.assert_array_equal(touched,np.asarray(b.surface("amount")))
            np.testing.assert_allclose(start[:,:4:2].sum(axis=1),end[:,:4:2].sum(axis=1),rtol=1e-6)
            np.testing.assert_allclose(start[:,1:4:2].sum(axis=1),end[:,1:4:2].sum(axis=1),rtol=1e-6)
        return start,end,reports
    initial, at_tau, _ = after(.16,20,False,False)
    _, equilibrium, _ = after(16.,40,False,False)
    expected = initial[:,0] + (equilibrium[:,0]-initial[:,0]) * -np.expm1(-1.)
    np.testing.assert_allclose(at_tau[:,0],expected,rtol=2e-6,atol=2e-6)
    assert np.linalg.norm(at_tau[:,0]-initial[:,0]) > .1
    for other in (False,True):
        _,end,reports = after(.16,35,True,other)
        np.testing.assert_array_equal(at_tau,end)
        for ms,state in reports:
            fraction = -np.expm1(-ms / 160.)
            actual = initial[:,0] + (equilibrium[:,0]-initial[:,0])*fraction
            np.testing.assert_allclose(actual,state[:,0],rtol=3e-6,atol=3e-6)
    return dict(after_pull_tip=float(initial[:,0].sum(dtype=float)),after_160_ms=float(at_tau[:,0].sum(dtype=float)),
                after_16_s=float(equilibrium[:,0].sum(dtype=float)),recorded_idle_other_brush_times=[ms for ms,_ in reports])


def run():
    receipt = {"kernel":engine.NATIVE_ID}
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        binary = tmp / "feed_limits"
        subprocess.run(["c++","-std=c++17","-O2",str(Path(__file__).with_name("feed_limits.cpp")),"-o",str(binary)],check=True)
        receipt["grooves_and_stores"] = json.loads(subprocess.check_output([str(binary)]))
        originals = {}
        for name in ("loaded-pull","dry-tail","wet-crossing"):
            target = tmp / (name+".png")
            command(ROOT,"render",COLOR/"studies"/(name+".json"),target)
            assert sha(target) == sha(COLOR/"evidence/revised"/(name+".png"))
            originals[name] = sha(target)
        receipt["accepted_color_renders"] = originals
        study = OUT / "discharge-crossing-14.json"
        data = json.loads(study.read_text())
        receipt["idle"] = idle_store_check(data)
        sys.path.insert(1,str(PHYSICS/"bench"))
        from trial_prediction import common
        straight=json.loads((OUT/"joined/2x/straight.json").read_text())
        settings=selected()
        named=dict(straight,brushes=dict(straight["brushes"],stripe=45),
                   brush_feed=dict(by_brush=dict(flat=settings,stripe=dict(settings,wet_length_widths=.125))))
        assert common(straight,"flat")==common(named,"flat")
        assert "brush_feed" not in common(dict(named,brush_feed=dict(by_brush=dict(stripe=settings))),"flat")
        for invalid in ({}, {"invalid":selected()}, {"by_brush":{}}, {"by_brush":{"other":selected()}},
                        {"by_brush":{"donor":dict(selected(),recharge_seconds=0)}},
                        {"by_brush":{"receiver":selected()},**selected()}):
            try:
                engine.config_of(dict(data,brush_feed=invalid))
            except ValueError:
                continue
            raise AssertionError(invalid)
        full = tmp / "full.png"
        direct = command(ROOT,"render",study,full)[0]
        with Image.open(full) as im:
            rows = im.crop((48,48,560,752)).resize((256,352),Image.Resampling.BOX)
        with Image.open(OUT/"discharge/2x/14-crossing.png") as ref:
            np.testing.assert_array_equal(np.asarray(rows),np.asarray(ref))
        quit_line = '{"op":"quit"}\n'
        old = tmp / "old.db"
        historical = PREVIOUS / "evidence/wet-crossing-14.json"
        earlier = command(PREVIOUS,"serve",old,"--study",historical,stdin=quit_line)[0]
        later = command(ROOT,"serve",old,stdin=quit_line)[0]
        assert (earlier["revision"],earlier["revision_id"]) == (later["revision"],later["revision_id"])
        db, forked = tmp/"new.db", tmp/"fork.db"
        start = command(ROOT,"serve",db,"--study",study,stdin=quit_line)[0]
        command(ROOT,"fork",db,3,forked)
        new_stroke = dict(data["actions"][3], id="repeat-red",if_revision=3)
        feed = "\n".join(map(json.dumps,(new_stroke,new_stroke,{"op":"quit"})))+"\n"
        _, applied, duplicate, _ = command(ROOT,"serve",forked,stdin=feed)
        assert applied["revision_id"] == duplicate["revision_id"] == start["revision_id"]
        assert duplicate["repeated"] and applied["revision"] == 4 and sha(Path(applied["image"])) == sha(full)
        # The outside paint and the internal reservoirs survive reconstruction
        # by action replay. The crop uses the same pixels as the full CLI render.
        crop = [57,71,33,21]
        _, sensor, _ = command(ROOT,"serve",forked,stdin=json.dumps(dict(op="observe",crop=crop))+"\n"+quit_line)
        with Image.open(sensor["image"]) as cropped, Image.open(full) as original:
            np.testing.assert_array_equal(np.asarray(cropped),np.asarray(original.crop((57,71,90,92))))
        receipt.update(prior_revision_id=later["revision_id"],paired_revision_id=applied["revision_id"],
                       full_cli_sha256=direct["image_sha256"], paired_study_sha256=sha(study),
                       older_journal_reopened=True,duplicate_edit_idempotent=True,registered_camera_crop_exact=True,
                       invalid_configurations_rejected=6)
    save(OUT/"controls.json",receipt)
    print("Three approved color renders, native limits, passive refill, journal fork and full camera crop passed.")


if __name__ == "__main__":
    run()
