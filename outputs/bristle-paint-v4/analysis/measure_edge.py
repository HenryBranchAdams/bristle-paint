"""Compare the final lip with the blue film immediately behind it on the same scanline."""
import argparse
import json
from pathlib import Path

import numpy as np
from measure_lift import LUMA, ROOT, checked_sources, read_json, rgb, sample


def edge_reading(evidence, case, override=None, quick=False, cutoff=.15):
    sources = read_json(evidence/"sources.json")
    dataset = sources["quick_crossing"] if quick else sources
    prefix = "quick-" if quick else ""
    photo = case == "filmed_oil"
    if photo:
        config = dataset["references"]["filmed_oil"]
        mark = rgb(evidence/config["after"]["file"])
        base = rgb(evidence/config["before"]["file"])
        origins = [config[k]["source_crop_xyxy"][:2] for k in ("after", "before")]
        transform = np.array(config["registration"]["affine"])
        first_y = config.get("edge_scan_first_y",162)
    else:
        config = dataset["gesture"]
        name = prefix+"bizarro.png" if case=="bizarro" else (f"quick-{case}.png" if quick else f"{case}-canvas.png")
        mark = rgb(override if override else evidence/name)
        base = rgb(evidence/("bizarro-ground.png" if case=="bizarro" else "ground.png"))
        origins = [(0, 0), (0, 0)]
        transform = np.eye(2, 3)
        first_y = config.get("edge_scan_first_y",73)
    width, end = config["nominal_width_px"], config["lift_x"]
    unit = width / 64
    x, y = np.meshgrid(end + np.arange(-64, 43)*unit, first_y + np.arange(29)*unit)
    painted = sample(mark, x, y, origins[0])
    clean = sample(base, transform[0,0]*x + transform[0,1]*y + transform[0,2],
                   transform[1,0]*x + transform[1,1]*y + transform[1,2], origins[1])
    dark = 1 - (painted @ LUMA)/(clean @ LUMA)
    rows = []
    for row, profile in enumerate(dark):
        hit = profile >= cutoff
        ends = np.flatnonzero(hit[2:] & hit[1:-1] & hit[:-2]) + 2
        if not len(ends):
            continue
        end_index = ends[-1]
        if x[row, end_index] < end-.35*width or end_index==len(hit)-1:
            continue
        rim = float(np.median(profile[end_index-9:end_index-2]))
        inside = float(np.median(profile[end_index-28:end_index-18]))
        rows.append({"scan_index":row, "y":round(float(y[row,0]),3), "edge_x":round(float(x[row,end_index]),3),
                     "rim_darkness":round(rim,6), "inner_film_darkness":round(inside,6),
                     "difference_pp":round(100*(rim-inside),3)})
    stats = {"silhouette_threshold":cutoff, "covered_rows":len(rows), "eligible_rows":len(y), "profiles":rows,
             "median_difference_pp":None, "rows_with_10pp_darker_rim_pct":None}
    if len(rows) >= len(y)//2+1:
        differences = [r["difference_pp"] for r in rows]
        stats.update(median_difference_pp=round(float(np.median(differences)),2),
                     median_rim_darkness_pct=round(100*float(np.median([r["rim_darkness"] for r in rows])),2),
                     median_inner_darkness_pct=round(100*float(np.median([r["inner_film_darkness"] for r in rows])),2),
                     rows_with_10pp_darker_rim_pct=round(100*np.mean(np.array(differences)>=10),1))
    return stats


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence",type=Path,default=ROOT/"evidence")
    parser.add_argument("--candidate",type=Path)
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    comparisons = ("turning", "quick") if "quick_crossing" in checked_sources(args.evidence) else ("turning",)
    readings={}
    for gesture in comparisons:
        readings[gesture]={}
        for case in ("before","after","bizarro","filmed_oil"):
            substitute = args.candidate if case=="after" and gesture=="turning" else None
            data = edge_reading(args.evidence,case,substitute,quick=gesture=="quick")
            data["threshold_sensitivity_pp"] = {
                str(cut):edge_reading(args.evidence,case,substitute,quick=gesture=="quick",cutoff=cut)["median_difference_pp"]
                for cut in (.12,.20)}
            readings[gesture][case]=data
            print(gesture,case,data["covered_rows"],data["median_difference_pp"],data["rows_with_10pp_darker_rim_pct"])
        compared=("before","after","filmed_oil")
        profiles={case:{r["scan_index"]:r["difference_pp"] for r in readings[gesture][case]["profiles"]}
                  for case in compared}
        shared=sorted(set.intersection(*(set(v) for v in profiles.values())))
        readings[gesture]["matched_rows"]={
            "scan_indices":shared, "count":len(shared),
            "median_difference_pp":{case:round(float(np.median([profiles[case][row] for row in shared])),2)
                                    if shared else None for case in compared}}
    if args.report:
        args.report.write_text(json.dumps(readings,indent=2)+"\n")
