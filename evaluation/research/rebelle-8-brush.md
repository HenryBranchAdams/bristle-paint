# Which strokes distinguish contact, pickup and relief transport?

Use one single-color pull, one donor crossing with a clean receiver, and one ridge crossing. For each pair, fix the path, timing, orientation, charge, seed and ground except for the named variable. **W** is the median visible width at three preselected transverse body sections. Match W within 15% and physical scale within 5% where known. Keep the factory-preset pass and log any tuning. [Comparison protocol][protocol]

## 1. Press, hold and release on smooth and toothed ground

Pull a loaded flat horizontally, raise pressure, hold it through the body and ease off while moving. Repeat on both grounds with level and mirrored lean. Save the blank, touchdown, body and tail. Select a Bristle preset in Rebelle 8 Pro's Oils & Acrylics tool. Brush Form at 0 changes strand spacing with width. At 100 it recruits or drops strands at fixed positions. A tilt-sensitive Edges curve can favor one side. Measure groove count, spacing/W, persistence length/W and signed edge position/W in color and paint-only height. A feature that reverses sides with lean implicates the brush. A pattern registered to the blank in paint-only height implicates contact with that ground. [Bristle engine][category] · [Brush Form][form] · [Bristle and edge controls][shape]

I replayed the two controlled fixtures with their 26 px flat and 0.5184 mg charge. At y = 60 px and 90° ferrule angle, the `(ms, x, pressure)` knots were `(0,18,0), (80,34,.75), (305,94,.75), (410,118,.15), (435,123,0)`. With signed lean −0.35, 0 or +0.35, all six runs gave W = 28 px and a median 24 firm hairs at 100–285 ms. W used the outer visible span at x = 50, 65 and 80 with a 12% threshold along the blank-to-load sRGB axis. At 405 ms the firm-contact center moved from −0.15W to +0.12W across opposite leans on smooth ground and from −0.13W to +0.12W on the synthetic tooth. Log Rebelle's x/y tilt in degrees separately. [Ground pair][pairs] · [Native contact][contact] · [Hair fields][trace] · [Rebelle pointer axes][pointer]

## 2. Cross a donor stripe and print after lift

Pull red through a narrow transverse stripe, blue under half the flat and red under the other half at equal starting height. Swap halves on a repeat. In **Paint & Mix**, enter at 0.60 pressure after peaks of 0.62 or 0.85. The falls are 3.2% and 29.4%. At an explicit 10% threshold, only the higher peak should engage mixing. Use uniform per-bristle pressure response and leave per-move ratio overrides unset. Repeat at threshold 100, which holds both in painting mode. A donor-color difference specific to the 10% pair supports the switch. If it persists at 100, check charge spent and contact geometry. Bristle itself retains compression history. [Mix curves][mix] · [Native release history][history]

On the mixing-enabled path compare low/high **Average Smudge Color** with automatic averaging, blend substitution, multicolor loading and color noise off. Local pickup predicts blue will follow the donor's side when the halves swap. Averaging predicts weaker lateral separation. Measure donor reach/W and left–right blue contrast at 0.25W, 0.5W and 1W past the exit. Print on virgin ground after lift without reloading. Compare Dirty Brush on/off, a donor-free pass and a branch cleaned just before printing. Score excess blue in the print. Rebelle cleaning restores the primary color, while a full Bristle wipe empties the brush. Rebelle documents a normalized update of tip color from underlying, fresh and previous color. Bristle can tag and count donor taken up, held at lift and released per print. [Smudge settings][mix] · [Dirty Brush][oil] · [Tip-color update][colors] · [Flat crossing and two prints][flick] · [Native donor ledger][ledger]

## 3. Cross a fresh ridge, then test the blank

Cross the same saved fresh blue ridge at right angles with a lightly loaded flat and, in a separate replay, with Rebelle **Blend** or a wiped Bristle flat. Continue onto bare ground. Run a fresh clean tool on a separate blank and leave one ridge untouched for equal time. Save color and height before, during and after contact. Measure crest displacement/W, downstream furrow length/W and signed height changes at the center, shoulders and exit. Covering can raise the crest in place. Lateral transport predicts a donor deficit paired with a nearby gain. Donor on the brush or next print accounts for some ridge loss. Height gain on the clean blank tests for residue. [Blend behavior][oil] · [Native displacement and idle control][residual]

