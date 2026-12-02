# Keep Bristle Paint 4 for the paint model

The new release rule breaks the continuous ridge in two and brings its longest dark stretch close to filmed oil. Independent smudges give no reason to adopt the change. The agent can already carry visible wet color into two later strokes and respond predictably to an earlier edge turn. I would adopt the headless comparison tools and the optional preview control, and keep the tuft rule in the experimental build.

## Review the marks

| Mark | Real oil | V4 | Connected wet tufts | Decision |
| --- | ---: | ---: | ---: | --- |
| Slow lift, sections showing a dark lip out of 29 | 18 | 29 | 27 | Breakup improves slightly. The longest continuous run falls from 29 to 14, close to the filmed 13. |
| Slow lift, median lip minus film darkness | +20.55 pp | +21.60 pp | +18.73 pp | The candidate weakens the lip a little too much. |
| Quick release, same 24 sections | −12.11 pp | −17.17 pp | −16.74 pp | Both fade too far. The small change reverses under alternate thresholds. |
| Film just behind the slow tip, median darkness | 44.2% | 61.6% | 60.4% | Both films are too dark. The candidate preserves the film. |
| Wiped flat on paper, median dark core | 21.8% | 19.8% | 19.6% | Keep v4. The real mark spreads softly beyond its core. |
| Leaf tip width divided by body width | 0.308 | 0.293 | 0.293 | Both narrow well on this fitted example. Fixing the v4 ferrule angle gives 1.078. |

On the slow lift, varying the pigment threshold from 12% to 20% gave 18–19 dark sections in film and 27 in the candidate. The measured fan, split-load diagnostics, timing controls, off-canvas release and conservation checks are recorded with the run. On the long v4 pull, the first three consecutive windows below 80% coverage begin 5.49 brush widths from the start. The available real dry-rub clip cannot validate that distance. [Lift close-ups](Lift-comparison.png) · [Dry brush and edge turn](Dry-and-edge.png) · [Per-section sensitivity](../../work/overnight/ridge-tuft/ridge.json) · [Dry profile and film measurements](../../work/overnight/development-v4/development.json)

## What the brush carried

A wiped flat crossed a yellow bed with a thin indigo skim, then landed twice on clean canvas. Changing only the bed to red changed 1,820 pixels on the first landing and 1,088 on the second at a four-level RGB threshold. Aging the bed before applying the skim reduced both counts to zero. The retained brush coat had already changed color at lift. A loaded skim reduced visible donor influence, and even an empty skimming brush removed part of the donor. **Keep v4’s transfer rule.** This fixture did not reproduce complete loss of the wet underlayer. Physical accuracy of the second landing remains open. [Paired swatches](Carry-comparison.png) · [Loads, waits, brush ledger and threshold sweeps](../../work/overnight/carry-v4/measurements.json)

In a split-load release with a 12% dry gap in the initial charge, 0.251 of 0.276 model volume units feeding v4’s release crossed at least one unbridged neighboring pair. The experimental kernel restricted transfer to connected pairs, reducing that contribution to zero. These measurements concern simulated wet links between tips. They do not establish the amount of capillary transfer in real bristles. [V4 link measurements](../../work/overnight/gap-v4/link-mass.json) · [Candidate link measurements](../../work/overnight/gap-tuft/link-mass.json) · [Experimental kernel](../../work/overnight/tuft/src/bristle.cpp)

## Independent oil marks

Sixteen marks were reserved before tuning. The same centerline, estimated body width and assumed gesture drove both engines. In the four clean-brush smudges, the measured real trails extended 2.94, 2.13, 3.72 and 0.66 brush widths past the donor. V4 gave 2.86, 2.38, 4.07 and 0.83. The candidate gave 2.86, 2.42, 4.11 and 0.85. On the eight isolated strokes, the change in average absolute width error was below 0.01 brush widths for every mark. The four colored overlaps gave identical reach for both engines at the middle threshold. The scan of smudge 10 shows a broad film thinning into bare ground. Both simulations leave much more separated tracks. This difference is visible even where the reach numbers look close. [Every held-out mark and uncertainty range](Held-out-marks.md) · [V4 readings for all 16](../../work/overnight/external-v4/audit.json) · [Candidate readings](../../work/overnight/external-tuft/audit.json)

