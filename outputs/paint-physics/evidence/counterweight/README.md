# The final Counterweight passage on accumulated paint

The benchmark uses the original action log for *Counterweight*, a complete 158-stroke painting. Its final highlight, **glint**, begins after 151 strokes and uses the next 22 actions. These include a 12-second modeled wait and seven strokes. The replay holds the original paths, pressure, rotation, timing, loads and palette fixed. It uses the current flat-brush settings and repeats the saved prepared-cotton height map at 50 µm, while retaining the artist's original brush widths, opening time and paper color.

The cropped comparison replays all earlier actions on a 580 × 600 region at the original material pitch. A crop can affect the underpainting when a broad earlier stroke traverses the boundary. Both late-passage arms start in separate child processes from the same live state, including the wet depths, ordered pigment and brush inventories. The resting arm enables the existing solver at the branch clock and registers the wet sites already present. The result measures this passage from a shared fast underpainting. The cost of running resting flow over the whole history remains open.

On Apple silicon, replaying strokes 1–151 took 139.0 s of direct stroke execution and 0.78 s in the earlier waits. The prefix peaked at 238.5 MiB resident. In the 450 × 260 observation window, every cell already held paint, with 56.02 µm mean thickness. The final seven strokes took 0.420 s in fast mode, their preceding 12-second wait took 0.135 s, and inspecting the final crop and four fields took 0.044 s. With resting flow active, all 348,000 cells of the replay region were initially wet under the solver's criterion. The arm hit its 75-second wall deadline inside the same 12-second wait, before the first stroke of the passage. This gives a lower bound on its wait cost. [Prefix receipt](prefix.json) · [Fast receipt](fast.json) · [Resting receipt](resting.json)

