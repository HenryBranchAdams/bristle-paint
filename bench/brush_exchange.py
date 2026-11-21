"""Exchange complete wet tufts between independent pickup and printing grids."""
from contextlib import contextmanager
import ctypes as ct
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

import numpy as np
from ferrule_prints import document
from rework_trials import ROOT, Engine, save
import engine
from engine import TRANSFER_FLOATS, TRANSFER_INTS, TRANSFER_KINDS
from measurement import region_mass
from orientation import orient_stroke

OUT = ROOT/"outputs/paint-physics/evidence/brush-exchange"
EVENT = np.dtype([(name,"=f8") for name in TRANSFER_FLOATS]+[(name,"=i4") for name in TRANSFER_INTS])


def print_pair(printer,doc,revision):
    scale = printer.pixels_per_unit
    factor = printer.volume_unit_mm3*printer.charge["donor_density_mg_per_mm3"]
    result = []
    for j,action in enumerate(doc["actions"][revision:revision+2],1):
        crop = [j*100*scale,0,75*scale,75*scale]
        assert region_mass(printer,crop)["total_mg"]==0
        flux = np.zeros(len(TRANSFER_KINDS))
        def collect(buffer):
            ev = np.frombuffer(buffer,dtype=EVENT)
            flux[:] += np.bincount(ev["kind"],weights=ev["donor"],minlength=len(flux))
        printer.apply(action,transfer_sink=collect)
        values = region_mass(printer,crop)
        flux *= factor
        net = flux.sum()-2*flux[0]
        assert abs(net-values["donor_mg"]) < 1e-7
        result.append(dict(donor_mg=values["donor_mg"],total_mg=values["total_mg"],
                           channels_mg=dict(zip(TRANSFER_KINDS,flux.tolist()))))
    printer.apply(doc["actions"][-1])
    ledger = printer.weigh()
    assert max(map(abs,ledger["balance_error"].values()))<.00001
    return dict(prints=result,ledger=ledger)


def experiment(lib,prior):
    rows = []
    importer = lib.trial_import_receiver
    importer.argtypes = [ct.c_void_p,ct.c_void_p,ct.c_int]
    importer.restype = ct.c_int
    for follow in (1,0):
        for pickup in (1,2,4):
            doc,rev = document(pickup,"wet")
            doc["actions"][rev-1],_ = orient_stroke(doc["actions"][rev-1],doc,follow)
            with Engine(doc) as source:
                for a in doc["actions"][:rev]:
                    source.apply(a)
                original = source.brush_inventory("receiver")
                for grid in (1,2,4):
                    target,at = document(grid,"wet")
                    with Engine(target) as dest:
                        assert importer(dest.handle,source.handle,dest.brushes["receiver"])
                        assert dest.brush_inventory("receiver")==original
                        row = print_pair(dest,target,at)
                    row.update(pickup=pickup,grid=grid,rotation=follow,
                               initial_stores_mg={k:v["donor_mg"] for k,v in original["stores"].items()})
                    if grid==pickup:
                        expected = next(r for r in prior if r["scale"]==grid and r["case"]=="wet"
                                        and r["rotation_fraction"]==follow)
                        np.testing.assert_allclose([p["donor_mg"] for p in row["prints"]],
                                                   expected["prints_donor_mg"],atol=1e-10,rtol=0)
                    rows.append(row)
    return rows


def bed_experiment(lib, exchange):
    importer = lib.trial_import_bed
    importer.argtypes = [ct.c_void_p,ct.c_void_p]
    importer.restype = ct.c_int
    rows = []
    preparations = []
    for bed_scale in (1,2,4):
        bed_doc,rev = document(bed_scale,"wet")
        with Engine(bed_doc) as bed:
            for number, action in enumerate(bed_doc["actions"][:rev-1], 1):
                bed.apply(action)
                if action["op"] == "stroke":
                    ledger = bed.weigh()
                    assert max(map(abs, ledger["balance_error"].values())) < .00001
                    preparations.append(dict(scale=bed_scale, revision=number, ledger=ledger))
            mass = region_mass(bed,None)
            for pickup in (1,2,4):
                if pickup < bed_scale:
                    continue
                pickup_doc,at = document(pickup,"wet")
                with Engine(pickup_doc) as crossing:
                    assert importer(crossing.handle,bed.handle)
                    copied = region_mass(crossing,None)
                    for name in ("total_mg","donor_mg"):
                        np.testing.assert_allclose(copied[name],mass[name],atol=1e-10,rtol=0)
                    crossing.apply(pickup_doc["actions"][at-1])
                    inventory = crossing.brush_inventory("receiver")
                    print_doc,print_at = document(4,"wet")
                    with Engine(print_doc) as dest:
                        assert lib.trial_import_receiver(dest.handle,crossing.handle,dest.brushes["receiver"])
                        assert dest.brush_inventory("receiver")==inventory
                        result = print_pair(dest,print_doc,print_at)
                    prints = [p["donor_mg"] for p in result["prints"]]
                    if bed_scale==pickup:
                        public = next(row for row in exchange if row["rotation"]==1 and row["pickup"]==pickup
                                      and row["grid"]==4)
                        np.testing.assert_allclose(prints,[p["donor_mg"] for p in public["prints"]],atol=1e-10,rtol=0)
                    rows.append(dict(bed_scale=bed_scale,pickup=pickup,grid=4,bed_mg=mass["total_mg"],
                                     bed_donor_mg=mass["donor_mg"],stores=inventory["stores"],
                                     prints_donor_mg=prints))
    return rows, preparations


@contextmanager
def trial_library():
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        library = temp/"bin"/engine.native_name()
        library.parent.mkdir()
        subprocess.run([os.environ.get("CXX","c++"),"-std=c++17","-O3","-fno-fast-math","-ffp-contract=off",
                        "-fPIC","-dynamiclib" if sys.platform=="darwin" else "-shared",
                        str(ROOT/"bench/brush_exchange.cpp"),"-o",str(library)],check=True)
        with patch.object(engine,"ROOT",temp),patch.object(engine,"_BINDING",None):
            yield engine.binding()


def main():
    prior = json.loads((ROOT/"outputs/paint-physics/evidence/ferrule-turn/prints.json").read_text())["rows"]
    with trial_library() as lib:
        rows = experiment(lib,prior)
        beds, preparations = bed_experiment(lib,rows)
    save(OUT/"exchange.json",dict(kernel=engine.NATIVE_ID,rows=rows,prepared_beds=beds, preparations=preparations))


if __name__=="__main__":
    main()
