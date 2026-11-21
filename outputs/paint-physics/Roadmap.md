# Bristle Paint development roadmap

## Current status

**Fix paint delivery as one load runs down.** The light flat fades even while the touching bristles still have paint. It releases about 1.5% of its first straight wipe deposit during lift. Feeding the exterior from between the bristles strengthened the first firmer pull but weakened the next two. Keep the recommended 3 mm flat and its saved 50 µm prepared ground as the baseline. [Successive pulls and release timing](Wipe-delivery.md) · [Operating guide](../../README.md#start-with-the-oil-flat)

In the body, test which contacts leave enough paint to make a visible track. Compare the tip footprint, accepted deposit and final thickness through three pulls from one charge. Match the first pull's gross release to see whether an apparent gain comes from placing paint more effectively. Use the longer rounded-lift gesture to test changes at the ending. [Matched wipe replays](Selective-wipe.md) · [Lift and receiver prints](Lift-width.md)

Judge the whole stroke and native detail against real oil. Look for substantial interrupted tracks as the brush depletes and an ending the artist can vary with lift. Check the loaded body for groove variation and coverage. A gain should survive finer sampling and preserve pressure-pushed ridges and wet carry.

## Checks for the behavior that changed

- **Contact and displacement.** Check the footprint through an edge turn or reversal and lift. Refine movement sampling with overlapping tips. Check material pitch at fixed physical brush width when fine streaks or gaps change. [Sampling controls](Swept-pressure.md)
- **Wet transfer.** Follow tagged pigment from a wet stripe through the brush and two clean prints. Check where the streaks land and balance paint and pigment across canvas, brush and wipes. For layer changes, reuse the thin fresh cover, shallow and deep reworking, set undercoat and aging-order regressions. [Wet crossing](Field-checkpoint.md#do-individual-bristles-need-to-follow-the-ground) · [Kernel checks](../../tests/wet_rework.cpp)

## Next painting checkpoint

Choose a dense passage late in a complete painting. Replay the preceding strokes so the brush encounters its accumulated underpaint. Keep the artist’s paths fixed. In separate journals, compare `--oil` and `--oil-fast` over the same actions. Both retain pressure displacement. Only `--oil` includes resting flow. Inspect the passage in context and time strokes, waits, cropped inspection and reopen/replay separately. Use elapsed time and peak memory to locate a stall. A speed-only change should reproduce the same fields and pixels. Reuse the deterministic replay and fork checks when saved state is affected. [Passage timings](Field-checkpoint.md#where-resting-leveling-spends-time) · [Journal baseline](Second-pull.md#recommended-journal)

<a id="the-prepared-canvas-is-part-of-the-contact-model"></a>

## The working surface and the light it returns

The ground uses reconstructed cotton relief with assumed primer fill and tooth. When weave looks excessive, compare loaded, light and overpainted passes on the prepared ground and a smooth control. Read actual gaps, wet thickness, backing visibility and relief at the same sites as paint builds. Test optics against black and white backings at known film thickness. Investigate uptake or canvas flex if the remaining error varies consistently with elapsed time or mounting. [Surface controls](Prepared-canvas.md) · [Backing comparison](Brush-hiding.md)

## Prioritized physical validation

For calibration, use one documented flat, two oil paint lots and the same prepared canvas and smooth control. Record load, force and motion. Weigh brush and support between pulls. Measure footprint and drag during contact, then ridge height at release and after rest. Fit working resistance and ridge retention independently. Freeze settings and predict fresh whole strokes, including depletion and a wet crossing with two weighed prints. Judge error against variation across repeats. Visual comparisons and numerical checks can guide development while those measurements are unavailable. [Capture procedure](Registered-capture.md) · [Integrated trial](Flat-brush-trials.md)

Keep a proposed experiment here when its outcome could change a brush control, a visible mark or the cost or reliability of painting. Record completed experiments in the [progress record](Progress.md). Earlier proposals remain available in the [roadmap before this review](https://github.com/HenryBranchAdams/bristle-paint/blob/4db510bce2ed59b04d461ce765039fe80a6946e9/outputs/paint-physics/Roadmap.md).
