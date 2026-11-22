# Bristle Paint development roadmap

## Current status

**Use oil-fast for general painting.** Its 3 mm flat and saved 50 µm prepared ground give loaded bodies, wet crossing and carry from a single charge. The light flat still fades while touching bristles have paint. Its first straight wipe releases about 1.5% of the deposit during lift. [Successive pulls and release timing](Wipe-delivery.md) · [Operating guide](../../README.md#start-with-the-oil-flat)

Ferrule angle changes which bristles make a track. Lean can lift a group and leave its neighbors touching. The Thaw shoreline comparisons show two ways a gap fills after that lift. Neighboring tips can deliver paint directly, and pressure can move paint from the nearby mark. The optional set-underpaint routing keeps one visible track opening on Thaw II at both movement samplings and preserves the loaded and wet crossing controls. The first later pull still reads as a continuous band. [Two-painting contact and pressure controls](Thaw-contact.md) · [Set-underpaint setting and release evidence](Set-underpaint-pressure.md)

An optional scumble transfer rule gives a wiped flat finer broken color by concentrating its existing tip dose on local rises. The effect survived finer material and motion sampling, and wet carry stayed close. Extra travel at re-entry and the whole-brush threshold for skimming did little to explain uniform tracks in the tested marks. A separate published oil sheet still shows much less track continuity than the improved option. Use recorded contact and new deposits to test how actual loaded groups separate and meet again. [Matched scumble, deeper wet control and independent oil sheet](Wipe-delivery.md#let-the-lightly-supplied-tip-print-on-local-rises)

Allowing wet links to break or reform as the tips spread gave a stronger second wiped pull and a weaker third. The changed links did little for interruptions in a held reflection passage and shifted blue between the two receiver prints. Measure when the physical flat loses contact and when paint bridges actually separate. [Spacing experiment and native comparisons](Wet-link-spacing.md)

The experimental `brush_feed.tip_affinity` setting sustains fuller later strokes from one charge, including eight consecutive pulls and the Thaw II shoreline. The lightest wipe stays pale, strong tracks still need more believable breaks, and the second clean coupon after the controlled crossing gets less blue. [Paint stores, successive pulls and wet carry](Tip-refill.md)

Combining refill with scumble modestly shortens strong tracks with nearly the same deposit. The tested normal recovery lag creates more intermittent tip contact and ragged edges, but thins loaded strokes and weakens pickup and lift. The relay of thin paint during contact fills sites that would otherwise stay bare. Much of the strong color already follows continuous direct deposits. Measure the onset and return of contact beside a registered wet section before choosing a recovery time or a new transport rule. [Matched recovery, pressure and wet controls](Normal-recovery.md)

Judge the whole stroke and native detail against real oil. Look for substantial interrupted tracks as the brush depletes and an ending the artist can vary with lift. Check loaded coverage and groove variation, and match each pigment as well as total volume. A gain should survive finer sampling and preserve the next two pulls, pressure-pushed ridges and wet carry.

## Agent authoring milestone

A fresh agent painted an original 91-stroke seascape using the guide and public tools, then used `revise-stroke` to respond to a note on one wet reflection. The command forked from the exact parent, replayed the two later landings and returned two matched native comparisons and paint differences. The art trial exposed the cost of guessing the visible width of a partial charge on a turned flat. The guide now includes a scratch-mark check. [Agent guide](../../Agent-guide.md) · [Fresh-agent trial](Agent-authoring-trial.md)

The blind follow-up changed a lift on the complete 376-action Thaw II journal and received both native full paintings and two local comparisons in one command. Both full views matched independent replay. A second blind follow-up restored the brush inventory after closing and used it for a new ice fleck. Both workflows report progress on stderr. Reuse these procedures when a material change affects a passage. [Whole-painting and resume trials](Agent-authoring-trial.md#review-the-whole-painting-during-revision)

## Checks for the behavior that changed

- **Contact and displacement.** Check the footprint through an edge turn or reversal and lift. Refine movement sampling with overlapping tips. Check material pitch at fixed physical brush width when fine streaks or gaps change. [Sampling controls](Swept-pressure.md)
- **Wet transfer.** Follow tagged pigment from a wet stripe through the brush and two clean prints. Check where the streaks land and balance paint and pigment across canvas, brush and wipes. For layer changes, reuse the thin fresh cover, shallow and deep reworking, set undercoat and aging-order regressions. [Wet crossing](Field-checkpoint.md#do-individual-bristles-need-to-follow-the-ground) · [Kernel checks](../../tests/wet_rework.cpp)

## Full-painting checks and restart cost

The public disk checkpoint reduced first-edit time on the 487-action, 2400 × 2400 *Counterweight* from roughly 17 minutes to 8.60 s. It used 1.36 GiB and reproduced the full image, material crop and guarded edit. A fresh session falls back to the verified journal when the cache cannot be used. Keep resting flow off during dense authoring. Retain it for explicit rest studies, separately from the pressure solver that pushes ridges during contact. [Full-canvas timing and operating guide](evidence/counterweight/README.md#resume-the-full-painting-from-a-disk-checkpoint)

<a id="the-prepared-canvas-is-part-of-the-contact-model"></a>

## The working surface and the light it returns

The ground uses reconstructed cotton relief with assumed primer fill and tooth. Modeled paint that fills the valleys gives a smoother face and longer tracks than a coat that follows the weave. Check that relationship on the chosen prepared canvas using matching loaded, light and overpainted marks on a smooth control. Read actual gaps, wet thickness, backing visibility and relief at the same sites as paint builds. A paired height shift exposed an absolute-height dependency in flank transfer, film release and pinning. A candidate uses local relief for transfer and the broader signed surface grade for tuft drag. It removes the measured datum error in both supports. Matched lifts and wet carry stayed close on both grounds and on Counterweight’s glints. Keep the correction available for testing when a new measured support makes the remaining datum dependence matter. Test optics against black and white backings at measured film thickness. [Height datum controls](evidence/release-origin/README.md) Investigate uptake or canvas flex if the remaining error varies consistently with elapsed time or mounting. [Modeled coats](Coated-surfaces.md) · [Surface controls](Prepared-canvas.md) · [Backing comparison](Brush-hiding.md)

The public `texture-replay` command exports synchronized pigment, free-surface height and lighting from a saved study or journal. Counterweight and a whole *Thaw II* journal both verify the lighting of each frame from its own height. Use the export when a material change needs comparison under a side light. [Replay format and native passage](Surface-light.md#export-a-textured-passage)

An imported height map now carries forward the current oil starter's contact settings. The verified control uses the repository's reconstructed bare cotton. A measured primed height map and registered wet passes are still needed to choose primer relief and tooth for the recommended canvas. [Import and test a measured support](Prepared-canvas.md#import-a-measured-support)

## Prioritized physical validation

The next material calibration needs synchronized contact and wet-height measurements from one documented flat, two oil paint lots, one primed canvas and a smooth control. First capture three pulls from one weighed charge. Record normal force, motion, the wetted group footprint through one turn and lift, and new thickness and coverage at the same sites. Include a loaded and a lightly wiped start. The comparison should distinguish neighboring direct delivery, thin film left in a channel and a true gap. Add a wet crossing and two weighed prints with tagged donor. Measure ridge height at release and after rest. Fit working resistance and ridge retention independently, freeze settings, and predict fresh whole pulls against repeat uncertainty. [Capture procedure](Registered-capture.md) · [Integrated trial](Flat-brush-trials.md)

The frozen trial can already report deposit mass, paint left on the brush, width and timed height on each successive coupon, with mass variation across independent repeats. Its controls use manufactured observations. The missing physical observations are the matched charge and coupon weights, calibrated force and footprint on the same clock, and registered bare and wet heights on the chosen supports. [Successive pulls and repeat scoring](Flat-brush-trials.md#three-pulls-from-one-weighed-charge)

Keep a proposed experiment here when its outcome could change a brush control, a visible mark or the cost or reliability of painting. Record completed experiments in the [progress record](Progress.md). Earlier proposals remain available in the [roadmap before this review](https://github.com/HenryBranchAdams/bristle-paint/blob/4db510bce2ed59b04d461ce765039fe80a6946e9/outputs/paint-physics/Roadmap.md).
