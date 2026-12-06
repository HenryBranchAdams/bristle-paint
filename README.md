# Bristle Paint

A headless oil-paint simulator. Paint is stored as a SQLite journal of
repeatable gestures; the native engine can render pigment, relief and replay
captures from those gestures.

## Run from a checkout

You need Python 3.10+ and a C++17 compiler (Clang or GCC).

```sh
make build-native
python3 paint.py capabilities
python3 paint.py serve work/study.sqlite --context
```

The prebuild uses the same source hash and deterministic flags as the
lazy compiler (`-O3 -fno-fast-math -ffp-contract=off`). It writes the kernel
to `engine/bin`. The CLI can still compile to a local cache if you skip this
step. Set `CXX` to select a compiler. Don't copy a native binary to another
platform or commit generated binaries or painting journals.

## Install the headless CLI

```sh
python3 -m pip install .
bristle-paint capabilities
```

This is a source-backed Python install, not a bundled native binary. It
includes the kernel sources and paint materials and still needs a compiler.
For the live web viewer and FFrames replay rendering, use a checkout and
build the corresponding integration. The headless install does not include
a built browser app or Rust renderer.

## Checks

```sh
python3 -m pip install -r requirements-test.txt
make check-artifacts check-engine
```

Run `npm ci` in `integrations/web-viewer` before `make check-viewer`.
For the native replay renderer and its checks, use `make check-fframes`.
See the [replay guide](.agents/skills/bristle-replay/SKILL.md) for journal capture
and rendering commands.
