"""Time a complete journal and a Studio relief movie in the current checkout."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter


def digest(data):
    return sha256(data).hexdigest()


def painting(study, output):
    sys.path.insert(0, str(Path.cwd() / "engine"))
    from measurement import f32le
    import paint

    document = paint.read(study)
    actions = document["actions"]
    journal = output / "painting.sqlite"
    start = perf_counter()
    paint.new_session(journal, dict(document, actions=[]))
    with closing(paint.Session(journal)) as session:
        ready = perf_counter()
        for revision, action in enumerate(actions):
            request = dict(action, id=f"bench-{revision}", if_revision=revision)
            if action["op"] == "stroke":
                request["preview"] = False
            assert session.handle(request)["revision"] == revision + 1
        painted = perf_counter()
        observed = session.handle(dict(op="observe"))
        finished = perf_counter()
        stats = [row["stats"] for row in session.db.execute("SELECT stats FROM events ORDER BY rev")]
        surface = f32le(session.engine.surface("free_surface_um"))
    return dict(seconds=dict(setup=ready-start, actions=painted-ready, observe=finished-painted,
                             total=finished-start), actions=len(actions), stats_sha256=digest(json.dumps(stats).encode()),
                png_sha256=digest(Path(observed["image"]).read_bytes()), surface_sha256=digest(surface))


def relief(study, output, capture_only):
    capture = output / "native"
    movie = output / "replay.mp4"
    cli = [sys.executable, "paint.py", "relief-replay"]
    environment = dict(os.environ, PATH=f"{Path.cwd() / 'engine/bin'}{os.pathsep}{os.environ['PATH']}")
    with (output / "replay.log").open("w") as log:
        start = perf_counter()
        subprocess.run([*cli, "capture", study, capture, "--every-ms", "20"], check=True, stdout=log, stderr=log)
        captured = perf_counter()
        if not capture_only:
            subprocess.run([*cli, "render", capture, movie, "--cpu", "--long-edge", "320",
                            "--fps", "24", "--hold", ".25"], check=True, stdout=log, stderr=log, env=environment)
        finished = perf_counter()
    manifest = json.loads((capture / "manifest.json").read_bytes())
    # Rebuilding the engine changes provenance even when its outputs match.
    manifest.pop("source")
    result = dict(seconds=dict(capture=captured-start), samples=len(manifest["frames"]),
                  manifest_sha256=digest(json.dumps(manifest, sort_keys=True).encode()),
                  fields_sha256=digest((capture / "fields.bin").read_bytes()))
    if not capture_only:
        result["seconds"].update(render=finished-captured, total=finished-start)
        result["movie_sha256"] = digest(movie.read_bytes())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("painting", "relief"))
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--capture-only", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    result = (painting(args.study, args.output) if args.mode == "painting" else
              relief(args.study, args.output, args.capture_only))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