During validation I found and corrected a reader error in the archive’s black-foreground masks. Both frozen kernels and all gesture inputs stayed identical. Absolute mixing proportions and timing are unknown. The reach comparison uses observable color influence, with three thresholds and one estimate per mark. The reported marks do not independently establish a slow rolling release. [Protocol and correction](../../work/overnight/protocol.md) · [Reference inventory and missing shot](References.md)

## What an agent can control

- **Adopt the feedback fixture.** Two branches began at the same partly loaded brush. Advancing only the angle schedule by 90 pixels moved the first sustained half-width from x = 259 to x = 172. Both images reproduced byte-for-byte after clearing their temporary preview caches and reopening. [Branch evidence](../../work/overnight/feedback-v4/feedback.json)
- **Keep scale correction open.** From 400 × 150 to 1600 × 600, the simulated hair count rose from 77 to 308. The apparent body stayed 44 preview pixels wide, but downsampled coverage fell from 15.27% to 13.36%. Donor-sensitive area on the second landing changed from 1,083 to 1,527 to 867 pixels at matched viewing size. Brush width alone cannot predict the high-resolution mark. [1×, 2× and 4× results](../../work/overnight/scale-v4/scale.json)
- **Adopt optional stroke previews for the headless client.** The isolated service accepts a crop in the stroke’s `preview` field or `false` to defer the image. Omitting the field returns the usual full image. Eight small gestures on a 1600 × 600 canvas took roughly 56 ms each with a full preview and 15–16 ms with a crop or deferred image in the initial run. All three modes produced the same final revision and pixels. This addresses preview cost. Changing the simulated brush scale also increases kernel time. [Service implementation](../../work/overnight/preview/paint.py) · [Receipt checks and timing samples](../../work/overnight/preview-checks.json)

## Reproduce

Run from any directory in this workspace. The runner rebuilds both kernels, exercises the public service, records the native contact traces, replays every local and external fixture, and recreates the comparison sheets. It uses the locally stored, hash-checked Princeton archive. Timing varies with machine load. The original v4 release is preserved. [Runner](../../work/overnight/reproduce.py) · [V4 regression results](../../work/overnight/baseline-checks.json) · [Candidate regression results](../../work/overnight/tuft-checks.json)

```sh
/Users/henryadams/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 /Users/henryadams/Documents/Codex/2026-11-19/st/work/overnight/reproduce.py
```

## Run the packaged agent

From the repository root, extract the exact historical service and its blank study from local Git history.

```sh
mkdir -p work/overnight-v4
git archive 4230a6fab73ecb77e2160055a5b1e6e308425d2d outputs/overnight-brush-engine/agent | tar -x -C work/overnight-v4
cd work/overnight-v4/outputs/overnight-brush-engine/agent
python3 paint.py serve session.sqlite --study studies/blank.json
```

A stroke can include `"preview": [100, 36, 116, 76]` or `"preview": false`. A later `observe` request can retrieve any current crop. These display options stay out of the gesture history. The packaged service was exercised on a new database, retried at historical revisions and compared with full-preview receipts. [Archived source](https://github.com/HenryBranchAdams/bristle-paint/tree/4230a6fab73ecb77e2160055a5b1e6e308425d2d/outputs/overnight-brush-engine/agent) · [Packaged service checks](../../work/overnight/packaged-preview-checks.json) · [Original v4 session reopened in both clients](../../work/overnight/legacy-session-check.json)

At 57% scripted pressure, the middle 80% of contacting tip positions spanned 62.07 pixels in both kernels. At 26% they spanned 48.32 and 48.31 pixels, respectively. Both reached zero contact in air. The contact traces are solver readings. [V4 fan trace](../../work/overnight/baseline-tips.json) · [Candidate fan trace](../../work/overnight/tuft-tips.json)
