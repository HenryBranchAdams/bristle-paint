# Native and live performance receipts

From a clean checkout install NumPy, Pillow and jsonschema>=4.18. The public native engine needs a C++17 compiler. Use fresh output paths and run each command to completion on the same idle host before starting the next.

```sh
python3 paint.py build
python3 evaluation/evaluate.py run work/reference performance-native
python3 evaluation/evaluate.py run work/candidate performance-native
python3 evaluation/evaluate.py compare work/reference work/candidate work/native-comparison
python3 evaluation/performance_controls.py work/controls
python3 -m unittest discover -s evaluation
```

Each native case resets the journal three times. Each repetition warms its native session with a crop observation before submitting the guarded actions. The 160 × 150 fixture exercises brush, knife, pad and wait. The 600 × 300 case uses the complete 18-action persistent wet-rework sequence at 50 µm native pitch and the public oil-fast settings. Compare with the opt-in native-settling (public oil) or native-preview (compact with quarter-resolution stroke previews) as distinct workloads. The pinned inputs and bench/persistent_workload.py define all tools, charges and paths. Study hashes identify the exact expanded inputs. The crop is 110 × 40 at (12,40). Every repeat checks its crop after journal reconstruction with the preview-file cache removed and bounded checkpoint restore, then compares its full PNG against independent offline replay.

The render timer includes native replay and PNG encoding/writing. Journal timers include request serialization and reply parsing. Reconstruct/restore time starts after the fresh child's ready message, with saved preview files removed. Native build, interpreter startup and filesystem-cache flushing are outside these measurements. OS cache state and CPU frequency are uncontrolled. Raw repeats, median, MAD and range are retained. With three independently reset runs, tails are unestimated. Only the explicit slowdown experiment enforces detection of a known injected delay.

## Live software WebGL

```sh
(cd integrations/web-viewer && npm ci && npm run build -- --mode receipt)
CHROMIUM=/usr/bin/chromium python3 evaluation/evaluate.py run work/live live-sustained
```

Linux, WebGL2 Chromium and the locked Node dependencies are required. The opt-in runner uses a 600 × 300 artist-flat native surface, full resolution, 1200 × 760 viewport, DPR 1, overview lighting, native relief geometry, linear/mipmapped filtering and software ANGLE/SwiftShader. The browser and renderer report their actual identities. Six measured edit/view/reload windows follow one retained warm-up window. Each window includes a burst behind a held consumer fetch. The browser's last admitted RGB and little-endian float height payload before reload must equal its full recovery snapshot after reload. The final snapshot also matches an independent native journal reader.

The producer stamps entry to the live publication callback after the database commit and before surface capture. Retrying the first warm-up edit must reuse its revision and produce only one start stamp across both requests. The end stamp is taken when the test driver receives the browser's CPU-apply console event, including the ordinary 200 ms poll interval and event delivery overhead. Linux Python CLOCK_MONOTONIC and Node hrtime use the same host clock, checked at runtime with a bracketed probe. Raw stamps are decimal nanosecond strings. Viewer object counts describe allocated WebGL resources, and native RSS describes the journal process. GPU memory, hardware GPU, mobile, physical presentation and video encoding are unmeasured. Each window lists the number of journal revisions that never reached the consumer and the latency of those admitted. No painting edits are omitted from replay.

## Archived Last Tack history

These opt-in cases use the revised 61-action *Last Tack* journal from main at `59d23c4203c0bdf50b062af09ad6a99a6fdf7fe7`. All three cases run three serial repetitions with independent private decompressions, outside the timers. The shared runner verifies the fixture SHA-256 and loads the native library before starting any worker. Filesystem caches, CPU load and clock frequency are uncontrolled.

```sh
python3 paint.py build
python3 evaluation/evaluate.py run work/tack-life last-tack-lifecycle
python3 evaluation/evaluate.py run work/tack-capture last-tack-capture
python3 evaluation/evaluate.py run work/tack-video last-tack-video
```

* **Lifecycle.** The fresh-process timings include Python launch, imports, journal open, ready response and quit/exit. The context-only path verifies history without constructing a native painting. The separate observation process reconstructs all 61 actions without a checkpoint, writes the 600 × 300 RGB PNG and exits. For the standalone fork, the worker checks the pinned head and revision-59 digest on its private journal, invokes the existing fork phase in a fresh process, and verifies the entire copied prefix. It reports both that guarded wall interval and the inner prefix-copy time. The independently timed continuation submits actions 60 and 61 with numeric and digest guards. The resulting chain and decoded full RGB must match the original observed head. RSS is the individual process high-water mark in MiB. OS-file-cache eviction and first native compilation are unmeasured.
* **Replay capture.** Measure the public export, capture from journal and capture from exported study separately. The 98 × 98 sail view at 50 µm pitch includes a one-site halo. Native replay reconstructs the full canvas through revision 29, then captures through revision 32 at a 25 ms interval. Both sources must reproduce the same 18 registered albedo and float-height samples, metadata and compressed field bytes. The receipt retains the final repetition's capture and every repetition's ordered paired-field identity.
* **Video.** Run the same last-tack-video command on a host with the repository's FFrames Cargo toolchain and ffmpeg/ffprobe. Each repetition records native preparation separately, performs an untimed-for-comparison warm-up render, and repeats the identical public render. The backend interval includes Cargo launch, CPU scene preparation and rendering, encoding and writing the MP4. Each invocation renders all 18 samples at 256 × 256, 12 fps, 2× playback, 0.25 s hold, and 12° tilt using the adapter's x264 veryfast/CRF 15, six threads and 24-frame GOP. The receipt checks the reported CPU backend, probes the encoded stream and decodes both movies to compare all RGB frames. Verification and warm-up are outside the measured backend interval. A missing driver or decoder produces an explicit optional skip. The native capture case runs independently of the video tools.

Video comparisons require matching Cargo driver, dependency lock and FFmpeg verification builds. All timings are advisory. This complete 61-action painting and bounded sail passage leave multi-thousand-action histories, long-form video throughput, hardware GPU and physical presentation unmeasured.
