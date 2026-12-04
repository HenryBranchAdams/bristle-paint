# FFrames relief replay

```sh
python3 paint.py relief-replay capture work/painting.sqlite work/replay --journal
python3 paint.py relief-replay still work/replay work/painting.png
python3 paint.py relief-replay render work/replay work/painting.mp4
```

Build with `cargo install --path integrations/fframes --locked`. The pinned Linux x86-64 FFmpeg archive needs x264 ABI 163, available on Ubuntu 22.04. The build also needs pkg-config, Clang, and NASM.
