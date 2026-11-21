"""Apply the frozen brush feed to independent donors and registered red-over-blue crossings."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

from experiment import (ACROSS, COLOR, DESIGN, OUT, PREVIOUS, Pair, archive, arrays, clean_window,
                        donor_profile, engine, fitted, loaded_replay, locations, read, rgb_samples,
                        save, selected, sha, smudges, study)
sys.path.insert(1, str(PREVIOUS / "bench"))
from lift_inventory import run_mark


def compare(z, i, fit, scale, tmp, feed, version, *, studies=None, baseline=None, output=OUT):
    pair = Pair(z, i, fit["source_widths"])
    doc = study(pair, fit, scale)
    revised = dict(doc, brush_feed=feed)
    old_dir = PREVIOUS / f"evidence/contact/{scale}x"
    if studies is not None:
        doc, revised = studies(pair,fit,scale)
    baseline_dir = old_dir if baseline is None else baseline / f"{scale}x"
    real_dir = COLOR / "evidence/loaded-crossings/photographs"
    chips = json.loads((old_dir / f"{i:02d}.json").read_text())
    ref = json.loads((real_dir / f"{i:02d}.json").read_text())
    real = arrays(real_dir / f"{i:02d}.npz")
    baseline_receipt = json.loads((baseline_dir / f"{i:02d}.json").read_text())
    old = arrays(baseline_dir / f"{i:02d}.npz")
    before, old_donor = loaded_replay.run(engine, z, i, scale, "before", fit, study=doc, output=tmp, color_reference=chips)
    audit = arrays(tmp / f"before/{scale}x/{i:02d}.npz")
    for key in old:
        np.testing.assert_array_equal(audit[key], old[key])
    after, new_donor = loaded_replay.run(engine, z, i, scale, version, fit, study=revised, output=output, color_reference=chips)
    destination = output / version / f"{scale}x"
    new = arrays(destination / f"{i:02d}.npz")
    receipt = json.loads((destination / f"{i:02d}.json").read_text())
    if studies is None:
        assert baseline_receipt["ledger"]["supplied"] == receipt["ledger"]["supplied"]
    else:
        np.testing.assert_allclose(baseline_receipt["ledger"]["supplied"], receipt["ledger"]["supplied"], rtol=3e-7)
    # Both feeding modes carry the same two tube colors and start with the same charged brushes.
    photographed_donor = read(z, pair.name + "_before.png", "RGB", pair.size)
    profile, target = donor_profile(pair, photographed_donor, mask_red=False)
    scores = dict(donor_rms={k:float(np.sqrt(((profile(im)-target)**2).mean())) for k,im in
                             (("before",old_donor),("after",new_donor))},
                  paper_volume={k:r["ledger"]["on_paper"] for k,r in (("before",baseline_receipt),("after",receipt))},
                  balance={k:r["ledger"]["balance_error"] for k,r in (("before",baseline_receipt),("after",receipt))})
    for name, lo, hi in (("near",.125,1.),("far",1.,2.)):
        mask, fraction = clean_window(real, dict(before=old,after=new), lo, hi, .04)
        values = {k:np.clip(fields["wake"][mask],0,1) for k,fields in (("scan",real),("before",old),("after",new))}
        scores[name] = dict(common_fraction=fraction, blue={k:float(v.mean()) for k,v in values.items()},
            mae={k:float(abs(v-values["scan"]).mean()) for k,v in values.items() if k!="scan"},
            donor_volume_fraction={k:float(f["tracer"][mask].sum()/f["amount"][mask].sum())
                                   for k,f in (("before",old),("after",new))})
        if studies is not None:
            for field in ("amount", "tracer"):
                scores[name][field] = {k:float(f[field][mask].mean()) for k,f in (("before",old),("after",new))}
    t, xy = locations(pair.paths[1], ACROSS)
    progress = t * pair.paths[1][2] / pair.paths[1][1][-1]
    clean = (real["foundation"]<.01) & (real["before"]<.04) & (old["prior"]==0) & (new["prior"]==0) & (abs(ACROSS)<.3)
    samples, looks = {}, {}
    for label,img,colors in (("scan",pair.photo,ref),("before",before,chips),("after",after,chips)):
        paper, red, blue = [np.asarray(colors[v],float) for v in ("paper","receiver","donor")]
        samples[label] = rgb_samples(img.astype(float), xy)
        looks[label] = np.max(abs(samples[label]-paper),axis=-1) / min(max(abs(red-paper)),max(abs(blue-paper)))
        clean &= np.isfinite(looks[label])
    scores["path"] = []
    for lo,hi in zip((0,.25,.5,.75,.91),(.25,.5,.75,.91,1.)):
        mask = clean & ((progress>=lo) & (progress<hi))[:,None]
        scores["path"].append(dict(interval=[lo,hi], samples=int(mask.sum()),
             pale={k:float((a[mask]<.12).mean()) for k,a in looks.items()} if mask.any() else {},
             rgb_mae={k:float(abs(a[mask]-samples["scan"][mask]).mean()) for k,a in samples.items() if k!="scan"} if mask.any() else {}))
    if scale == 2:
        scores["inventory"] = run_mark(revised,pair,1.)
        if i in (14,27):
            prefix = "" if version == "feed" else version + "-"
            save(output / f"{prefix}crossing-{i}.json", revised)
    return dict(mark=i, **scores)


def run(scale, raw, version):
    if raw:
        smudges.ARCHIVE = raw
    fit = fitted()
    feed = selected()
    if version in ("paired","discharge"):
        calibration = json.loads((OUT / f"{version}-fit.json").read_text())
        if calibration["kernel"] != engine.NATIVE_ID or calibration["design_sha256"] != sha(Path(__file__).with_name(f"{version}-design.json")):
            raise ValueError(f"repeat the {version} fit for the current design and native build")
        feed = calibration["selected"]
    elif version == "receiver":
        # Independent factor swap. Every surface field before the red mark
        # must reproduce the previous study; only the red tuft meters paint.
        feed = {"by_brush": {"receiver": feed}}
    ids = DESIGN["crossing_ids"] if scale == 2 else DESIGN["scale_examples"]
    with archive() as z, tempfile.TemporaryDirectory() as directory:
        rows = [compare(z,i,fit,scale,Path(directory),feed,version) for i in ids]
    summary = {}
    for name in ("near","far"):
        summary[name] = {field:{key:float(np.mean([r[name][field][key] for r in rows]))
                                for key in rows[0][name][field]} for field in ("blue","mae","donor_volume_fraction")}
    summary["donor_rms"] = {k:float(np.mean([r["donor_rms"][k] for r in rows])) for k in ("before","after")}
    summary["path"] = []
    for i in range(5):
        pool = [r["path"][i] for r in rows if r["path"][i]["samples"]]
        summary["path"].append(dict(interval=pool[0]["interval"], marks=len(pool),
             **{f:{k:float(np.mean([v[f][k] for v in pool])) for k in pool[0][f]} for f in ("pale","rgb_mae")}))
    prefix = "" if version == "feed" else version + "-"
    save(OUT/f"{prefix}crossings-{scale}x.json",dict(feed=feed,kernel=engine.NATIVE_ID,scale=scale,ids=ids,
         equal_mark_means=summary, rows=rows, baseline_material_and_rgb_projections_exact=True))
    print(scale,summary["path"][-1]["pale"],summary["far"]["blue"],flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scale",type=int,choices=(1,2,4))
    p.add_argument("--archive",type=Path)
    p.add_argument("--version", choices=("feed","paired","receiver","discharge"), default="feed")
    args = p.parse_args()
    run(args.scale,args.archive,args.version)
