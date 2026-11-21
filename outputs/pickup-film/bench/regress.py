"""Run v4's unmodified mark, transport and JSONL regression suite on a candidate."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('engine',type=Path)
parser.add_argument('fixtures',type=Path)
parser.add_argument('report',type=Path)
args=parser.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    for file in ('paint.py','engine.py'):
        shutil.copyfile(args.engine/file,d/file)
    shutil.copytree(args.engine/'src',d/'src')
    shutil.copytree(args.fixtures/'studies',d/'studies')
    shutil.copyfile(args.fixtures/'verify.py',d/'verify.py')
    subprocess.run([sys.executable,str(d/'verify.py'),'--report',str(args.report.resolve())],check=True)
