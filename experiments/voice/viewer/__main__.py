"""Open a live oil journal in a local browser. No build step."""

import argparse
import json
from pathlib import Path
from threading import Thread
import time

from . import HERE, Studio, load
from .http import server


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scene", type=Path, default=HERE / "scene.json",
                     help="Title, journal, knife paths and lighting in JSON")
    cli.add_argument("--journal", type=Path, help="Override panel (JSON, gzipped JSON or trusted .wet checkpoint)")
    cli.add_argument("--base", type=Path, help="Replay only the continuation of a verified .wet starting panel")
    cli.add_argument("--out", type=Path, default=Path("work/voice/sittings"))
    cli.add_argument("--cache-dir", type=Path,
                     help="Save verified wet checkpoints here for faster future starts (can require several GB)")
    cli.add_argument("--scale", type=int, help="Re-simulate the entire painting at this scale before viewing")
    cli.add_argument("--host", default="127.0.0.1")
    cli.add_argument("--port", type=int, default=8723)
    args = cli.parse_args()
    scene = json.loads(args.scene.read_text())
    path = args.journal or args.scene.parent / scene["journal"]
    if not path.is_file():
        cli.error(f"Cannot find {path}. Supply --journal PATH")
    start = time.monotonic()
    logged = -10

    def progress(label, count=None, total=None):
        nonlocal logged
        elapsed = time.monotonic()-start
        httpd.opening = dict(title=scene.get("title"), label=label, count=count, total=total,
                             seconds=round(elapsed))
        if count is None or count == total or elapsed-logged > 10:
            logged = elapsed
            step = f" · {count:,} / {total:,}" if total else ""
            print(f"{elapsed:6.1f}s  {label}{step}", flush=True)

    with server(None, (args.host, args.port)) as httpd:
        print(f"Opening {path}\nJournals go to {args.out}\n"
              f"http://{args.host}:{httpd.server_port}/", flush=True)
        thread = Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        panel = None
        try:
            panel = load(path, args.scale, cache_dir=args.cache_dir, progress=progress, base=args.base)
            progress("Reading the oil surface")
            httpd.studio = Studio(panel, scene, args.out)
            print(f"Opened {panel.width} × {panel.height} at {panel.pitch_um:g} µm"
                  f" in {time.monotonic()-start:.2f}s", flush=True)
            thread.join()
        except KeyboardInterrupt:
            pass
        finally:
            httpd.shutdown()
            if httpd.studio is not None:
                httpd.studio.close()
            elif panel is not None:
                panel.close()


if __name__ == "__main__":
    main()
