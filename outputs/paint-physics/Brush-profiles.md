# Choosing a flat by the mark it leaves

The width-only flat is still the default. In the matched panel, **Firm sparse** makes narrow groups of stronger tracks. **Compliant dense** covers more of the width at light and medium pressure with fewer high ridges at medium pressure. The results support both choices for this prepared-ground experiment. The default remains a middle option.

| Choice | Use in a passage | Starting point on this 40 px flat |
| --- | --- | --- |
| Width-only flat | General contact and the existing oil workflow | Start at 0.40–0.60 pressure and 130 native units at the tips |
| `firm-sparse-v1` | Separate stems, stubble and short dragged highlights | Use 0.31–0.59 pressure and 130–150 native units at the tips |
| `compliant-dense-v1` | Low-relief veils, soft reflections and thin passages | Use 0.25–0.56 pressure and 130–170 native units at the tips |

Those settings describe the saved examples and are starting points for the documented scale and paint. At the panel's calibration, 130–170 native volume units correspond to 0.2496–0.3264 mg. A weighed load uses `mass_mg`. An ordinary fractional load uses `amount` and scales with capacity. A long path can run out of accessible paint before its high-pressure section.

Save widths in `brushes` and select a versioned preset for any named flat. Actions continue to address the brush name. The study's existing seed and a hash of the brush name determine the deterministic fiber arrangement. Keep both fixed when comparing contact.

```json
{
  "brushes": {"flat": 40, "stems": 40, "veil": 40},
  "brush_profiles": {"stems": "firm-sparse-v1", "veil": "compliant-dense-v1"}
}
```

## What changes at the surface

The existing flat varies hair radius, reach and flex. Hair flex already changes drag lag, wet tuft deformation and release geometry. Free-tip recession, retained bending, feed and paint placement already have separate settings. These two presets reuse the flex law and the existing pressure-driven spread and change the number of hairs across the ferrule. They use the same contact and transfer solvers as the width-only flat.

| Profile | Compliance multiplier | Pressure splay multiplier | Hair density multiplier | Hairs at panel width | Internal capacity |
| --- | ---: | ---: | ---: | ---: | ---: |
| Width-only | 1 | 1 | 1 | 37 | 4,394.42 |
| Firm sparse | 0.55 | 0.65 | 0.48 | 18 | 2,220.94 |
| Compliant dense | 1.35 | 1.22 | 1.45 | 54 | 6,463.88 |

Splay scales the pressure term and leaves the unloaded base spread fixed. Density spaces the resulting hair count across the full width and preserves the individual hair capacity laws. Internal capacity in this panel shifts by −49.5% and +47.1%. Outside-coat capacity also follows the generated hairs. These are qualitative simulation settings. In single-axis controls, changing compliance alone shifts the dragged tip centers, changing splay alone widens the contact, and changing density alone changes the count.

## Matched load and wet controls

The three columns preserve one brush name, one seed, 40 px width, the same tracks and the same pressure sequence. Fresh loads on the flat supplied 130 native units and started with all 130 at the tips within 0.001 units. Each blue bank used the same separate default brush and matched dose. The top stroke steps through 0.25, 0.52 and 0.79 pressure as the charge depletes. The middle row is the fresh crossing and two receiving prints. The bottom row repeats it after a 105-second wait. The right-hand prints have no reload between them.

![Matched color panel at native pixel size](evidence/brush-profiles/panel-color.png)

![Matched raking-light panel at native pixel size](evidence/brush-profiles/panel-relief.png)

At 0.52 pressure, the mean count of painted pixels across the midsection per column was 34.9 for the width-only flat, 26.2 for firm sparse and 39.9 for compliant dense, using 0.25 µm paint thickness as the cutoff. The same windows contained 69, 124 and 36 sites above 2 µm. At 0.79 pressure, the sparse flat still left distinct thicker tracks. The other two were close to exhausted. This is a matched sequence with depletion, so the last section alone cannot establish an isolated pressure-response law.

| Blue transfer in native units | Width-only | Firm sparse | Compliant dense |
| --- | ---: | ---: | ---: |
| Fresh crossing pickup | 45.66 | 34.13 | 52.95 |
| First clean print deposit | 1.25 | 1.49 | 1.27 |
| Second clean print deposit | 1.09 | 1.35 | 1.26 |
| Set crossing pickup and both print deposits | 0 | 0 | 0 |
| Pickup at or after the still-pressed turn | 0.10 | 0.32 | 0.10 |
| Pickup at or after the lifted turn | 3.45 | 14.24 | 1.75 |

The 1 mm reversal case begins with fully tagged paint, so its later prints contain both recovered and original paint. The crossing isolates carried blue because the crossing brush starts with untagged red. Still-pressed return pickup remains small next to a full lift for all three profiles. Profile variation leaves the active-pass limit in place. Continued work on intentional wet blending and the locally vacated footprint remains on the brush roadmap. [Return-contact experiment](Return-contact.md) · [Brush roadmap](Roadmap.md)

