"""Open a live oil journal in a local browser. No build step."""

import argparse
import json
from pathlib import Path
import time

from . import HERE, load, serve


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scene", type=Path, default=HERE / "scene.json",
                     help="Title, journal, knife paths and lighting in JSON")
    cli.add_argument("--journal", type=Path, help="Override panel (JSON, gzipped JSON or trusted .wet checkpoint)")
    cli.add_argument("--out", type=Path, default=Path("work/voice/sittings"))
    cli.add_argument("--scale", type=int, help="Re-simulate the entire painting at this scale before viewing")
    cli.add_argument("--host", default="127.0.0.1")
    cli.add_argument("--port", type=int, default=8723)
    args = cli.parse_args()
    scene = json.loads(args.scene.read_text())
    path = args.journal or args.scene.parent / scene["journal"]
    if not path.is_file():
        cli.error(f"Cannot find {path}. Supply --journal PATH")
    start = time.monotonic()
    print(f"Opening {path} …", flush=True)
    panel = load(path, args.scale)
    print(f"Opened in {time.monotonic()-start:.2f}s", flush=True)
    with panel:
        serve(panel, scene=scene, out=args.out, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
