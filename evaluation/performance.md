# Native and live performance receipts

From a clean checkout install NumPy, Pillow and jsonschema>=4.18. The public native engine needs a C++17 compiler. Use fresh output paths and run each command to completion on the same idle host before starting the next.

```sh
python paint.py build
python evaluation/evaluate.py run work/reference performance-native
python evaluation/evaluate.py run work/candidate performance-native
python evaluation/evaluate.py compare work/reference work/candidate work/native-comparison
python evaluation/performance_controls.py work/controls
python -m unittest discover -s evaluation
```

Each native case resets the journal three times. Each repetition warms its native session with a crop observation before submitting the guarded actions. The 160 × 150 fixture exercises brush, knife, pad and wait. The 600 × 300 case uses the complete 18-action persistent wet-rework sequence at 50 µm native pitch and the public oil-fast settings. Compare with the opt-in native-settling (public oil) or native-preview (compact with quarter-resolution stroke previews) as distinct workloads. The pinned inputs and bench/persistent_workload.py define all tools, charges and paths. Study hashes identify the exact expanded inputs. The crop is 110 × 40 at (12,40). Every repeat checks its crop after journal reconstruction with the preview-file cache removed and bounded checkpoint restore, then compares its full PNG against independent offline replay.

The render timer includes native replay and PNG encoding/writing. Journal timers include request serialization and reply parsing. Reconstruct/restore time starts after the fresh child's ready message, with saved preview files removed. Native build, interpreter startup and filesystem-cache flushing are outside these measurements. OS cache state and CPU frequency are uncontrolled. Raw repeats, median, MAD and range are retained. With three independently reset runs, tails are unestimated. Only the explicit slowdown experiment enforces detection of a known injected delay.

## Live software WebGL

```sh
(cd integrations/web-viewer && npm ci && npm run build -- --mode receipt)
CHROMIUM=/usr/bin/chromium python evaluation/evaluate.py run work/live live-sustained
```

Linux, WebGL2 Chromium and the locked Node dependencies are required. The opt-in runner uses a 600 × 300 artist-flat native surface, full resolution, 1200 × 760 viewport, DPR 1, overview lighting, native relief geometry, linear/mipmapped filtering and software ANGLE/SwiftShader. The browser and renderer report their actual identities. Six measured edit/view/reload windows follow one retained warm-up window. Each window includes a burst behind a held consumer fetch. The browser's last admitted RGB and little-endian float height payload before reload must equal its full recovery snapshot after reload. The final snapshot also matches an independent native journal reader.

The start stamp is taken on return from the journal commit operation, before publication. The end stamp is taken when the test driver receives the browser's CPU-apply console event, including the ordinary 200 ms poll interval and event delivery overhead. Linux Python CLOCK_MONOTONIC and Node hrtime use the same host clock, checked at runtime with a bracketed probe. Raw stamps are decimal nanosecond strings. Viewer object counts describe allocated WebGL resources, and native RSS describes the journal process. GPU memory, hardware GPU, mobile, physical presentation and video encoding are unmeasured. Each window lists the number of journal revisions that never reached the consumer and the latency of those admitted. No painting edits are omitted from replay.
