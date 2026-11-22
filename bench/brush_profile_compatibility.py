"""Verify journals created and checkpointed by the actual pre-profile engine."""

from contextlib import closing
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
mode, output, engine_directory = sys.argv[1:]
output = Path(output)
sys.path.insert(0, engine_directory)
from paint import Session, new_session


def snapshot(session):
    session.sync()
    brush = session.engine
    return dict(
        revision=session.revision,
        revision_id=session.digest,
        history_engine=session.history_engine,
        stats=brush.stats(),
        rgb=sha256(brush.pixels(albedo=True)[2]).hexdigest(),
        **{name: sha256(brush.surface(name).tobytes()).hexdigest()
           for name in ("tracer", "amount", "free_surface_um")},
        hairs={name: sha256(brush.hair_states(name)).hexdigest() for name in brush.brushes},
    )


paths = {
    "brush": ROOT / "studies" / "artist-flat.json",
    "combined": ROOT / "outputs/paint-physics/evidence/cutbank-at-dusk/Cutbank-at-Dusk.json.gz",
}
output.mkdir(parents=True, exist_ok=True)
report_path = output / "compatibility.json"
if mode == "baseline":
    report = {}
    for name, study in paths.items():
        journal = output / f"{name}.sqlite"
        with (gzip.open(study, "rt") if study.suffix == ".gz" else study.open()) as stream:
            new_session(journal, json.load(stream))
        with closing(Session(journal, checkpoint_budget=64 * 1024**2)) as session:
            report[name] = snapshot(session)
            session.checkpoint()
    report_path.write_text(json.dumps(report, indent=2) + "\n")
elif mode == "verify":
    report = json.loads(report_path.read_text())
    for name in paths:
        journal = output / f"{name}.sqlite"
        with closing(Session(journal, checkpoint_budget=64 * 1024**2)) as session:
            assert snapshot(session) == report[name], name
            assert session.checkpoint_status["status"] == "ignored"
            print(f"{name}: exact native replay at revision {session.revision}; old checkpoint ignored")
else:
    raise ValueError("use baseline or verify")
