# Bristle Paint development roadmap

## Current status

**Use oil-fast for general painting.** Its 3 mm flat and saved 50 µm prepared ground give loaded bodies, wet crossing and carry from a single charge. The light flat still fades while touching bristles have paint. Its first straight wipe releases about 1.5% of the deposit during lift. [Successive pulls and release timing](Wipe-delivery.md) · [Operating guide](../../README.md#start-with-the-oil-flat)

New oil journals use the local charge for the light-contact dose and footprint. This makes a light edge mark respond to its own charge, and gave a narrow painted mast slightly more body. A separate leading pickup face keeps wet carry across two prints. On the light crossing the second print gets less of that carry, and the front and side pressure ridges persist. The whole-width depleted tracks still need work. [Local light-contact decision and checks](Local-light-contact.md)

Ferrule angle changes which bristles make a track. Lean can lift a group and leave its neighbors touching. The Thaw shoreline comparisons show two ways a gap fills after that lift. Neighboring tips can deliver paint directly, and pressure can move paint from the nearby mark. The optional set-underpaint routing keeps one visible track opening on Thaw II at both movement samplings and preserves the loaded and wet crossing controls. The first later pull still reads as a continuous band. [Two-painting contact and pressure controls](Thaw-contact.md) · [Set-underpaint setting and release evidence](Set-underpaint-pressure.md)

The optional scumble rule concentrates a wiped tip's dose on local rises and gives finer broken color. The effect survived finer material and motion sampling, and wet carry stayed close. A published oil sheet still shows shorter tracks. Measure the onset and return of contact beside the wet profile so a raised tip, an interrupted dose and a gap filled by pressure can be distinguished at the same sites. [Matched scumble and independent oil sheet](Wipe-delivery.md#let-the-lightly-supplied-tip-print-on-local-rises) · [Contact and displacement controls](Normal-recovery.md)

Experimental `brush_feed.tip_affinity` gives fuller later strokes from one charge. Coat-limited refill and stronger continuous delivery increased the wiped coupon dose while keeping wet carry close. Long tracks remained. Pausing delivery until the tip refilled weakened the late body. The tested pauses and coat limits stay in the bench. [Successive pulls and stored refills](Tip-refill.md) · [Coat limits and wet carry](Coated-refill.md) · [Interrupted delivery and painted passage](Tip-drawdown.md)

Stopping pressure relay at dry cells under the brush restricted spill from the test plate and preserved wet crossing pickup. It left the late tracks continuous on prepared and smooth supports and made little visible difference in a new painted passage. The next crossing can compare the predicted front and side piles against separately registered relief. [Pressure boundary controls](Track-takeover.md#stop-pressure-at-dry-sites-inside-the-contact)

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

New oil journals use local relief for tip, flank and lift transfer and a broader signed grade for tuft drag. The saved response removes the tested height-reference error and keeps the wet carry and the loaded body close at finer sampling. [Paired surface controls and whole painting](Surface-response.md)

The ground uses reconstructed cotton relief with assumed primer fill and tooth. Check the relationship between valley fill and groove continuity on a measured primed canvas and a smooth control. Match loaded, light and overpainted strokes. Read actual gaps, wet thickness, backing visibility and relief at the same sites as paint builds. Test optics against black and white at measured film thickness. Investigate uptake or canvas flex if the remaining error varies consistently with elapsed time or mounting. [Modeled coats](Coated-surfaces.md) · [Surface controls](Prepared-canvas.md) · [Backing comparison](Brush-hiding.md)

The public `texture-replay` command exports synchronized pigment, free-surface height and lighting from a saved study or journal. Counterweight and a whole *Thaw II* journal both verify the lighting of each frame from its own height. Use the export when a material change needs comparison under a side light. [Replay format and native passage](Surface-light.md#export-a-textured-passage)

The importer also replays measured solid oil relief under the same loaded, light and overpainted marks as smooth and modeled primed controls. Two passes can conceal the backing and leave its relief visible. Corrected regridding keeps both overpainting motions at their recorded locations. A measured exposed primer and registered wet passes on that same preparation are still needed to choose primer relief and tooth. [Measured oil comparisons and scan input](Measured-underpaint.md)

## Prioritized physical validation

The next material calibration needs synchronized contact and wet-height measurements from one documented flat, two oil paint lots, one primed canvas and a smooth control. First capture three pulls from one weighed charge. Record normal force, motion, the wetted group footprint through one turn and lift, and new thickness and coverage at the same sites. Include a loaded and a lightly wiped start. The comparison should distinguish neighboring direct delivery, thin film left in a channel and a true gap. Add a wet crossing and two weighed prints with tagged donor. Measure ridge height at release and after rest. Fit working resistance and ridge retention independently, freeze settings, and predict fresh whole pulls against repeat uncertainty. [Capture procedure](Registered-capture.md) · [Integrated trial](Flat-brush-trials.md)

The frozen trial reports deposit mass, paint left on the brush, width and timed height on each successive coupon. It pairs firm-tip spans, contact within registered windows and measured force against native pose times. It reports variation across matched repeats and can score the change in brush and canvas inventory before and after the crossing and signed relief in three bands during contact. The controls use manufactured observations. Match charge and coupon weights, calibrated force and a local view of the tips on the same clock, and registered bare and wet heights on the chosen supports. [Successive pulls and repeat scoring](Flat-brush-trials.md#three-pulls-from-one-weighed-charge) · [Crossing and receiver inventory](Registered-capture.md#measure-the-brush-and-canvas-at-the-crossing) · [Front and side relief](Registered-capture.md#compare-moving-wet-relief-ahead-of-and-beside-the-brush) · [Timed contact capture](Registered-capture.md#compare-timed-contact-and-force)

Keep a proposed experiment here when its outcome could change a brush control, a visible mark or the cost or reliability of painting. Record completed experiments in the [progress record](Progress.md). Earlier proposals remain available in the [roadmap before this review](https://github.com/HenryBranchAdams/bristle-paint/blob/4db510bce2ed59b04d461ce765039fe80a6946e9/outputs/paint-physics/Roadmap.md).
