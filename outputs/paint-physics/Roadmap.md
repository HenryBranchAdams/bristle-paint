# Bristle Paint development roadmap

## Current status

**Fix paint delivery as one load runs down.** The light flat fades while touching bristles still have paint. It releases about 1.5% of its first straight wipe deposit during lift. Use the recommended 3 mm flat and its saved 50 µm prepared ground. [Successive pulls and release timing](Wipe-delivery.md) · [Operating guide](../../README.md#start-with-the-oil-flat)

Ferrule angle changes which bristles make a track. Lean can lift a group and leave its neighbors touching. The Thaw shoreline comparisons show two ways a gap fills after that lift. Neighboring tips can deliver paint directly, and pressure can move paint from the nearby mark. The optional set-underpaint routing keeps one visible track opening on Thaw II at both movement samplings and preserves the loaded and wet crossing controls. The first later pull still reads as a continuous band. `--oil-fast` is the general-purpose setup. [Two-painting contact and pressure controls](Thaw-contact.md) · [Set-underpaint setting and release evidence](Set-underpaint-pressure.md)

Compare how individual groups stop and resume direct delivery when the brush has paint left. Use successive pulls from one load and include the smooth and prepared supports. Measure which groups lift or stop printing, what neighbors put into those lanes and how the paint that stays on the brush affects the next two landings.

An optional scumble transfer rule gives a wiped flat finer broken color by concentrating its existing tip dose on local rises. The effect survived finer material and motion sampling, and wet carry stayed close. It barely reads at whole-stroke size, and the loaded third pass loses some strong color, so the general oil-fast setup remains the reference. Spend the next delivery experiment on changes a painter can see across the body, lift and subsequent landings from the same load. [Matched scumble and deeper wet control](Wipe-delivery.md#let-the-lightly-supplied-tip-print-on-local-rises)

Judge the whole stroke and native detail against real oil. Look for substantial interrupted tracks as the brush depletes and an ending the artist can vary with lift. Check loaded coverage and groove variation, and match each pigment as well as total volume. A gain should survive finer sampling and preserve the next two pulls, pressure-pushed ridges and wet carry.

## Agent authoring milestone

A fresh agent painted an original 91-stroke seascape using the guide and public tools, then used `revise-stroke` to respond to a note on one wet reflection. The command forked from the exact parent, replayed the two later landings and returned two matched native comparisons and paint differences. The art trial exposed the cost of guessing the visible width of a partial charge on a turned flat. The guide now includes a scratch-mark check. [Agent guide](../../Agent-guide.md) · [Fresh-agent trial](Agent-authoring-trial.md)

The blind follow-up changed a lift on the complete 376-action Thaw II journal and received both native full paintings and two local comparisons in one command. Replay progress is available on stderr. Both full views matched independent replay. Reuse this procedure for painting checks when a material change makes a visible difference. [Whole-painting follow-up](Agent-authoring-trial.md#review-the-whole-painting-during-revision)

## Checks for the behavior that changed

- **Contact and displacement.** Check the footprint through an edge turn or reversal and lift. Refine movement sampling with overlapping tips. Check material pitch at fixed physical brush width when fine streaks or gaps change. [Sampling controls](Swept-pressure.md)
- **Wet transfer.** Follow tagged pigment from a wet stripe through the brush and two clean prints. Check where the streaks land and balance paint and pigment across canvas, brush and wipes. For layer changes, reuse the thin fresh cover, shallow and deep reworking, set undercoat and aging-order regressions. [Wet crossing](Field-checkpoint.md#do-individual-bristles-need-to-follow-the-ground) · [Kernel checks](../../tests/wet_rework.cpp)

## Full-painting checks and restart cost

Counterweight completed all 487 actions at 2400 × 2400 with the saved local tip transfer and fast pressure solve in 17 min 47 s of direct action time. With resting flow enabled the same late pause again exceeded 120 s. Keep resting flow off for dense authoring. The complete journal reopened its verified preview in 0.21 s through the CLI. Its first edit reconstructed the full painting in 17 min 05 s with identical pixels and the same material state. Two narrower pulls from one charge worked over a second passage and still revealed parallel tracks. Cold exact retries and stale guards now finish after checking the journal without native replay. Keep the live session open during authoring. A same-build regional checkpoint restored native state in under 0.5 s and replayed five exact continuation actions. The verified full-canvas state scores at 1.02 GiB in reversible blocks. It restored from RAM in 12.53 s with an exact first edit and a 3.63 GiB run peak. Establish a practical disk budget and an explicit checkpoint workflow that preserves journal fallback. The journal remains authoritative. [Counterweight timings, journal and paint fields](evidence/counterweight/README.md)

<a id="the-prepared-canvas-is-part-of-the-contact-model"></a>

## The working surface and the light it returns

The ground uses reconstructed cotton relief with assumed primer fill and tooth. Modeled paint that fills the valleys gives a smoother face and longer tracks than a coat that follows the weave. Check that relationship on the chosen prepared canvas using matching loaded, light and overpainted marks on a smooth control. Read actual gaps, wet thickness, backing visibility and relief at the same sites as paint builds. A paired height shift exposed an absolute-height dependency in flank transfer, film release and pinning. A candidate uses local relief for transfer and the broader signed surface grade for tuft drag. It removes the measured datum error in both supports. Matched lifts and wet carry stayed close on both grounds and on Counterweight’s glints. Keep the correction available for testing when a new measured support makes the remaining datum dependence matter. Test optics against black and white backings at measured film thickness. [Height datum controls](evidence/release-origin/README.md) Investigate uptake or canvas flex if the remaining error varies consistently with elapsed time or mounting. [Modeled coats](Coated-surfaces.md) · [Surface controls](Prepared-canvas.md) · [Backing comparison](Brush-hiding.md)

The public `texture-replay` command exports synchronized pigment, free-surface height and lighting from a saved study or journal. Counterweight’s late regional replay verifies that each frame’s measured height reproduces its own lighting. Use the export when a material change needs comparison under a side light. [Replay format and native passage](Surface-light.md#export-a-textured-passage)

## Prioritized physical validation

For calibration, use one documented flat, two oil paint lots and the same prepared canvas and smooth control. Record load, force and motion. Weigh brush and support between pulls. Measure footprint and drag during contact, then ridge height at release and after rest. Fit working resistance and ridge retention independently. Freeze settings and predict fresh whole strokes, including depletion and a wet crossing with two weighed prints. Judge error against variation across repeats. Visual comparisons and numerical checks can guide development while those measurements are unavailable. [Capture procedure](Registered-capture.md) · [Integrated trial](Flat-brush-trials.md)

Keep a proposed experiment here when its outcome could change a brush control, a visible mark or the cost or reliability of painting. Record completed experiments in the [progress record](Progress.md). Earlier proposals remain available in the [roadmap before this review](https://github.com/HenryBranchAdams/bristle-paint/blob/4db510bce2ed59b04d461ce765039fe80a6946e9/outputs/paint-physics/Roadmap.md).
