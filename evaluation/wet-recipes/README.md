# Wet reworking recipes

Run these from the repository root with the native build prerequisites, NumPy, Pillow and jsonschema. The runner submits ordinary guarded JSONL actions to `paint.py serve`. Every recipe saves its starting study, exact requests, starting revision digest, journal, replies and measurement bundles. Use a fresh output directory on every run.

```sh
python3 paint.py build
python3 evaluation/wet-recipes/check.py work/wet-recipes
```

The coupon is 320 × 220 at 100 µm pitch, with a prepared relief proxy, a 40 px default flat, and separately named knife, pad and sponge. Native rectangles are x, y, width, height. All recipes protect `[8,12,52,28]` and inspect the operation around `[68,90,64,44]`. The blank and tagged bank are small reusable starting surfaces. The numbers are a starting point for this support and tool geometry.

| Recipe | Starting revision and condition | Public action and expected result |
| --- | --- | --- |
| **Loaded lay-in** | 1, empty flat on bare prepared ground | Load warm paint to .72 of the flat and pull from x47 to x137 at y111, pressure .70, angle 90°, with a tapered release. Establish a contiguous mass. Check effective width before joining a second pass. |
| **Wiped wet drag** | 3, fresh tagged bank, uncharged flat | Wipe the flat and draw at y101 along the fresh edge, pressure .54, angle 72°. Expect a thinner trace and tag on the brush. The test verifies transfer and visible change. For a softer edge, shorten the drag and judge the join in context. |
| **Pickup and two prints** | 3, fresh tagged bank, empty sponge | Compress the sponge at (86,112) at pressure .85, angle 0°, then lift to zero. Without reloading, dab at (213,108) and (266,108) at .84 and 20°, releasing after each. Leave space for the full compressed footprint and keep receivers beyond the donor. |
| **Lower a knife ridge** | 3, fresh tagged ridge, emptied knife | Draw the knife through the ridge at pressure .89, angle 70°, lean −.88. Compare upper-tail thickness and nearby buildup. The pass lifts paint while moving some sideways. Use a shorter pass beside an edge you want to keep. |
| **Thin and repaint** | 3, fresh tagged veil, empty proportional pad | Drag at y112, pressure .73, angle 15°, lean .06. Check the revealed area and retained capacity. A separate lightly charged flat can place a new warm-gray note over the thinned region. A repeat with a saturated pad may carry color back. |
| **Light scumble** | 4, set tagged bank over relief, empty flat | Charge to .33, wipe .82 of the selected load, then skim at .25 pressure and 82°. Expect a thin warm film through which the set bank reads. The arrangement of breaks depends on relief and bearing tips. Adjust charge and lean on a test strip before painting over a large area. |

Use the saved poses as templates. Start with distance in tool widths and the native pitch, then adjust pressure, angle and elapsed time after a scratch pass. Record the exact head, support, charge and preservation rectangle before applying a recipe to a painting. At the next landing, check retained paint first. `wipe` sends paint to disposal, while a canvas lift is a `stroke`. Zero-pressure release and a separate receiving gesture document a deliberate recontact.

In the saved run, the wiped flat picked up 309.99 units and returned 82.61 during the wet drag. The knife moved 22.99 units within the canvas and lowered the target’s 95th-percentile thickness from 34.65 to 33.56 µm. The matched pad pass held 151.69 units when fresh, 135.17 after a 9 s wait and zero after 150 s. The fully set control preserved the measured planes exactly. The light skim deposited 15.99 units. These are native volume units.

The sponge held 95.55 tagged units after lifting. Its separate receiver windows started empty and gained 56.48 and 22.99 tagged units. Native receiver amounts match gross deposition less in-mark pickup. A disk-restored journal and a cold replay retained the same inventory, following-transfer receipts and final color, height, amount and tracer bytes. The final wipe disposed of the remaining 16.08 units and the later clean dab left the measured canvas unchanged. The checker verifies finite capacity and paint and donor balance. [Native recipe measurements](evidence/recipe-measurements.json)

## A deliberate revision in Cutbank at Dusk

At revision 42, extend the existing pad lift along the cool veil so the lighter tide line carries farther right. Preserve the existing lift entrance `[75,160,66,30]`. Compare the tail at `[200,161,52,23]` and check the surrounding working envelope `[155,150,120,50]`. The source is a saved stage of the existing painting, with a set underpainting, fresh tagged blue-gray veil and an initially clean 64 × 35 px pad. The revision holds the original entry poses, then extends the drag at lower pressure and lifts at x248.

Mean thickness in the target fell from 53.91 to 47.96 µm. The native RGB changed at 914 target cells and 1,444 whole-canvas cells. The lighter passage extends beyond its former tip in the whole view, and the raking crop shows the reduction in relief. The protected crop matches in every measured plane. All changes lie inside the declared envelope. Native tracer accounts for the amount removed to within float precision, including the small change in bound tagged material. Total canvas tracer fell by 12.304 units and the pad inventory grew by the same amount. Those are scripted observations. Independent artistic review is pending.

| View | Before | After |
| --- | --- | --- |
| Whole painting at the edit | [600 × 300](evidence/before.png) | [600 × 300](evidence/after.png) |
| Native neutral crop | [Before](evidence/before-neutral.png) | [After](evidence/after-neutral.png) |
| Registered raking crop | [Before](evidence/before-rake.png) | [After](evidence/after-rake.png) |

