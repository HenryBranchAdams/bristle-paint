"""Open a live oil journal in a local browser. No build step."""

import argparse
import json
from pathlib import Path
from threading import Thread
import time
import warnings
from zipfile import BadZipFile

from . import HERE, Studio, load
from .field import Field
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
    cli.add_argument("--cold", action="store_true", help="Ignore the packaged field and local startup checkpoint")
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
    common = not (args.cold or args.journal or args.scale is not None)
    portrait = args.scene.resolve() in ((HERE/"scene.json").resolve(), (HERE.parent/"film/scene.json").resolve())
    view = scene.get("field", HERE/"portrait.field" if portrait else None)
    field = None
    if common and view:
        try:
            field = Field(args.scene.parent/view, scene, path)
        except (ValueError, KeyError, TypeError, BadZipFile, OSError) as exc:
            warnings.warn(f"Ignoring the stored field ({exc}). Reading the live panel instead", stacklevel=1)
    checkpoint = Path("work/voice/Before-the-Second-Syllable.wet")
    use_local = common and portrait and not args.base and not args.cache_dir and checkpoint.is_file()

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
        httpd.field = field
        print(f"Opening {path}\nJournals go to {args.out}\n"
              f"http://{args.host}:{httpd.server_port}/", flush=True)
        thread = Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        panel = None
        try:
            if use_local:
                try:
                    panel = load(path, base=checkpoint, progress=progress)
                except (ValueError, KeyError, RuntimeError, OSError) as exc:
                    warnings.warn(f"Cannot reuse {checkpoint} ({exc}). Replaying the journal", stacklevel=1)
            if panel is None:
                panel = load(path, args.scale, cache_dir=args.cache_dir, progress=progress, base=args.base)
            progress("Reading the oil surface")
            studio = Studio(panel, scene, args.out)
            if field:
                try:
                    field.verify(studio, progress)
                except (ValueError, KeyError, BadZipFile, OSError) as exc:
                    httpd.field = None
                    warnings.warn(f"Stored field rejected ({exc}). Reload to see the live material", stacklevel=1)
            httpd.studio = studio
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
