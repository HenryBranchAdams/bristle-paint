"""Regenerate the six stroke experiments, measured datasets, optical checks and figures."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


BASE = Path(__file__).resolve().parents[1]


def run(script, *args, **kwargs):
    subprocess.run([sys.executable, str(script), *map(str, args)], check=True, **kwargs)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=BASE, help="destination for figures and evidence")
    p.add_argument("--previous-agent", type=Path, help="pickup-film agent directory with sibling studies")
    p.add_argument("--v4-fixtures", type=Path, help="v4 package containing verify.py and studies")
    a = p.parse_args()
    out = a.output.resolve()
    evidence = out / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    bench, sources = BASE / "bench", BASE / "sources"
    run(bench / "references.py", sources / "Ranquet-2023.pdf", sources / "fgp1.png", evidence)
    run(bench / "optics.py", sources / "paintouts_reflectance.csv", sources / "wavelengths.txt",
        sources / "oilpaint.rs", evidence)
    run(bench / "coupons.py", evidence)
    run(bench / "leveling.py", evidence / "leveling-reference.json")
    with tempfile.TemporaryDirectory() as scratch:
        env = dict(os.environ, MPLCONFIGDIR=scratch, XDG_CACHE_HOME=scratch)
        run(bench / "leveling_2d.py", evidence, env=env)
        run(bench / "figures.py", out, env=env)
    if a.previous_agent:
        run(bench / "verify.py", a.previous_agent, evidence / "verification.json")
    if a.v4_fixtures:
        with tempfile.TemporaryDirectory() as scratch:
            clean = Path(scratch) / "agent"
            shutil.copytree(BASE / "agent", clean, ignore=shutil.ignore_patterns("bin", "__pycache__", "studies"))
            shutil.copytree(a.v4_fixtures / "studies", clean / "studies")
            shutil.copyfile(a.v4_fixtures / "verify.py", clean / "verify.py")
            run(clean / "verify.py", "--report", evidence / "v4-regressions.json", stdout=subprocess.DEVNULL)
