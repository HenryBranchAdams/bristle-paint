# What the Wall Kept replay benchmark

Recorded November 22, 2026 on a MacBook Pro with an Apple M1 Pro, 16 GiB RAM and macOS 27.2.1. The run used Metal through wgpu, Rust 1.98.0, the locked FFrames 1.3.0 build and adapter revision `f55e4ec670b90f6f56995399dd93df3d75b96754`.

## Capture

Use the archived `what-the-wall-kept/relief/native` directory. Its 2560 × 1440 grid has a 112.5 µm pitch. It contains 5,799 paired native states and 5,080 completed strokes through action revision 10,165.

| Identity | Value |
| --- | --- |
| `manifest.json` SHA-256 | `e258ae09c5aac34833d7d7b0fbec1740e6dd13fedb3e95b6c10f2d2e0dc91580` |
| `fields.bin` SHA-256 | `7f3d2b4ab7f71b895dddba5fb3bd225b5f53b92ff562466f0d9c831b4377b527` |
| Engine source revision | `7a98f47c057c36d5b666a70b45a8e514b02899d5` |
| Engine ID | `9c1dc08383febbb4ba0734b92c0992c8185b52dbeaa980a820c7f1bdcc32143f` |
| Native kernel ID | `cda2d0211acac5e6` |
| Study SHA-256 | `a8f5f1e5f89a944eed26e29ff6b65c2e69eb753a229532dec3e16c267122c53f` |

## Reproduce

From the repository root, using the recorded adapter revision, set `BRISTLE_CAPTURE_DIR` to the archived native directory. The measured build used cached dependencies. Use a new output path for subsequent runs.

```sh
mkdir -p work/fframes-issue-1
fframes-cargo build --manifest-path integrations/fframes/Cargo.toml --release --locked --offline
/usr/bin/time -l python3 paint.py relief-replay render "$BRISTLE_CAPTURE_DIR" \
  work/fframes-issue-1/what-the-wall-kept.mp4 --long-edge 1920 --fps 30 --speed 15 --hold 1.5 \
  > work/fframes-issue-1/full-result.json 2> work/fframes-issue-1/full-run.log
```

## Result

The 1,599.53-second native sequence rendered to 6,765 frames at 1920 × 1080 and 30 fps. The one-frame-per-sample minimum added 3,521 frames at the requested playback speed. A complete decode verified 225.5 seconds of H.264, YUV420p and BT.709 color metadata.

The timed command took 279.66 seconds after building the renderer. Maximum resident memory was 998,621,184 bytes, about 0.93 GiB. The earlier run at `584b03b` took 232.43 seconds with about 1.0 GiB maximum resident memory at the same output settings. These are whole-run measurements, including setup and encoding.

The clip is retained in the painting workspace at `work/fframes-issue-1/what-the-wall-kept.mp4`. Its SHA-256 is `914a7ef38724ce3dcbec3d155cef0adc4f59aff10f24b3716e26244bc19c2e6d`.
