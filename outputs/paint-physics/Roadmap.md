# Bristle Paint development roadmap

## Current status

**Fix paint delivery as one load runs down.** The light flat fades even while the touching bristles still have paint. It releases about 1.5% of its first straight wipe deposit during lift. Feeding the exterior from between the bristles strengthened the first firmer pull but weakened the next two. Keep the recommended 3 mm flat and its saved 50 µm prepared ground as the baseline. [Successive pulls and release timing](Wipe-delivery.md) · [Operating guide](../../README.md#start-with-the-oil-flat)

Brief alternating lean at steady pressure shortened thick tracks on the medium edge wipe and preserved the next two deposits. The level brush still leaves long tracks. A grain rule based on local relief corrected excess delivery on a raised coat and cut delivery from one wiped load by 10–17% over Counterweight's accumulated underpaint. Restoring the current scale inside that rule left nearly the same loss in the narrow flat. The current rule remains recommended. Next isolate how much paint a wet or set film accepts at comparable contact. Check the body and lift while tracing paint held by contacting tips. [Lean and rolling release](Thick-tracks.md#shift-weight-between-the-edges-at-steady-pressure) · [Coated surfaces and representative passage](Coated-surfaces.md)

Judge the whole stroke and native detail against real oil. Look for substantial interrupted tracks as the brush depletes and an ending the artist can vary with lift. Check the loaded body for groove variation and coverage. A gain should survive finer sampling and preserve pressure-pushed ridges and wet carry.

## Checks for the behavior that changed

- **Contact and displacement.** Check the footprint through an edge turn or reversal and lift. Refine movement sampling with overlapping tips. Check material pitch at fixed physical brush width when fine streaks or gaps change. [Sampling controls](Swept-pressure.md)
- **Wet transfer.** Follow tagged pigment from a wet stripe through the brush and two clean prints. Check where the streaks land and balance paint and pigment across canvas, brush and wipes. For layer changes, reuse the thin fresh cover, shallow and deep reworking, set undercoat and aging-order regressions. [Wet crossing](Field-checkpoint.md#do-individual-bristles-need-to-follow-the-ground) · [Kernel checks](../../tests/wet_rework.cpp)

## Next painting checkpoint

On Counterweight's accumulated underpaint, the native crop took 58.53 seconds for six strokes with resting flow and 0.44 seconds without. Use `--oil-fast` for ordinary painting. Pressure solving and routing dominate the 2400 × 2400 opening. Allocating ordered curing history only in requested measurement areas saved 50.6 MiB of stored payload there with exact replay. Repeat the full-size process measurement to establish peak memory. Reopening a verified preview takes about 70 ms through the CLI. The first edit still reconstructs native paint state. Benchmark the full sequence when a dedicated run is available. [Counterweight timings, journal and paint fields](evidence/counterweight/README.md)

<a id="the-prepared-canvas-is-part-of-the-contact-model"></a>

## The working surface and the light it returns

The ground uses reconstructed cotton relief with assumed primer fill and tooth. Modeled paint that fills the valleys gives a smoother face and longer tracks than a coat that follows the weave. Check that relationship on the chosen prepared canvas using matching loaded, light and overpainted marks on a smooth control. Read actual gaps, wet thickness, backing visibility and relief at the same sites as paint builds. Test optics against black and white backings at known film thickness. Investigate uptake or canvas flex if the remaining error varies consistently with elapsed time or mounting. [Modeled coats](Coated-surfaces.md) · [Surface controls](Prepared-canvas.md) · [Backing comparison](Brush-hiding.md)

## Prioritized physical validation

For calibration, use one documented flat, two oil paint lots and the same prepared canvas and smooth control. Record load, force and motion. Weigh brush and support between pulls. Measure footprint and drag during contact, then ridge height at release and after rest. Fit working resistance and ridge retention independently. Freeze settings and predict fresh whole strokes, including depletion and a wet crossing with two weighed prints. Judge error against variation across repeats. Visual comparisons and numerical checks can guide development while those measurements are unavailable. [Capture procedure](Registered-capture.md) · [Integrated trial](Flat-brush-trials.md)

Keep a proposed experiment here when its outcome could change a brush control, a visible mark or the cost or reliability of painting. Record completed experiments in the [progress record](Progress.md). Earlier proposals remain available in the [roadmap before this review](https://github.com/HenryBranchAdams/bristle-paint/blob/4db510bce2ed59b04d461ce765039fe80a6946e9/outputs/paint-physics/Roadmap.md).
