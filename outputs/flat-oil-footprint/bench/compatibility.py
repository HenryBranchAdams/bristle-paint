"""Check default studies through both public binaries and opt-in studies through measurement and journal replay."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from interchange import PREVIOUS, ROOT, engine, save


def cli(root, *args, messages=(), good=True):
    run=subprocess.run([sys.executable,str(root/"agent"/"paint.py"),*map(str,args)],text=True,
        input="".join(json.dumps(r)+"\n" for r in messages),capture_output=True)
    if good and run.returncode:
        raise AssertionError(run.stderr)
    if not good:
        if run.returncode==0: raise AssertionError("malformed setting accepted")
        return run.stderr
    return [json.loads(s) for s in run.stdout.splitlines()]


def verify():
    cases={}
    examples={"mapped_light_pull":PREVIOUS/"evidence/graph-faces/scanned-pull.json",
              "turn_and_reversal":PREVIOUS/"agent/studies/turn-and-reversal.json",
              "wet_crossing":PREVIOUS/"agent/studies/ridge-crossing.json"}
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t)
        for name,path in examples.items():
            before,after=tmp/"before.zip",tmp/"after.zip"
            cli(PREVIOUS,"measure",path,before)
            cli(ROOT,"measure",path,after)
            with zipfile.ZipFile(before) as a,zipfile.ZipFile(after) as b:
                measurements=[k for k in a.namelist() if k!="metadata.json"]
                assert set(a.namelist())==set(b.namelist())
                assert all(a.read(k)==b.read(k) for k in measurements)
                cases[name]=measurements
        sample=json.loads(examples["mapped_light_pull"].read_text())
        assert engine.config_of(sample)==engine.config_of(dict(sample,footprint="center"))
        path=tmp/"change.json"
        path.write_text(json.dumps(dict(sample,footprint="nearest")))
        assert "footprint" in cli(ROOT,"measure",path,tmp/"bad.zip",good=False)
        path.write_text(json.dumps(dict(sample,footprint="cell_integral")))
        direct=tmp/"direct.zip";db=tmp/"strokes.sqlite";fork=tmp/"branch.sqlite"
        cli(ROOT,"measure",path,direct)
        cli(ROOT,"serve",db,"--study",path)
        replay=cli(ROOT,"serve",db,messages=[dict(op="measure")])[-1]
        assert Path(replay["measurement"]).read_bytes()==direct.read_bytes()
        cli(ROOT,"fork",db,len(sample["actions"])-1,fork)
        cli(ROOT,"serve",fork,messages=[dict(sample["actions"][-1],id="same-action")])
        check=cli(ROOT,"serve",fork,messages=[dict(op="measure")])[-1]
        assert Path(check["measurement"]).read_bytes()==direct.read_bytes()
        with zipfile.ZipFile(direct) as area:
            digest=hashlib.sha256(area.read("amount.npy")).hexdigest()
        cli(PREVIOUS,"measure",examples["mapped_light_pull"],tmp/"center.zip")
        with zipfile.ZipFile(tmp/"center.zip") as center:
            assert hashlib.sha256(center.read("amount.npy")).hexdigest()!=digest
    save(ROOT/"evidence/public-controls.json",dict(kernel=engine.NATIVE_ID,exact_default_fields=cases,
         explicit_center_same_canonical_config=True,invalid_footprint_rejected=True,
         opt_in_changed_deposit=True,opt_in_direct_restart_and_fork_identical=True,amount_sha256=digest))


if __name__=="__main__":
    verify()