![Pressed and lifted controls at native pixel size](evidence/brush-profiles/return-color.png)

The panel and return ledgers record supplied, retained, canvas and wiped amounts at every action, in total and tagged native units. The maximum absolute residual across those cases was 0.000023 total and 0.000022 tagged. The pressure-strip native height above the ground agrees with the deposited amount times 40 µm per native paint unit. [Per-action amounts and transfers](evidence/brush-profiles/measurements.json)

## Wind above the inlet

The 420 × 260 passage uses the width-only flat for the sky, water and headland masses. Firm sparse separates the golden stems on the near bank. In the same-seed default alternative, those stems fall into wider, thin ribbons and are harder to separate at native size. Compliant dense was selected for the pale reflected light across the inlet. The change is subtler there. The reflection stays thin, and its width and lower ridge count read more clearly in the matched panel. The paired paintings use the same loads, gestures and brush names.

![Wind above the inlet, with selected profiles](evidence/brush-profiles/headland.png)

[Block-in](evidence/brush-profiles/headland-block-in.png) · [Same gestures with width-only flats](evidence/brush-profiles/headland-default.png) · [Raking light with profiles](evidence/brush-profiles/headland-relief.png) · [Raking light with width-only flats](evidence/brush-profiles/headland-default-relief.png) · [Passage ledgers](evidence/brush-profiles/headland-ledger.json)

## Reproduction and acceptance

The implementation starts at main `0e5252cf3bade37b58910f03823953a48f0dafdd`. The plates and native passage capture use engine `44ab05a2e9bfba3b793f45a587daa19d038888c229f0ac2943fb34c1b6f251ce` and kernel `270d1406388fdc17` on Linux. The optional profile map stays omitted for old studies so their revision roots and exact width-only mechanics survive. The compatibility command runs the actual old engine to create both journals and checkpoints. On the same host, current replay preserved the chain head, RGB, height, amount, tracer, hair state and material stats exactly for the 8-revision brush study and the 51-revision knife, pad and brush study. The older binary checkpoints were discarded and the journals replayed from verified history. The new profile tests verify that same-build checkpoints restore the profiled hair inventory and that saved study and journal yield identical paired native fields. [Compatibility hashes and stats](evidence/brush-profiles/compatibility.json)

The brush profile, knife, pad and relief capture tests passed. A journal using both new flats with knife and pad also replayed and restored from checkpoint. The strict reference suite completed on Linux x86-64 with exact same-host archived comparisons for all three baseline scenes. Its stored wet-crossing PNG differed by one channel level at seven pixels, with the same differences from the archived solver on this host. The strict command returned 1. [Earlier Linux comparison](Tool-development.md#first-milestone-integration-review)

Profile journals require a matching engine identity. The saved study and native capture retain the versioned recipe and the fields for reuse.

From the repository root, the focused test requires standard-library Python and the native C++17 compiler. Plate generation also uses Pillow.

```sh
python3 -S tests/test_brush_profiles.py
python3 bench/brush_profiles.py work/profiles
python3 bench/brush_profile_passage.py work/profiles
python3 paint.py relief-replay capture work/profiles/headland.json work/profiles/native --after 18 --every-ms 110
python3 paint.py relief-replay still work/profiles/native work/profiles/still.png --cpu
python3 paint.py relief-replay render work/profiles/native work/profiles/replay.mp4 --cpu
```

The cloud run preserved the [native manifest](https://github.com/HenryBranchAdams/bristle-paint/blob/646a011/outputs/paint-physics/evidence/brush-profiles/headland-native/manifest.json) and [lossless native fields](https://github.com/HenryBranchAdams/bristle-paint/blob/646a011/outputs/paint-physics/evidence/brush-profiles/headland-native/fields.bin), with 40 samples through revision 46. The PNG relief plates use the native raking-light view. The [4.47-second FFrames replay](evidence/brush-profiles/headland-replay.mp4) plays the same paired states. Regenerate the capture from the saved study with the commands above.

To create fresh old-kernel journals and compare them on the same host, use new destinations.

```sh
mkdir -p work/profile-base
git archive 0e5252cf3bade37b58910f03823953a48f0dafdd engine | tar -x -C work/profile-base
python3 bench/brush_profile_compatibility.py baseline work/profile-legacy work/profile-base/engine
python3 bench/brush_profile_compatibility.py verify work/profile-legacy "$PWD/engine"
```

Integration overlap is limited to profile registration and saved configuration in `engine/engine.py`, journal admission in `engine/paint.py`, and flat construction and contact in `engine/src/bristle.cpp`. Knife and pad contact and the disk checkpoint layout follow the existing implementation.