![Original Counterweight painting and the replay's same native crop before and after the final seven strokes](painting-context.png)

An independent engine build without the benchmark hook produced the same cropped RGB hashes before and after the fast passage. The full-canvas opening is measured separately below.

## Native opening and canvas memory

Replay the first nine original journal actions at 50 µm material pitch, including three broad 576-pixel-flat strokes. Both arms use the same horizontal boundary, poses, load and regional ground. Resting flow is off. The 2400 × 720 top window retains the entire interaction region in this opening.

| Canvas | Initialization | Time in the three strokes | Peak RSS through painting |
| --- | ---: | ---: | ---: |
| 2400 × 2400 | 1.51 s | 77.40 s | 1,195 MiB |
| 2400 × 720 | 0.22 s | 73.61 s | 793 MiB |

The shared region matched in decoded RGB and six material fields. Complete paint statistics and all eleven pressure operation counts also matched. The full canvas requested 923 MiB for its dense cell array, compared with 277 MiB for the shorter window. Both created about 1.11 million ordered-curing entries. Pressure solving and parcel routing took 66.1 s on the full canvas. They performed the same amount of solver work in the shorter window. This separates the memory cost of the full support from the cost of moving the large brush through a local wet field. The opening probe ends at revision nine. The late-passage integration remains the matched crop above. [Canvas comparison](native-scaling/comparison.json) · [Full-resolution phase receipt](native-scaling/whole.json)

Two solver controls keep the current pressure iteration. Cells disconnected from every pressure source accounted for 0.24% of iteration work in the broad pressure fixture and zero in the dense turn. Finding them cost 14 ms in the broad case. Separating the pressure solve's pointwise updates from its ordered reductions preserved pixels, fields, ordered layers and statistics. In the broad fixture, the median solve rose from 0.554 s to 0.728 s when splitting the matrix product and to 0.680 s when splitting the solution update. [Source connectivity and paired loop timings](native-scaling/solver-controls.json)

Keeping contiguous records for pressure ranking reduced median sort time in the broad crossing from 106.5 to 97.1 ms. Whole-stroke times overlapped, and the dense-turn median rose. Skipping zero-amount strata and skipping a second age check on already-aged receivers produced no reliable wall-time gain. Decoded pixels, ten material fields and ordered layer crops matched in the tested cases. [Routing layout and empty strata](pressure/routing-layout-trials.json) · [Receiver aging](pressure/receiver-aging-trial.json)

<a id="full-replay"></a>

## Full 2400 × 2400 replay

All 487 archived actions ran at their original coordinates on the full prepared support with resting flow disabled. The common 465-action prefix took **17 min 55 s** of action time, including 1,059.64 s in strokes and 15.54 s in waits. It peaked at **2.72 GiB** RSS. The final seven strokes took another 1.59 s, plus 2.28 s for the pause. The ledger residual was 0.0375 native units against 203,987 units on the canvas. This run overlapped some smaller benchmark jobs. [Full-size prefix and settings](whole/prefix.json) · [Closing actions, fields and paint ledger](whole/fast.json) · [Native detail after the closing marks](whole/fast.png)

Enabling resting flow on that same prefix activated all 5.76 million canvas cells. It hit the **120 s wall limit** during the first 12-second simulated pause. The fast replay continued to use pressure-driven displacement during brush contact. [Full-size resting arm](whole/resting.json)

The final crop from the full canvas averaged 63.32 µm of paint. The same area averaged 58.67 µm in the windowed replay. The mean decoded difference was 2.67 codes per channel. Windowed runs are useful matched experiments. Replaying the complete surface includes nearby paint and contact beyond the boundaries of that window. [Full-size final detail](whole/fast.png) · [Windowed final detail](fast.png)

## Full replay with the saved local-tip and fast-pressure settings

With both current settings active, the whole 2400 × 2400 replay completed all 487 actions in **17 min 47 s** of native action time and peaked at **2.70 GiB** resident. The closing seven strokes took **2.08 s**. The 12-second modeled pause took **3.29 s** with resting flow disabled. Turning it on from the same 465-action prefix again hit the **120 s** wall limit during that pause with 5.76 million active cells. Pressure still pushed wet paint during ordinary strokes. [Current native replay](whole-current/fast.json) · [Resting control](whole-current/resting.json)

Against the previous full-canvas result, the 450 × 260 glint crop changed by 0.0062 RGB codes per channel on average. Only 27 pixels changed by more than five codes, with a single maximum difference of 37. Mean paint thickness changed from 63.324 to 63.318 µm. Each runtime was measured in a separate run, so the timing difference does not isolate the contribution of either setting. [Native details side by side](whole-current/comparison.png) · [RGB and field comparison](whole-current/comparison.json)

### Full-size journal and inspection

The corresponding journal saved all 487 actions with the same current settings. It took **16 min 58 s** in action handling, with a 2,797 MiB authoring peak and a 2,903 MiB peak through inspection. Saving the full 2400 × 2400 image took 2.019 s. Inspecting the native 450 × 260 glint detail with a paint summary took 45.5 ms. A fresh CLI returned the already verified full image in a median 211.2 ms. A fork took 0.718 s. The full image’s glint crop matched the direct replay exactly, along with four native material fields.

The branch reopened its cached preview without allocating native state. Its first edit then reconstructed the complete master in **17 min 05 s** at **2,754 MiB** peak. Decoded full RGB, the sampled native material fields and the paint ledger matched the master before the alternate glint was applied. The edit itself added about 0.12 s beyond reconstruction, excluding the explicit verification. The master kept its original 487 actions and revision hashes. [Full journal timings](whole-current/journal.json) · [Independent checks](whole-current/journal-verification.json)

In a second part of the painting, two 60-pixel, 3 mm flat passes turned and tapered along the edge on accumulated paint. They used the charge still held after archived stroke 416. The passes applied different pressures and left 96.30 and 62.34 units from that same opened brush, picked up 25.90 and 19.69, and reduced its inventory from 1,909.75 to 1,796.70. This checks a narrow brush through two distinct moves with retained paint. At native size the curves merge into the dark form while the new marks still show parallel tracks. [Native prepared-paint passage](whole-current/held-out.png)

A cold session now acknowledges an exact retry and rejects a stale revision or parent hash after checking the journal chain. In nine fresh sessions per request, handling the 487-action master took 1.84, 1.75 and 1.74 ms median, respectively. These figures exclude process startup and rendering. The regression forbids native allocation during those requests, checks a duplicate with its saved image, and rejects all shortcuts when a pending action breaks the chain. A new edit still uses native reconstruction. [Cold request measurements](whole-current/cold-guard-timing.json)

## Restore an action boundary in a restart probe

A same-build research probe saved the verified 487-action state from the 580 × 600 Counterweight region. It streamed about 151 MB of dense canvas, brush and curing data into a 99.9 MB compressed sidecar without a raw intermediate. It wrote the cache in 2.62 s and restored it in 0.48 s, including verification of the journal and compressed checksum. Five independent edits and five saved continuation actions left identical decoded RGB, material fields, brush state and paint ledgers. Applying the five saved actions took another 44 ms. Peak resident memory across the authoring and verification benchmark was 356 MiB. [Regional receipt](whole-current/restart-region.json)

A smaller fixture kept two brushes and resting leveling active. It rejected truncated and oversize data, mismatched identity, invalid indices, broken checksums and damaged journal records on both sides of the checkpoint. Ordinary replay after a rejected cache recovered the same state. The sidecars apply to the exact instrumented binary and are local benchmark data. Full-canvas storage, timing and memory still need measuring. [Active-leveling and damaged-cache receipt](whole-current/restart-leveling.json)

```sh
python3 bench/restart_probe.py --leveling --output /path/to/small-restart-probe
python3 bench/restart_probe.py --archive "/path/to/Counterweight - Stroke Record.zip" --output /path/to/regional-restart-probe
```

### Count the same native state with less storage

Putting bytes at the same offset in adjacent native records next to each other before compression reduced the 487-action region from 99.92 MB to 74.52 MB. The compact decoder opened the region in 0.85 s, preserved its raw native hash, and reproduced the next guarded edit and all five saved suffix actions. This is a slower restore than the single gzip stream and a 25% reduction in storage. On the active-leveling fixture the compact writer enforced its byte budget, rejected eight damaged block encodings, and preserved both brush stores through later edits. [Dense region byte count](whole-current/restart-compact-region.json) · [Region edits and restart time](whole-current/restart-compact-region-restore.json) · [Active-leveling checks](whole-current/restart-compact-leveling.json)

The same score ran through all 487 actions of the full 2400 × 2400 journal. It matched the archived final RGB, native material crop and paint ledger. All 5.76 million cells held curing records. Block decoding recovered the entire 2.489 GB native stream exactly. Counting ordinary gzip gave 1.36 GiB, and counting compact blocks gave 1.02 GiB. No cache file was written. Rebuilding took 20 min 19 s in this run, while the three-way compression comparison and byte checks took 97.5 s. Peak resident memory across replay and scoring was 2.73 GiB. The size run measured encoding and verification. The separate restore run below measures opening the full state. [Full-canvas size, method and replay receipt](whole-current/restart-compact-full.json)

```sh
python3 bench/restart_probe.py --compact --leveling --output /path/to/compact-restart-probe
python3 bench/restart_probe.py --score-journal Counterweight.sqlite --reference receipt.json --output /path/to/whole-restart-score
```

The score command replays and verifies the source painting, reverses each encoded block and counts the result without keeping a checkpoint. The cache format applies to the exact instrumented build. The ordinary journal is the source for reopening and editing.

### Open the entire retained state and commit the next edit

On a separate public-journal replay, encoding all 487 actions of Counterweight into a compact checkpoint took 31.90 s after 16 min 59 s of native reconstruction. The checkpoint used 1.02 GiB. With 844 MB of free disk when encoding began, the probe used bounded RAM. It destroyed the first engine before creating the restored engine. Restoration took 12.53 s including the compressed checksum and journal-prefix check. A fresh native serialization, the complete image, the archived crop fields and paint accounting all agreed. The next guarded glint took 0.30 s and matched its independently stored crop, statistics and revision hash. Peak RSS across the run was 3.63 GiB. The same runner verified both RAM and temporary-file restore on an active-leveling control. [Exact full restore and edit](whole-current/restart-restored-full.json) · [Backing smoke tests](whole-current/restart-restore-backing-smoke.json)

An additional trial encoded changes from reproducible ground fields and relationships between native records. It reduced the dense regional file from 74.52 MB to 58.02 MB and preserved its five follow-up actions after file restore. A separate wet crossing went from 9.13 to 6.88 MB with the same exactness. The native bed changes with past painting and needs state even when the ground height and tooth can be reconstructed. The smaller encoding remains experimental. [Regional file restores and field checks](whole-current/restart-predictive-regions.json)

The predictive scoring probe also checks whether a candidate file would fit within the free space after a configurable reserve. It emits no checkpoint. On the 11-action active-leveling control, all 17 blocks decoded exactly. The predictive score fell from 1.66 to 1.18 MB, and a deliberately oversized reserve correctly failed admission. Full-canvas predictive scoring stopped during replay, so the verified 1.02 GiB compact measurement above remains the full-canvas result. [Exact predictive smoke and capacity check](whole-current/restart-predictive-score-smoke.json)

```sh
python3 bench/restart_restore.py Counterweight.sqlite Counterweight-glint-edit.sqlite receipt.json restore.json --backing memory
python3 bench/restart_predictive_score.py Counterweight.sqlite receipt.json score.json --reserve-mib 256
```

## Resume the full painting from a disk checkpoint

The public command saved the 487-action, 2400 × 2400 *Counterweight* in a 1.36 GiB file under a 2 GiB disk budget. A verified cold rebuild and crop took 17 min 03 s. In a new process, restoring and inspecting the native crop took 8.45 s. Restoring and accepting the next guarded glint as the first material operation took 8.60 s in another process. The full image, native crop, 13 material arrays, brush and paint statistics, and first edit agreed with the independent journal or uninterrupted rendering. Peak RSS was 2.82 GiB across the restore measurements. Saving again after a restore took 40.53 s. A subsequent native crop in the running session took 0.038 s. [Full timing and exactness receipt](whole-current/public-checkpoint.json)

The normal command writes one atomic local file at the current revision. The verified journal still supplies all action history. Saving leaves 256 MiB free and honors the requested file size cap. Reopening under a valid checkpoint replays any suffix. A corrupt or foreign cache falls back to ordinary replay. The regression exercises this with two brushes, active resting flow and a saved wait after the checkpoint. The first guarded edit matches a cold replay in image, brush inventory and material export. [Agent instructions](../../../../Agent-guide.md#resume-a-long-painting)

```sh
python3 bench/checkpoint_workflow.py Counterweight.sqlite Counterweight-glint-edit.sqlite receipt.json full-restart
```

The benchmark verifies one source journal and the known next edit. Normal editing continues to use the journal. The memory measurement applies to a verified checkpoint already available in RAM.

## Keep ordered paint history local to the measured crop

The engine now allocates an ordered diagnostic list only when the replay records a fixed paint layer inside a requested measurement crop. The optical and material state of curing paint is still maintained on every painted cell. At the measured Counterweight opening, 1,105,812 live curing entries used **50.6 MiB less stored payload**, at 288 bytes per entry instead of 336. The full native opening matched the archived shared region, six native fields, paint statistics and pressure operation counts. [Native opening comparison](native-scaling/curing-comparison.json)

In four interleaved runs of the same broad wet coupon, with no recording crop, live allocator bytes fell **6.16 MiB** with 100,855 curing entries. The median peak RSS fell from 165.87 to 157.91 MiB. The single full-size comparison registered higher peak RSS on the new run, 1,420 against 1,195 MiB. The direct payload and paired allocator measurements establish the storage reduction. Full-size peak RSS needs repeated matched runs. [Paired allocator and resident memory](native-scaling/curing-working-set.json) · [Full native receipt](native-scaling/curing-whole.json)

Public render and ordered material export matched between builds through wet overlap, active resting flow and fully set paint. The full strict regression passed with exact decoded pixels for the archived loaded pull, dry tail and wet crossing. [Public material verification](native-scaling/curing-public.json) · [Strict regression](native-scaling/curing-regression.json)

## Bound the contact-bed buffer

The native contact bed keeps only the horizontal averages needed by the next vertical filter row. It visits each value in the same arithmetic order as before. On the 2400 × 1000 prepared-ground size at 50 µm, the temporary buffers used 336 kB instead of 9.6 MB. Median time for this calculation was 19.08 ms instead of 30.92 ms over six interleaved calls per build. The timing isolates the bed calculation.

All seven boundary shapes matched the previous bed bit for bit. Two three-color replays also matched at each stage in decoded RGB, ten material fields, ordered layers and paint statistics. One recomputed the bed from firm paint at touchdown, as the saved oil setup does. The full strict suite passed with zero decoded pixel differences for the three archived marks. [Paired contact-bed measurements](native-scaling/rolling-bed.json) · [Strict regression](native-scaling/rolling-bed-regression.json)

## Local relief on accumulated paint

Both versions started at revision 465 on the same replayed underpaint. The current rule matched the previous prefix and closing passage in decoded RGB and four native fields. Switching to the local relief rule for the final seven glints left total delivery within 0.6% and pressure displacement within 0.03%. Of the 117,000 pixels in the crop, 29 changed by five RGB codes or more. Release during lift fell from 44.95 to 42.25 native units across the passage.

Three matched 0.60 mm pulls over the same underpaint started from one wiped load of tagged blue. The local rule deposited 54.61 / 31.25 / 18.58 units against 66.26 / 37.49 / 21.38 with the current rule. The area with at least 5 µm of blue fell from 3,190 to 2,510 native pixels. The brush ended with 19.05 additional units, mostly in the belly. The thinner body and broken edges let more red through. This variant removes an artificial dependence on surface elevation in coated coupons and weakens depleted delivery on accumulated paint. The recommended oil settings stay as they are. [Per-stroke transport, brush inventory and image deltas](tooth/comparison.json)

Using the current 500 µm response scale inside the local rule gave 57.14 / 30.23 / 16.57 units from the same brush load. The total was within 0.5% of the 180 µm version. The stock branches matched across replays. Changing the scale alone did little to restore delivery over the coated surface. [Matched 500 µm comparison](tooth/500um.json)

The 3 mm flat on the same three paths showed the same tradeoff. The local rule broke up the blue tracks and reduced gross delivery from 317.39 to 284.44 units. The area with at least 5 µm of tagged paint fell from 13,013 to 11,323 pixels. Lift release rose from 19.71 to 20.92 units across the three pulls, and the brush finished with 29.67 extra units. [3 mm brush and paint ledger](tooth/3mm.json) · [0.60 mm marks at native size](tooth/comparison.png)

Switching only the grain used during direct contact reproduced nearly the entire delivery loss. Among the three 3 mm pulls, gross release fell to 284.56 units with that switch alone. Switching only grain in the pinned foot and hanging sheet gave 317.30, close to the stock 317.39 units. Direct tip deposits during the body fell from 234.57 to 213.04 units. The lift retained slightly more fluid release when the body delivered less. The transfer tape points to acceptance under the contacting hairs as the next variable to isolate. [Per-phase tip, flank and lift transport](tooth/routes.json)

![Native Counterweight closing glints and three 3 mm pulls from one wiped load, current oil and local relief side by side](tooth/3mm.png)

## Cost while painting

A second replay put the original pause into the common fast prefix and enabled resting flow only for actions 467–487. With flow enabled, the first six strokes took 58.53 s of direct native execution, and the arm hit its 75-second limit during the seventh stroke. The same six strokes took 0.439 s with flow off, and all seven took 0.461 s. The resting arm peaked at 223.8 MiB across the six completed strokes and their loads. The fast result matched the RGB and material field digests of the first comparison. Resting flow can therefore stall work during the strokes themselves as well as during a wait on this accumulated paint. [After-wait prefix](after-wait/prefix.json) · [Fast strokes](after-wait/fast.json) · [Resting strokes](after-wait/resting.json)

A small prototype reused the lookup for each cell's ordered history while aging its three coats. On the earlier dense fixture the six-second waits were about 5.1 wall seconds in both builds, with exact paint and RGB agreement. The change stayed experimental. [Earlier dense and separated-paint timing](../../Field-checkpoint.md#where-resting-leveling-spends-time)

## Cost of pushing wet paint with the brush

A separate profile used short segments of Counterweight's broad underpainting and the stroke that crosses it, with the original 576-pixel-wide flat at 50 µm pitch. It timed the crossing in a 420 × 600 window with resting flow off. In a 1.56-second run, pressure routing cost 0.81 s and the pressure solve cost 0.55 s. Tip exchange took 0.09 s. The routing pass visited 2.06 million cells across 22 contact samples. A 60-pixel-wide dense turning control took 0.32 s, including 0.13 s in the solve and 0.09 s in routing. These clips isolate where active displacement spends time before extrapolating to a whole painting. [Pressure phase profiles](pressure/phase.json)

Sorting only the nonzero pressures saved about 5–7 ms of ordering on the broad clip. An alternate pass skipped roughly one fifth of its route visits, with overlapping total times. Reusing the current time for fully workable parcels covered every eligible pressure timestamp call. Its median time gains were 2.4% on the broad clip and 1.6% on the turn, with overlapping ranges. All three trials matched decoded RGB, nine material fields, ordered layers and engine statistics. The experimental shortcuts establish where local work can be avoided. Larger gains still depend on the pressure solve and transport through painted cells. [Paired exactness and timing receipts](pressure/controls.json)

The shipping pressure path now records the receive fraction during routing and applies the finished parcels to the canvas in row order. Each cell receives after its upstream parcels have arrived. Older and fresh paint keep their original order within a cell. Four paired runs of the broad wet crossing fell from a median **1.774 s to 1.454 s**, an 18% reduction. The dense turn ran in 0.423 s before and 0.382 s after in that paired benchmark. Its earlier instrumented ranges overlapped. The measured speedup is for the tested strokes. [Uninstrumented timing pairs](pressure/receivers-timing.json) · [Routing phase and receive counts](pressure/receivers-profile.json)

Two aged, overlapping three-color controls matched full decoded RGB, all eleven native field digests, ordered layer readouts, statistics and public material exports. The second control used coarser material sampling and a swept pressure step. The complete strict regression passed with zero decoded pixel differences for the archived loaded pull, dry tail and wet crossing. A rerun from Counterweight’s action log matched the previous underpaint and the final result after seven fast glint strokes in RGB and measured material fields. With resting flow enabled, both runs reached their wall limit during the seventh stroke. That replay ran alongside other jobs and establishes exactness for the fast result and the cost of leaving resting flow on in this case. [Overlap and layer proof](pressure/receivers-exact.json) · [Full regression](pressure/receivers-regression.json) · [Glint replay and memory](pressure/receivers-glint.json)

Increasing the relative solver energy cutoff from 10⁻¹⁶ to 10⁻¹² reduced pressure iterations from 2,799 to 2,141 in the broad crossing. From a common prefix, median stroke time fell from 1.280 to 1.159 s and routing cost stayed similar. Five of 252,000 decoded pixels changed by one RGB code and the largest surface-height change was 0.000090 µm. A dense turn finished about 8% faster with identical decoded pixels. [Interleaved timing and decoded material deltas](pressure/tolerance.json)

<a id="saved-fast-pressure"></a>

### Save the faster pressure solve with the painting

The 580 × 600 accumulated-paint window completed all 487 actions from blank at each cutoff. Action time fell from 117.24 to 102.94 s in the single paired replay. The pressure phase fell from 51.54 to 40.24 s. The final image differed at 1,380 of 348,000 pixels, by at most three RGB levels. Mean absolute error was 0.00139 per channel. At action 75 the largest difference was 18 codes and the mean was 0.00635 per channel. Final mean absolute height difference was 0.00269 µm. The final retained amount differed by 0.0233 on 23,034.3 native volume units. The published full 2400 × 2400 timing used the earlier cutoff. [Long replay and per-phase results](pressure/tolerance-replay.json)

The tagged crossing and both clean receiver prints repeated four times at 50 and 25 µm. Tagged quantity on either print differed by less than 0.000001 native units. At 50 µm the final decoded images matched. At 25 µm five of 720,000 pixels changed by one code. Two concurrent production engines reproduced each profile's measured images and transfer statistics. At action 75, 38 pixels differed by more than five codes and the largest connected change covered two pixels. The strict suite passed, including exact decoded pixels for all three archived marks. New `--oil-fast` journals save `wet_rework.pressure_solver` as `"fast"`, which selects the 10⁻¹² cutoff. Existing studies and journals with the field absent retain the 10⁻¹⁶ cutoff. [Tagged carry and material differences](pressure/tolerance-replay.json) · [Production engine comparison](pressure/tolerance-production.json) · [Strict regression](pressure/tolerance-regression.json)


## Where resting flow spends time

The profiler replaced the original pause with a 0.05-second modeled wait on the same 465-action prefix. The instrumented prefix matched the prior RGB and four material plane digests. The fast wait took 0.118 s and the resting wait took 0.615 s. Five solver steps examined 1.74 million cell visits. Paint moved through 1.36 million of those visits, or 78%. No donor hit the outflow limiter. Both runs reported the same paint ledger residual. [Profile prefix](profile/prefix.json) · [Fast wait](profile/fast.json) · [Resting wait](profile/resting.json)

| Solver phase | Wall time | Share of timed solver work |
| --- | ---: | ---: |
| Prepare pressure and mobile depths | 0.0374 s | 6.9% |
| Compute face fluxes | 0.0289 s | 5.4% |
| Limit outflow | 0.0031 s | 0.6% |
| Move paint between cells | 0.4707 s | 87.2% |

Transport accounted for 77% of the full measured wait, which also includes settling after the solver finishes. This short probe samples the start of the pause. It identifies transport on flowing cells as the next profiling target in this dense case.

A 0.25-second probe then timed collection and ordered aging together inside transport. That pass took 1.458 of 1.871 s across 22 solver steps. A shifting sample taken about once per 256 flowing cells caught fixed-pass rotation in 31 of 23,445 sampled cells. Skipping the logarithm for mixtures with entirely workable paint gave exact RGB, six field digests and statistics in this fixture. Its two timing samples overlapped the baseline range. Keep the shortcut experimental and look inside the aging pass for the next gain. The per-cell timings include the cost of reading the clock. [Transport breakdown](profile/transport-breakdown.json)

A scratch build then reused the same per-channel paint and transmission calculations across the black, white and current backing colors when folding a fixed coat. It preserved the original floating-point blends and matched the 0.25-second wait's full-crop RGB, six field digests and statistics. The two trial waits took 1.969–2.239 s and the two baseline waits took 2.093–2.481 s. The ranges overlap, so the change remains experimental. [Optics reuse trial](profile/aging-optics-reuse.json)

The 0.25-second wait repeatedly used the previous solver step's deposition timestamp. Precomputing only that decay factor, separately for the solver's double and float clocks, preserved all six fields, RGB and statistics. Preparation fell from 0.59 to 0.46 s in a one-second modeled wait. That trial's total was 7.62 s against 8.01–8.04 s. A separate cell index plus reuse took 7.15 s in one run. The ranges of the shorter runs overlap. [Exact decay reuse and cell-index trial](profile/reuse-decay.json)

Decay reuse alone also matched the shipping solver on dense overlaps and separated pulls. The latter used an experimental 0.08-second open time so all paint reached the solver's set threshold during the test. RGB, nine material fields, ordered layer crops and full statistics matched at each wait. The factor was reused in 84% of preparation calls on the overlaps and 19% on the separated pulls. The measured time saving on Counterweight is small enough to keep the shortcut experimental. [Separate geometries and ordered-layer checks](profile/reuse-decay-geometries.json)

## Journal authoring, reopen and fork

The same crop completed all 487 actions through the JSON journal session. Authoring the first 465 actions took 151.56 s. The closing seven strokes and their loads and wait took 0.504 s, followed by 0.052 s for a cropped preview with the paint summary. Peak resident memory reached 256.4 MiB during authoring and 264.3 MiB over the complete benchmark process.

Reopening revision 487 and reconstructing its state took 142.40 s. Copying the first 465 revisions into a fork took 0.112 s. Opening that fork took 155.85 s, then replaying the final 22 actions took 0.530 s. Reopen and fork replay matched the original journal revision ID, crop RGB, four material planes, and complete paint and brush statistics. The live checkpoint and final state also matched the native fast benchmark's RGB and material fields. [Journal receipt](journal.json)

## Reopen a saved preview

After authoring the same 487 actions with the updated journal, the live renderer saved its verified full and cropped views. Seven fresh sessions returned the exact same full preview and paint statistics in a median 9.1 ms, with native allocation disabled during the read. The crop also matched. Three fresh public `serve` processes returned the same startup response in a median 70.3 ms, including interpreter startup. [Cached reopen receipt](cached-reopen.json)

The shortcut checks the action hash chain, revision ID, local native binary, and saved PNG. It returns the statistics computed when the verified preview was rendered. A changed, missing or older preview is rendered again on the normal path. The first edit, inventory query, or material measurement still reconstructs native state from the journal. The saved action log remains portable, and the preview receipts are local. The process that compiles the engine for the first time may need one later ordinary observation before it has a locally verified preview to reuse.

The focused checks exercised a changed PNG, an outdated receipt, a concurrent append, retry and stale revision guards, a native material read, and an archived journal. The full strict regression suite passed, with exact decoded pixels for the archived loaded pull, dry tail and wet crossing. [Focused journal and archival checks](preview-checks.json) · [Strict engine regression](preview-strict-regression.json)

## Reproduce

Run from the repository root on macOS or Linux with NumPy and Pillow.

```sh
python3 bench/counterweight.py "/path/to/Counterweight - Stroke Record.zip" \
  --source-image "/path/to/Counterweight.png" \
  --output /path/to/counterweight-results
```

Run again with `--first 467` in a second output directory to time the strokes after the shared wait. In a separate output directory, add `--profile-wait 0.05` to time the four solver phases during a short wait instead of replaying the final passage. Use `--whole` to keep the original 2400 × 2400 painting boundary. `--deadline` bounds each arm after the common prefix. The timer reports direct native action costs. Cropped inspection records RGB and material planes separately. The paired benchmark uses a temporary native build and measures native action costs. Run the journal benchmark separately to include session authoring and reconstruction.

```sh
python3 bench/counterweight_journal.py "/path/to/Counterweight - Stroke Record.zip"
python3 bench/counterweight_whole_journal.py "/path/to/Counterweight - Stroke Record.zip" --output /path/to/current-counterweight
python3 bench/counterweight_whole_journal.py "/path/to/Counterweight - Stroke Record.zip" --output /path/to/current-counterweight --edit
python3 bench/counterweight.py "/path/to/Counterweight - Stroke Record.zip" \
  --whole --deadline 120 --output /path/to/whole
python3 bench/counterweight.py "/path/to/Counterweight - Stroke Record.zip" \
  --current-oil --output /path/to/current-oil
python3 bench/counterweight_journal.py "/path/to/Counterweight - Stroke Record.zip" --cached-preview
python3 bench/counterweight_pressure.py "/path/to/Counterweight - Stroke Record.zip" \
  --output /path/to/pressure-profile
python3 bench/pressure_receivers.py "/path/to/Counterweight - Stroke Record.zip" \
  --output /path/to/pressure-comparison
python3 bench/counterweight_native_scaling.py "/path/to/Counterweight - Stroke Record.zip" \
  --output /path/to/native-scaling
python3 bench/counterweight_tooth.py "/path/to/Counterweight - Stroke Record.zip"
python3 bench/counterweight_tooth.py "/path/to/Counterweight - Stroke Record.zip" \
  --brush flat15 --output /path/to/3mm
python3 bench/counterweight_tooth_routes.py "/path/to/Counterweight - Stroke Record.zip" \
  /path/to/routes
python3 bench/pressure_tolerance.py "/path/to/Counterweight - Stroke Record.zip"
python3 bench/pressure_tolerance_replay.py "/path/to/Counterweight - Stroke Record.zip"
```