For Bristle, subtract local ground from free surface. Per cell compute Δcanvas volume − (deposits − pickups), and repeat for tagged donor. Compare this residual with the idle control. On a squeeze-enabled study repeat with `pressure_displacement` off. The existing layer-order pair uses a 105-second model-set base. For Rebelle use layer RGBA and paper-free bump. Fresh oil alone enters `bump_dry`. A change confined to RGBA supports color mixing. Absolute mass, individual contacts and transfer routes are unobserved. [Measurement fields][measure] · [Squeeze switch][switch] · [Layer-order fixture][pairs] · [Motion IO fields][fields]

**Falsifying a repair.** In the prepared-ground return, a loaded flat carried away 0.263 mg of tagged donor and printed 0.120 mg. A flat wiped *before pickup* carried away 0.402 mg and printed only 0.062 mg. The set donor gave zero on both prints. A shortage of retained paint alone cannot explain the weaker print. Check release before increasing pickup. Likewise, all 716 visually missed sites on the second filmed oil mark received direct native deposits. [Return measurements][returns] · [Filmed calibration][calibration]

**Capture limits.** Record build, edition, preset hash, curves, Oiliness, Length and paper scale. The developer reported a default mixing threshold of 0 in Rebelle 7. The 8.4 manual gives 10. Early-access 8.0.8 changed opacity to act per bristle and reported low-impasto gain during blending, invisible residue and missed 5 px brushes. Retest on the chosen build. Bristle's Motion IO exporter targets 8.2+ and emits only the depletion ramp. Its 5 ms grid gives command offsets. Actual oil timing is unverified. Press starts a stroke, each move draws one event behind, and coincident points can splat on release. The vendor's six-frame, nine-field Rebelle 7 archive applies oil over watercolor. Current-build oil-only specimens still require capture. [Threshold history][threshold] · [8.4 curves][mix] · [Migration notes][migration] · [Exporter][exporter] · [Pointer timing][pointer] · [Vendor example and archive][sample]

[protocol]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/evaluation/PAINT_COMPARISON.md
[pairs]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/evaluation/paint_comparison.v2.json
[contact]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/src/bristle.cpp#L2748-L2770
[trace]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/engine.py#L93-L98
[form]: https://www.escapemotions.com/products/rebelle/manual/8.4/interface/panel-brush-creator/bristle-brushes/stroke/
[category]: https://www.escapemotions.com/blog/rebelle-8-bristle-brushes
[shape]: https://www.escapemotions.com/products/rebelle/manual/8.4/interface/panel-brush-creator/bristle-brushes/shape-bristle/
[mix]: https://www.escapemotions.com/products/rebelle/manual/8.4/interface/panel-brush-creator/bristle-brushes/paint/#mixing
[oil]: https://www.escapemotions.com/products/rebelle/manual/8.4/interface/panel-properties/oil/
[colors]: https://www.escapemotions.com/products/rebelle/motionio_doc/reference/json_events_reference/#brush-color-mixing-internals
[pointer]: https://www.escapemotions.com/products/rebelle/motionio_doc/reference/json_events_reference/#pointer_move
[history]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/src/bristle.cpp#L329-L362
[flick]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/outputs/paint-physics/evidence/pickup-on-lift/flick-crossing.json
[ledger]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/carry.py#L17-L40
[residual]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/bench/displacement.py#L19-L58
[switch]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/engine.py#L855-L874
[measure]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/measurement.py#L126-L161
[fields]: https://www.escapemotions.com/products/rebelle/motionio_doc/reference/import_export_data/
[returns]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/outputs/paint-physics/evidence/wet-return-carry/comparison.json
[calibration]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/evaluation/OIL.md#what-an-artist-can-change-at-lift
[migration]: https://www.escapemotions.com/community/forum/t/44415/rebelle-8-0-8-changes-in-bristle-brushes
[threshold]: https://www.escapemotions.com/community/forum/t/41214/rebelle-7-pro-oil-brushes-bugs-paint-loading-over-smudging-fake-canvas-texture/2
[exporter]: https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/evaluation/rebelle_events.py#L54-L105
[sample]: https://www.escapemotions.com/products/rebelle/motionio_doc/example_export/
