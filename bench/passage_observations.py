"""Time uncached live observations and compare layer-history exports on a painting passage."""
import hashlib
import json
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
from leveling_cost import OUT, passage
from paint import Session, new_session
from wet_tile import NATIVE_ID, save


def run():
    doc=passage()
    actions=doc.pop("actions")
    rows=[]
    with tempfile.TemporaryDirectory() as folder:
        journal=Path(folder)/"squall.sqlite"
        new_session(journal,doc)
        s=Session(journal)
        try:
            for i,action in enumerate(actions):
                edit=dict(action,id=f"passage-{i}")
                if edit["op"]=="stroke":edit["preview"]=False
                s.handle(edit)
            original=s.digest
            rgb=hashlib.sha256(s.engine.pixels()[2]).hexdigest()
            for crop in ([118,133,48,24],[40,103,200,100]):
                for kind,request in (("current preview + paint summary",dict(op="observe",paint_summary=True)),
                                     ("current fields",dict(op="measure")),("ordered history",dict(op="measure",layers=True))):
                    start=time.perf_counter()
                    result=s.handle(dict(request,crop=crop))
                    elapsed=time.perf_counter()-start
                    path=Path(result.get("image") or result["measurement"])
                    row=dict(crop=crop,read=kind,elapsed_s=elapsed,file_bytes=path.stat().st_size,
                             reply_bytes=len(json.dumps(result)),revision=result["revision"])
                    if "paint_summary" in result:row["paint_summary"]=result["paint_summary"]
                    if request.get("layers"):
                        with zipfile.ZipFile(path) as z:
                            with z.open("layer_offsets.npy") as f:
                                offsets=np.load(f)
                            row.update(entries=int(offsets[-1]),max_per_cell=int(np.diff(offsets).max()))
                    rows.append(row)
                    assert original==result["revision_id"]
            assert hashlib.sha256(s.engine.pixels()[2]).hexdigest()==rgb
        finally:
            s.engine.close()
            s.db.close()
    save(OUT/"observations.json",dict(kernel=NATIVE_ID,rows=rows,revision_id=original,rgb_sha256=rgb))


if __name__=="__main__":
    run()
