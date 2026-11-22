# Bristle Paint development roadmap

## Current status

**Fix paint delivery as one load runs down.** The light flat fades even while the touching bristles still have paint. It releases about 1.5% of its first straight wipe deposit during lift. Feeding the exterior from between the bristles strengthened the first firmer pull but weakened the next two. Keep the recommended 3 mm flat and its saved 50 µm prepared ground as the baseline. [Successive pulls and release timing](Wipe-delivery.md) · [Operating guide](../../README.md#start-with-the-oil-flat)

Brief alternating lean at steady pressure shortened thick tracks on the medium edge wipe and preserved the next two deposits. At matched geometry on a wet film, pickup replaced part of the fresh delivery with old pigment. New oil journals save the local relief and coat response that shortened thick tracks while restoring most of the lost delivery on Counterweight. The tracks still run much longer than visible color in the photographed oil marks.

Brief modeled release of separate bristle groups shortened thick tracks on prepared ground at finer sampling. Film damping kept the wet crossing and both prints close to baseline, but narrow pulls over accumulated paint still left long parallel bands. Test when individual groups lose and regain delivery over paint while neighbors still lay down color. Follow tip and exterior stock through the body, lift and next two pulls. The connected-tip lift preserved loaded delivery but weakened the next two light pulls. Limiting sheet buildup on the current pass shrank the light caps at finer sampling and kept wet carry, with a smaller delivery loss. Six real oil scans still showed dark, broken endings that neither trial reproduced. Prioritize stronger, intermittent body tracks from neighboring bristle groups at comparable deposit and check the carry from the following two strokes. Keep the film acceptance trial available for overbuilt endings. [Interrupted tracks and native passage](Group-contacts.md) · [Lean and rolling release](Thick-tracks.md#shift-weight-between-the-edges-at-steady-pressure) · [Coated surfaces and representative passage](Coated-surfaces.md)

Judge the whole stroke and native detail against real oil. Look for substantial interrupted tracks as the brush depletes and an ending the artist can vary with lift. Check the loaded body for groove variation and coverage. A gain should survive finer sampling and preserve pressure-pushed ridges and wet carry.

## Checks for the behavior that changed

- **Contact and displacement.** Check the footprint through an edge turn or reversal and lift. Refine movement sampling with overlapping tips. Check material pitch at fixed physical brush width when fine streaks or gaps change. [Sampling controls](Swept-pressure.md)
- **Wet transfer.** Follow tagged pigment from a wet stripe through the brush and two clean prints. Check where the streaks land and balance paint and pigment across canvas, brush and wipes. For layer changes, reuse the thin fresh cover, shallow and deep reworking, set undercoat and aging-order regressions. [Wet crossing](Field-checkpoint.md#do-individual-bristles-need-to-follow-the-ground) · [Kernel checks](../../tests/wet_rework.cpp)

## Full-painting checks and restart cost

Counterweight completed all 487 actions at 2400 × 2400 with the saved local tip transfer and fast pressure solve in 17 min 47 s of direct action time. With resting flow enabled the same late pause again exceeded 120 s. Keep resting flow off for dense authoring. The complete journal reopened its verified preview in 0.21 s through the CLI. Its first edit reconstructed the full painting in 17 min 05 s with identical pixels and the same material state. Two narrower pulls from one charge worked over a second passage and still revealed parallel tracks. Keep the live session open during authoring. Profile what a restart checkpoint would need to preserve before changing journal storage. [Counterweight timings, journal and paint fields](evidence/counterweight/README.md)

<a id="the-prepared-canvas-is-part-of-the-contact-model"></a>

## The working surface and the light it returns

The ground uses reconstructed cotton relief with assumed primer fill and tooth. Modeled paint that fills the valleys gives a smoother face and longer tracks than a coat that follows the weave. Check that relationship on the chosen prepared canvas using matching loaded, light and overpainted marks on a smooth control. Read actual gaps, wet thickness, backing visibility and relief at the same sites as paint builds. A paired height shift exposed an absolute-height dependency in flank transfer, film release and pinning. A candidate uses local relief for transfer and the broader signed surface grade for tuft drag. It removes the measured datum error in both supports. Check its effect on actual marks before promoting it. [Height datum controls](evidence/release-origin/README.md) Test optics against black and white backings at known film thickness. Investigate uptake or canvas flex if the remaining error varies consistently with elapsed time or mounting. [Modeled coats](Coated-surfaces.md) · [Surface controls](Prepared-canvas.md) · [Backing comparison](Brush-hiding.md)

Integrate surface-lit replay from the same native RGB and height sample at every frame. Keep the export bounded and carry the saved support scale and enough surrounding height to compute normals. A small export already pairs these fields without changing the simulation. [Native frame bench](../../bench/native_texture_replay.py) · [Replay checks](evidence/surface-light/native-replay.json)

## Prioritized physical validation

For calibration, use one documented flat, two oil paint lots and the same prepared canvas and smooth control. Record load, force and motion. Weigh brush and support between pulls. Measure footprint and drag during contact, then ridge height at release and after rest. Fit working resistance and ridge retention independently. Freeze settings and predict fresh whole strokes, including depletion and a wet crossing with two weighed prints. Judge error against variation across repeats. Visual comparisons and numerical checks can guide development while those measurements are unavailable. [Capture procedure](Registered-capture.md) · [Integrated trial](Flat-brush-trials.md)

Keep a proposed experiment here when its outcome could change a brush control, a visible mark or the cost or reliability of painting. Record completed experiments in the [progress record](Progress.md). Earlier proposals remain available in the [roadmap before this review](https://github.com/HenryBranchAdams/bristle-paint/blob/4db510bce2ed59b04d461ce765039fe80a6946e9/outputs/paint-physics/Roadmap.md).