[Starting native journal](../authoring/fixtures/cutbank-pad.sqlite) · [Revised native journal at 42](evidence/revised.sqlite.gz) · [Signed native planes](evidence/native-delta.npz) · [Measurement receipt](evidence/measurements.json)

The original nine finishing actions also replay through revision 51. The effect survives. In that continuation, 70 protected RGB cells differ by at most one 8-bit level, the maximum protected height difference is 0.183 µm, and 75 changed RGB cells fall outside the revision-42 envelope. The exact preservation check applies at the revision-42 decision point. Inspect neighboring regions again when continuing with intersecting marks. [Finished original](evidence/finished-before.png) · [Finished revision](evidence/finished-after.png) · [Complete revised native journal](evidence/finished-revised.sqlite.gz) · [Finished RGB and height differences](evidence/finished-delta.npz)

### Lift after the original finishing strokes

A second guarded edit starts from the complete 51-action painting. The pad lifts the far end of the veil at revision 52 after recovering the original saved head. The target drops 9.07 µm on average and 945 target RGB cells change. The 66 × 30 entrance remains exact in RGB, physical height, total paint, tagged paint, bound paint and bound tag. The pad gains 20.159 tagged native units, matching the canvas loss to less than 0.000001 unit. A cold reopen recovers both native fields and retained pad inventory. Journal and exported study give identical registered native color and height through 12 replay frames.

[Finished before](evidence/finished-guard/before.png) · [Finished after](evidence/finished-guard/after.png) · [Revised journal](evidence/finished-guard/revised.sqlite.gz) · [Exact gesture and checks](evidence/finished-guard/receipt.json)

```sh
python3 evaluation/wet-recipes/finished_guard.py work/finished-guard
python3 paint.py export work/finished-guard/revised.sqlite work/finished-guard/study.json
python3 paint.py relief-replay capture work/finished-guard/revised.sqlite work/finished-guard/journal-capture \
  --journal --after 51 --at 52 --crop 190 155 77 38 --every-ms 20
python3 paint.py relief-replay capture work/finished-guard/study.json work/finished-guard/study-capture \
  --after 51 --at 52 --crop 190 155 77 38 --every-ms 20
```

### Reproduce and review

```sh
A=evaluation/authoring
for repeat in 1 2; do
  python3 "$A/pilot.py" run work/cutbank-pad cutbank-pad \
    "$A/wet-revision/config.json" "$A/wet-revision/driver.py"
done
python3 "$A/pilot.py" summary work/cutbank-pad
python3 "$A/wet-revision/evidence.py" work/cutbank-pad/ATTEMPT work/cutbank-evidence --finish
python3 "$A/test_pilot.py" -v
python3 -m unittest discover -s tests
python3 evaluation/evaluate.py run work/wet-performance performance-native
python3 evaluation/evaluate.py run work/wet-visual visual-tools
```

Use the printed attempt ID. The [targeted authoring lane](../authoring/README.md) retains the v1 result, seal, full native measurement bundles and human-review assignment in each attempt. It compares reopened native state with an independent exported replay at the saved digest. The recipe and painting images use the existing native observation API and a fixed native raking light for the local crops. The [visual review workflow](../VISUAL.md) provides the separate blinded browser ballot when human reviewers are available.

Two follow-up forks kept the edit at the original 320 ms duration and preserved the same entry poses. The earlier departure retained a 5.80 µm reduction and cut the finished protected differences from 70 RGB cells to 3. Departing from the original path later cut that to one RGB cell, with a weaker 0.99 µm reduction. The revisions change local travel speed as well as contact timing. Retain the released example and measure the protected area after the later marks. [Exact variant poses and final differences](evidence/pad-edit-duration.json)

The Mac integration run recovered the same guarded and finished revision digests. The at-edit RGB difference plane matched exactly. The largest cross-host difference between measured height deltas was 0.00040 µm, recorded across the finished painting. The same protected limits held.

Both scripted attempts completed and sealed. Their start and end digests, RGB, free surface, amount and tracer matched exactly across repeats. The performance workloads passed on this Cloud host. Median warm-edit workload time was 31 ms on the compact panel and 6.12 s on the oil-fast painting. The captured authoring attempt used five requests, including four inspections, in 139 s with concurrent workloads. These timings describe the runs and carry no speed threshold.

## Diagnose a weak result

Check the mobile amount and dwell before blaming contact. Check the actual angle and contact footprint if a wet rim sits outside the working edge. Compare tagged pickup, post-stroke inventory and net donor on both receiving marks. These distinguish a missed overlap from a full store, weak release or paint returned to the donor passage during contact. A visible edge can still need a shorter or less persistent gesture. Keep transport and loading fixed if testing whether the hue alone is the problem.

The continuously pressed brush return remains experimental. At guard-radius factor 2, changing material pitch moved short-turn pickup by less than 4%; changing the radius factor from 1.5 to 2.5 moved it by roughly 36%. The sail hook still showed no positive direct-tip pickup. These recipes use explicit lift when recontact is intended and leave the recommended oil-fast behavior in place. [Pressed-return resolution study](../../outputs/paint-physics/Pressed-return-resolution.md)
