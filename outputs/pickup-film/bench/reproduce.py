"""Rebuild the two kernels, replay the studies and generate the comparison sheets."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image, ImageChops
from smudges import ARCHIVE, EXPECTED_ARCHIVE, HERE
from plates import main as plates
from score import main as score

PACKAGE = HERE.parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(script, args, log):
    cmd = [sys.executable, str(script), *map(str,args)]
    with log.open('w') as stream:
        result = subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'{script.name} failed. See {log}\n' + log.read_text()[-1600:])


def build(source, destination, log):
    (destination/'src').mkdir(parents=True,exist_ok=True)
    for name in ('engine.py','paint.py','src/bristle.cpp'):
        shutil.copyfile(source/name,destination/name)
    invoke(destination/'paint.py',['build'],log)
    return destination


def main(args):
    work, out, fixtures = args.work.resolve(), args.output.resolve(), args.fixtures.resolve()
    archive = args.archive.resolve()
    frozen = json.loads((HERE/'frozen.json').read_text())
    assert all(digest(PACKAGE/file) == checksum for file,checksum in frozen['files'].items())
    assert digest(archive) == EXPECTED_ARCHIVE
    logs = work/'logs'
    logs.mkdir(parents=True,exist_ok=True)
    controls = out/'evidence'
    controls.mkdir(parents=True,exist_ok=True)
    engines = {
        'v4': build(args.baseline_agent or fixtures,work/'build/v4',logs/'build-v4.log'),
        'new': build(PACKAGE/'agent',work/'build/new',logs/'build-new.log')}
    tasks = []
    dev, held = frozen['old_development_ids'], frozen['unseen_test_ids']
    for mode, engine in engines.items():
        prefix = ['--engine',engine,'--archive',archive]
        def smudge(folder, cases, extra=()):
            tasks.append((str(folder).replace('/','_'), HERE/'smudges.py',
                          [*prefix,'--out',work/folder,'--cases',*cases,*extra]))
        smudge('v4-dev' if mode=='v4' else 'final-dev',dev)
        smudge(mode+'-held',held)
        smudge(mode+'-early-lift',held,['--release-widths','1.25'])
        calibrated = ['--calibrated'] if mode=='new' else []
        for scale in (1,2,4):
            smudge(Path('material-scale')/f'{mode}-{scale}',range(12),
                   ['--geometry','.38','--scale',scale,*calibrated])
            name = f'{mode}-{scale}'
            tasks.append(('landings-'+name,HERE/'landings.py',
                         ['--engine',engine,'--out',work/'landings'/name,'--scale',scale,*calibrated]))
        if mode=='new':
            smudge('material-scale/new-pixel-4',range(12),['--geometry','.38','--scale',4])
            for scale in (2,4):
                smudge(f'full-density/new-{scale}',range(12),['--scale',scale,'--calibrated'])
    tasks.extend([
        ('regress',HERE/'regress.py',[engines['new'],fixtures,work/'final-checks.json']),
        ('loaded-crossing',HERE/'ridge.py',[engines['new'],work/'final-rim',fixtures]),
        ('native-scans',HERE/'native_scans.py',[engines['new'],archive,work/'native-scans']),
        ('session',HERE/'session.py',[work/'scaled-session.json'])])
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(invoke,script,params,logs/(name+'.log')):name for name,script,params in tasks}
        for f in as_completed(futures):
            f.result()
            print(f'Finished {futures[f]}',flush=True)

    score(work,controls)
    plates(work,out,archive,fixtures)
    for src,dst in [(work/'scaled-session.json','scaled-session.json'),
                    (work/'final-checks.json','v4-regressions.json'),
                    (work/'final-rim/ridge.json','loaded-crossings.json'),
                    (work/'native-scans/summary.json','scanner-resolution.json'),
                    (work/'landings/new-4/landing-native.png','first-landing-native-4x.png')]:
        shutil.copyfile(src,controls/dst)
    example = PACKAGE/'studies/pickup-smudge-10.json'
    assert example.read_bytes() == (work/'final-dev/smudge10/gesture.json').read_bytes()
    replay = work/'demo-replay.png'
    invoke(PACKAGE/'agent/paint.py',['render',example,replay],logs/'packaged-demo.json')
    with Image.open(replay) as full, Image.open(work/'final-dev/smudge10/after.png') as recorded:
        clipped = full.crop((24,24,24+recorded.width,24+recorded.height))
        assert ImageChops.difference(clipped,recorded).getbbox() is None
    case = work/'full-density/new-4/smudge4'
    (out/'studies').mkdir(exist_ok=True)
    high_study = out/'studies/pickup-smudge-04-4x.json'
    shutil.copyfile(case/'gesture.json',high_study)
    native = controls/'Mark-04-at-4x.png'
    invoke(PACKAGE/'agent/paint.py',['render',high_study,native],logs/'packaged-4x.json')
    with Image.open(native) as full, Image.open(case/'after.png') as recorded:
        clipped = full.crop((96,96,96+4*recorded.width,96+4*recorded.height))
        averaged = clipped.resize(recorded.size,Image.Resampling.BOX)
        assert ImageChops.difference(averaged,recorded).getbbox() is None
    files = ['Film-after-pickup.png','Eight-oil-smudges.jpg','Render-resolution.png','Loaded-crossing.png',
             'evidence/scores.json','evidence/per-mark.csv','evidence/scaled-session.json','evidence/loaded-crossings.json',
             'evidence/Mark-04-at-4x.png','studies/pickup-smudge-04-4x.json','evidence/scanner-resolution.json']
    receipt = dict(kernels=json.loads((controls/'scores.json').read_text())['native_kernels'],
        archive=EXPECTED_ARCHIVE,complete=True,replay_jobs=len(tasks),packaged_demo_matches=True,
        packaged_demo_sha256=digest(replay), proof_sha256={p:digest(out/p) for p in files})
    (controls/'reproduction.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,default=ARCHIVE)
    parser.add_argument('--fixtures',type=Path,default=PACKAGE.parent/'bristle-paint-v4')
    parser.add_argument('--baseline-agent',type=Path,help='Optional v4 service bundle with the same native kernel.')
    parser.add_argument('--work',type=Path,default=ARCHIVE.parent.parent/'pickup-film')
    parser.add_argument('--output',type=Path,default=PACKAGE)
    parser.add_argument('--workers',type=int,choices=range(1,5),default=3)
    main(parser.parse_args())
