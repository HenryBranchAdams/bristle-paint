# FFrames relief replay

Capture a journal’s native color and height fields, then render a still or H.264 movie.

```sh
python3 paint.py relief-replay capture work/painting.sqlite work/replay --journal
python3 paint.py relief-replay still work/replay work/painting.png
python3 paint.py relief-replay render work/replay work/painting.mp4
```

Use `--help` on `capture`, `still`, or `render` for crop, lighting, camera, and timing options. Capture needs a physically mapped canvas. Stills default to the last sample. `--cpu` selects software rendering.

## Build

Use a compatible `bristle-relief` on `PATH` or build the locked adapter with Rust 1.98.0. The pinned Linux x86-64 FFmpeg build needs the x264 ABI 163 provided by `libx264-dev` on Ubuntu 22.04. Install `pkg-config`, `clang`, and `nasm` as well.

```sh
cd integrations/fframes
cargo install --path . --locked
cargo test --locked --release
```

Add `--no-default-features` for a software-only build. The Python CLI can build the adapter through Cargo when a compatible executable is unavailable.
