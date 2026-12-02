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


def file_hash(path):
    result = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def painting(study, output, preview_divisor, checkpoint_mib):
    sys.path.insert(0, str(Path.cwd() / "engine"))
    from measurement import f32le
    import paint

    document = paint.read(study)
    actions = document["actions"]
    journal = output / "painting.sqlite"
    budget = None if checkpoint_mib is None else checkpoint_mib * paint.MIB
    previews = []
    start = perf_counter()
    paint.new_session(journal, dict(document, actions=[]))
    with closing(paint.Session(journal, checkpoint_budget=budget)) as session:
        ready = perf_counter()
        for revision, action in enumerate(actions):
            request = dict(action, id=f"bench-{revision}", if_revision=revision)
            if action["op"] == "stroke":
                request["preview"] = preview_divisor is not None
                if preview_divisor is not None:
                    request["view_divisor"] = preview_divisor
            reply = session.handle(request)
            assert reply["revision"] == revision + 1
            if "image" in reply:
                previews.append(Path(reply["image"]))
        painted = perf_counter()
        observed = session.handle(dict(op="observe"))
        finished = perf_counter()
        stats = [row["stats"] for row in session.db.execute("SELECT stats FROM events ORDER BY rev")]
        surface_field = "free_surface_um" if "ground_map" in document["canvas"] else "amount"
        surface = f32le(session.engine.surface(surface_field))
        if budget is not None:
            saving = perf_counter()
            checkpoint = session.checkpoint()
            save_s = perf_counter() - saving
    result = dict(seconds=dict(setup=ready-start, actions=painted-ready, observe=finished-painted,
                               total=finished-start), actions=len(actions), stats_sha256=digest(json.dumps(stats).encode()),
                  png_sha256=file_hash(Path(observed["image"])), surface_field=surface_field,
                  surface_sha256=digest(surface))
    if budget is not None:
        reopening = perf_counter()
        with closing(paint.Session(journal, checkpoint_budget=budget)) as restored:
            restored.sync()
            restore_s = perf_counter() - reopening
            assert restored.checkpoint_status["status"] == "restored"
            assert restored.digest == observed["revision_id"]
            assert f32le(restored.engine.surface(surface_field)) == surface
        result["seconds"].update(checkpoint_save=save_s, checkpoint_restore=restore_s)
        result["checkpoint_bytes"] = checkpoint["bytes"]
    if previews:
        result["previews_sha256"] = digest("".join(file_hash(path) for path in previews).encode())
    return result


def relief(study, output, capture_only, renderer_dir, interval, long_edge):
    capture = output / "native"
    movie = output / "replay.mp4"
    cli = [sys.executable, "paint.py", "relief-replay"]
    renderer_dir = renderer_dir.resolve() if renderer_dir is not None else Path.cwd() / "engine/bin"
    environment = dict(os.environ, PATH=f"{renderer_dir}{os.pathsep}{os.environ['PATH']}")
    with (output / "replay.log").open("w") as log:
        start = perf_counter()
        subprocess.run([*cli, "capture", study, capture, "--every-ms", str(interval)], check=True, stdout=log, stderr=log)
        captured = perf_counter()
        if not capture_only:
            subprocess.run([*cli, "render", capture, movie, "--cpu", "--long-edge", str(long_edge),
                            "--fps", "24", "--hold", ".25"], check=True, stdout=log, stderr=log, env=environment)
        finished = perf_counter()
    manifest = json.loads((capture / "manifest.json").read_bytes())
    # Rebuilding the engine changes provenance even when its outputs match.
    manifest.pop("source")
    result = dict(seconds=dict(capture=captured-start), samples=len(manifest["frames"]),
                  manifest_sha256=digest(json.dumps(manifest, sort_keys=True).encode()),
                  fields_sha256=file_hash(capture / "fields.bin"))
    if not capture_only:
        result["seconds"].update(render=finished-captured, total=finished-start)
        result["movie_sha256"] = file_hash(movie)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("painting", "relief"))
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--capture-only", action="store_true")
    parser.add_argument("--preview-divisor", type=int, help="write a preview at each stroke at this view scale")
    parser.add_argument("--checkpoint-mib", type=int, help="time a checkpoint save and restore with this budget")
    parser.add_argument("--renderer-dir", type=Path, help="directory containing the bristle-relief binary to time")
    parser.add_argument("--every-ms", type=float, default=20, help="native relief sampling interval")
    parser.add_argument("--long-edge", type=int, default=320, help="long edge of the rendered relief movie")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    result = (painting(args.study, args.output, args.preview_divisor, args.checkpoint_mib) if args.mode == "painting" else
              relief(args.study, args.output, args.capture_only, args.renderer_dir, args.every_ms, args.long_edge))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
