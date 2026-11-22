# Issue 16 acceptance run

The native reference and candidate were consecutive runs of the same clean commit, `e57635d2683aedeee1889a95f4afe10561964f1f`, on an Intel Xeon Platinum 8573C Linux host. Three independently reset journals per case per run show the variation on this host. All 28 baseline/candidate artifact hashes checked out. The final journal observations matched independent native replay in every repeat.

| Operation | Compact reference | Compact candidate | Painting reference | Painting candidate |
| --- | ---: | ---: | ---: | ---: |
| Warm action sequence | 0.0298 ± 0.0092 | 0.0240 ± 0.0017 | 7.9923 ± 0.1226 | 7.2678 ± 0.3194 |
| Native crop | 0.0027 ± 0.0007 | 0.0036 ± 0.0000 | 0.0042 ± 0.0007 | 0.0053 ± 0.0008 |
| Full observation | 0.0041 ± 0.0015 | 0.0033 ± 0.0006 | 0.0572 ± 0.0036 | 0.0588 ± 0.0009 |
| Reconstruct and observe crop | 0.0389 ± 0.0126 | 0.0222 ± 0.0040 | 7.4282 ± 0.0438 | 7.4034 ± 0.7728 |
| Checkpoint save | 0.0230 ± 0.0006 | 0.0225 ± 0.0093 | 1.8108 ± 0.1413 | 1.8312 ± 0.1730 |
| Restore and observe crop | 0.0466 ± 0.0014 | 0.0302 ± 0.0057 | 0.5478 ± 0.0613 | 0.6329 ± 0.0804 |
| Offline replay through PNG write | 0.0242 ± 0.0078 | 0.0175 ± 0.0024 | 8.4439 ± 0.6488 | 7.7470 ± 0.6985 |

Values are median seconds ± median absolute deviation (MAD), rounded to four decimals. The 600 × 300 painting journal was 1,007,616 bytes and its checkpoint was 27,001,310 bytes. Injecting 0.500 s inside the timed compact edit sequence increased its median by 0.5041 s, with matching image hashes. The real changed-leveling run reported `incompatible_workload`.

## Sustained software WebGL

Chromium 156.0.8078.79 used ANGLE Vulkan SwiftShader, DPR 1 and antialiasing. The 600 × 300 surface exercised 361,802 triangles. After one retained warm-up, every window committed nine actions and admitted seven distinct revisions. The encoder emitted all 63 revisions during this run. A slow consumer and reconnect exercised full-frame recovery. The viewer's peak geometry, texture and program counts at admission were 1, 2 and 1 respectively in each window.

| Measured window | Journal revision | Commit to CPU admission, median ± MAD (ms) | Journal process RSS (KiB) |
| ---: | ---: | ---: | ---: |
| 1 | 18 | 252.4 ± 113.9 | 89,252 |
| 2 | 27 | 245.5 ± 52.9 | 90,104 |
| 3 | 36 | 258.9 ± 65.6 | 90,116 |
| 4 | 45 | 279.0 ± 68.3 | 90,124 |
| 5 | 54 | 201.5 ± 65.4 | 90,136 |
| 6 | 63 | 292.2 ± 43.9 | 90,148 |

All seven reloads recovered identical RGB and float32 heights. At revision 63 the live and direct-native payload SHA-256 was `51682a53f5542baa33733225d27e54e64b05198290a3eb3d82e6f6552484b950`. Timing includes poll wait and Playwright delivery of the CPU-apply event. The raw live receipt contains correlated timestamps, transport samples, byte counts, viewer counters, solver, extraction and encoding timings. Physical scanout and GPU completion are outside this boundary.

## Reproduce or inspect

The archive contains the original v1 receipts, command logs, PNGs and comparison outputs. Extract it in a fresh folder. The shared comparator rechecks every artifact digest. See the [run commands and measurement boundaries](../../performance.md).

```sh
mkdir -p work/issue16-recorded
tar -xzf evaluation/evidence/issue-16/receipts.tar.gz -C work/issue16-recorded
python evaluation/evaluate.py compare work/issue16-recorded/reference work/issue16-recorded/candidate work/rechecked-native
python evaluation/evaluate.py compare work/issue16-recorded/live work/issue16-recorded/live work/rechecked-live-integrity
```

The live self-comparison verifies the archived evidence. This receipt covers one sustained session on software WebGL. Fresh-process startup, native build latency, standalone fork, static overview/grazing GPU completion, long-history and FFrames render/encode breakdowns, physical devices and hardware GPU baselines remain outside this measured milestone. Timing results are advisory.

## Extended native profiles

The compact preview-on case and the 600 × 300 settling-flow case each passed three fresh-journal repetitions at `716f9643e7aa1fc892dcce1743ac1f09e8ddc6bb`. The latter's 18 warm edits took a median of 49.01 seconds (MAD 0.88 seconds). Its final PNG SHA-256 was `d7e7cfb9cdc6f8863eea390737e36ded4e8eb560663699f3b19138a048417d37`. Both profiles validated journal reconstruction, checkpoint restore and offline replay. The preview receipt is in the main bundle. The separate [settling-flow archive](settling.tar.gz) contains the extended raw measurements, logs and PNG.

```sh
python evaluation/evaluate.py run work/preview native-preview
python evaluation/evaluate.py run work/settling native-settling
```
