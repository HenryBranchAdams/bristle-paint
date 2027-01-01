"""Replay the actual counterproof and move just the final loaded pull."""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from bristle_paint import Impasto
from experiments.voice.easel import LIGHT, archive

HERE = Path(__file__).parent


def proofs(out):
    out.mkdir(exist_ok=True, parents=True)
    scene = json.loads((HERE / "shelter.json").read_text())
    journal = json.loads(gzip.decompress((HERE / scene["journal"]).read_bytes()))
    actions = journal["actions"]
    contact = next(i for i, op in enumerate(actions) if op["op"] == "fold")
    with Impasto.replay(journal, at=contact) as p:
        archive(p, out / "before-contact.json.gz")
        # Verify the interactive press matches the one used to paint the ship.
        fold = json.loads((HERE / "contact.json").read_text())["print"]
        report = p.fold(**fold)
        print("Cloth to water", report["to_source"] * 1000, "nL")
        print("Water to cloth", report["to_target"] * 1000, "nL")
        p.resume(dict(journal, actions=actions[:-1]))

        # The two outer positions differ by 11 cells across and two up.
        for name, dx, dy in (("left", -6, 1), ("original", 0, 0), ("right", 5, -1)):
            path = [[x + dx, y + dy] for x, y in actions[-1]["points"]]
            last = dict(actions[-1], points=path)
            with p.fork() as q:
                q.resume(dict(journal, actions=[*actions[:-1], last]))
                if dx or dy:
                    archive(q, out / f"{name}.json.gz")
                with q.plate() as plate:
                    plate.render(str(out / f"{name}.png"), crop=(105, 90, 226, 246),
                                 size=(452, 492), **LIGHT)
                print(name, q.stats()["wet"] * 1000, "nL")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    proofs(parser.parse_args().out)
