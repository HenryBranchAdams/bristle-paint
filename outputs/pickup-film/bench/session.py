"""Exercise the physical-scale option through the headless agent's public CLI."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image
from smudges import HERE, scale_doc


def run(*args, messages=()):
    command = [sys.executable, str(HERE.parent / 'agent/paint.py'), *map(str, args)]
    lines = ''.join(json.dumps(m) + '\n' for m in messages)
    output = subprocess.run(command, input=lines, text=True, capture_output=True, check=True)
    results = [json.loads(line) for line in output.stdout.splitlines()]
    assert all(r.get('ok', True) for r in results), results
    return results


def check(root):
    fixture = json.loads((HERE.parent / 'studies/two-clean-landings.json').read_text())
    study = scale_doc(fixture, 3, True)
    config = dict(study, actions=[])
    initial = root / 'blank.json'
    initial.write_text(json.dumps(config))
    journal, branch = root / 'painting.sqlite', root / 'fork.sqlite'
    messages = []
    for revision, action in enumerate(study['actions']):
        message = dict(action, id=str(revision + 1), if_revision=revision)
        if action['op'] == 'stroke':
            message['preview'] = False
        messages.append(message)
    box = [643, 101, 349, 131]
    data = run('serve', journal, '--study', initial, messages=[
        *messages, dict(messages[-2], preview=box), {'op': 'observe'}, {'op':'quit'}])
    for receipt in data[1:1 + len(messages)]:
        assert 'image' not in receipt and not receipt['repeated']
    retried, final = data[-3:-1]
    assert retried['repeated'] and retried['revision_id'] == data[-5]['revision_id']
    assert final['last_stroke']['pickup_film_deposited'] > 0

    # A fork replays the same wet brush and lands it on bare canvas independently.
    cut = len(messages) - 2
    run('fork', journal, cut, branch)
    forked = run('serve', branch, messages=[*messages[cut:], {'op':'observe'}])[-1]
    assert forked['revision_id'] == final['revision_id']
    assert Path(forked['image']).read_bytes() == Path(final['image']).read_bytes()
    # Request a crop that was never cached for the final revision after restarting.
    opened = run('serve', journal, messages=[{'op':'observe', 'crop':box}])[-1]
    assert opened['revision_id'] == final['revision_id']
    exported, image = root / 'study.json', root / 'replay.png'
    run('export', journal, exported)
    saved = json.loads(exported.read_text())
    assert saved['canvas']['pixels_per_unit'] == 3 and saved['actions'] == study['actions']
    replay = run('render', exported, image)[0]
    assert image.read_bytes() == Path(final['image']).read_bytes()
    with Image.open(image) as full, Image.open(opened['image']) as cutout:
        x,y,w,h = box
        assert full.size == (config['canvas']['width'], config['canvas']['height'])
        assert cutout.size == (w,h)
        assert full.crop((x,y,x+w,y+h)).tobytes() == cutout.tobytes()
    # Compare the historical retry crop to a fresh render at that revision as well.
    earlier = root / 'previous.png'
    run('render', exported, earlier, '--at', retried['revision'])
    with Image.open(earlier) as older, Image.open(retried['image']) as crop:
        assert older.crop((x,y,x+w,y+h)).tobytes() == crop.tobytes()
    return dict(kernel=data[0]['kernel'], pixels_per_unit=3, revision=final['revision'],
        revision_id=final['revision_id'], native_size=list(full.size),
        image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
        pickup_film_last_stroke=replay['last_stroke']['pickup_film_deposited'],
        hidden_preview=True, historical_retry_exact=True, fork_exact=True,
        native_crop_exact=True, restart_exact=True, export_replay_exact=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        receipt = check(Path(tmp))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + '\n')
