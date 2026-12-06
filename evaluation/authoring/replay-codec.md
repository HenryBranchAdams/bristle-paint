# Replay field codec bake-off

Run with Python 3.14+ against trusted local native capture folders:

```sh
python3 evaluation/authoring/replay_codec.py CAPTURE_A CAPTURE_B
```

The probe reconstructs each unique canonical field from a v1 archive, verifies
its exact length and SHA-256, and tests bytes-exact compression roundtrips.
It preserves RGB order, shuffles the four byte lanes of each little-endian
float height separately, and applies Zstandard per field. Prepared ground is
height-only. This is not a change to the archive contract.

Example Mac results (median of 9; 13 unique fields per capture including
prepared ground; I/O, verification, renderer and caching excluded):

| Capture | zlib-1 bytes | shuffled zstd-3 bytes | encode ms | decode ms |
|---|---:|---:|---:|---:|
| Last Light at the Cut V | 2,402,445 | 1,962,037 | 66.435 → 7.468 | 7.853 → 3.183 |
| Wet-edge diagnostic | 1,773,265 | 1,610,585 | 115.375 → 5.704 | 5.170 → 2.127 |

Unshuffled zstd-1 was larger than zlib-1 on both captures. These are codec
microbenchmarks on two stills, not evidence of replay FPS; results include
the Python shuffle cost but not a Rust decoder.

A production candidate should use a new archive version, keep writing v1 by
default, and accept both versions in Rust. Derive shuffle layout from the
registered tile or ground shape, decode only up to the expected bytes plus
one, bound decoder window memory, and checksum canonical bytes after
unshuffle. Require matched rendered frames, malformed-frame rejection,
and a changing multi-frame capture before considering a default switch.

## Opt-in capture

```sh
python -m pip install zstandard
python paint.py relief-replay capture STUDY ARCHIVE --codec zstd-shuffle
```

This writes v2; omitting the flag still writes v1, with no Python dependency
required. Use a rebuilt FFrames adapter. Each v2 field has exactly one
Zstandard frame; only the f32 height lanes are shuffled. The reader limits
the decoder window and caps decompressed output at the registered size plus
one byte, then validates canonical bytes against the original checksum.
