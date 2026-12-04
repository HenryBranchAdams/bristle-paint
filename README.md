# Bristle Paint

Bristle Paint is a headless oil-paint simulator with SQLite journals. You need Python 3.10+ and a C++17 compiler. The native kernel builds on first use.

## Start a painting

```sh
python3 paint.py capabilities --configuration setup
mkdir -p work
python3 paint.py serve work/painting.sqlite --context
```

Pass an existing journal to resume it. Run `python3 paint.py --help` for other commands.

[Live viewer](integrations/web-viewer/README.md) · [FFrames replay](integrations/fframes/README.md)

## Checks

```sh
python3 -m pip install -r requirements-test.txt
npm --prefix integrations/web-viewer ci
make check
```

The browser check uses the Playwright Chromium install, `/usr/bin/chromium`, or the executable specified by `CHROMIUM`.
