"""Replay a freshly dipped flat at a fixed gross load and frozen internal feed."""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence"
FEED = ROOT.parent / "flat-oil-feed"
TIP = ROOT.parent / "flat-oil-tip-load"
PLAN = Path(__file__).with_name("protocol.json")
PLAN_DATA = json.loads(PLAN.read_text())
FEED_FIT = FEED / "evidence/discharge-fit.json"
SETTINGS = json.loads(FEED_FIT.read_text())["selected"]
sys.path.insert(0, str(ROOT / "agent"))
import engine
sys.path.insert(1, str(FEED / "bench"))
import experiment
if "BRISTLE_REALBRUSH_ARCHIVE" in os.environ:
    experiment.smudges.ARCHIVE = Path(os.environ["BRISTLE_REALBRUSH_ARCHIVE"])


def study(pair, fit, scale, donor, receiver):
    doc = experiment.study(pair, fit, scale, SETTINGS)
    fractions = {"donor": donor, "receiver": receiver}
    for action in doc["actions"]:
        if action["op"] == "load":
            action["coat_fraction"] = fractions[action["brush"]]
    return doc


def selection():
    fit = json.loads((OUT / "fit.json").read_text())
    if (fit["kernel"] != engine.NATIVE_ID or fit["protocol_sha256"] != experiment.sha(PLAN)
            or fit["feed_sha256"] != experiment.sha(FEED_FIT)):
        raise ValueError("rerun the dip preparation fit for the current inputs")
    return fit["selected"]


def donor_selection():
    path = Path(__file__).with_name("donor-design.json")
    fit = json.loads((OUT / "donor-fit.json").read_text())
    if fit["design_sha256"] != experiment.sha(path) or fit["common_fit_sha256"] != experiment.sha(OUT/"fit.json"):
        raise ValueError("rerun the donor-only selection")
    return fit["selected"]
