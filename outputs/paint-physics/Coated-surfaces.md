# Paint transfer across the working surface

The current grain rule uses the height of the free surface above the working datum. On a smooth coupon, moving the brush and ground together by 125 µm while holding clearance and support states fixed changed the light deposit from 10.05 to 19.03 units. The fraction of contact a grain accepts should depend on the surface and paint it presents. A smooth surface at a different height should give the same grain response. Compensating the height origin in that term restored the original deposits and all decoded pixels in the light, firmer and loaded controls. Pressure displacement and resting flow were off for this test. [Height-origin controls and ledgers](evidence/painted-surfaces/origin.json)

## Match the brush position to the coating

The .36 retained edge wipe and the same 3 mm turning flat cross bare primer, 6 µm films in both wet and set states, and a nominal 80 µm of set paint. The first built-up coat conforms to the ground. The other fills to a plane with the same mean paint volume, leaving the highest crests exposed. The benchmark raises the simulated brush with the added mean height and keeps its path, pressure command, charge and timing fixed. Local relief and the wet or firm interface still affect overlap. The next two prints land on clean lanes at their original height.

Old coat paint carries a separate pigment tag. Thickness and runs below count only newly applied paint after redistribution. The full RGB record shows both colors and the underlying film. Across the set coats, the old layer remains immobile and its material field is unchanged.

The experimental grain rule compares the current free surface at a cell with four nearby samples, spaced 0.10 mm away at the usual material pitch. Symmetric sampling removes a common level or a local planar tilt in the interior. The measured height continues to determine contact, and the existing wet-film term still controls acceptance on mobile paint. The 180 µm scale for relative relief is an experimental response setting.

| Prepared ground | New paint in late band, standard → relative | Median new-paint run ≥5 µm, standard → relative |
| --- | ---: | ---: |
| Bare primer | 5.06 → 4.95 µm | 2.08 → 1.73 widths |
| Thin and wet | 4.56 → 4.45 µm | 2.30 → 1.70 widths |
| Thin and set | 5.16 → 4.95 µm | 1.98 → 1.73 widths |
| Built up and conforming | 5.49 → 4.95 µm | 2.20 → 1.73 widths |
| Built up and leveled in the valleys | 5.51 → 5.10 µm | 2.73 → 2.23 widths |

The stock brush left about 14 more paint units on the thick conforming layer than on bare primer. With relative grain, the first doses were 328.34 and 328.26 units at those same two surfaces. The smooth control showed the same stock elevation effect. The prepared valley-fill surface presents a flatter geometry than the conforming layer, so even the relative rule leaves longer tracks there. The old wet film is different. The brush picks up about 317 units of tagged donor at either grain setting, and much of the visible stroke records mixed and displaced paint rather than newly released blue. [Material fields, transfer ledger and two prints](evidence/painted-surfaces/comparison.json)

![Matched bare, wet, set and built-up layers with absolute and relative grain on prepared ground](evidence/painted-surfaces/prepared.png)

## What held under finer sampling

Reading relief from a snapshot taken before contact gave nearly the same median run lengths as reading the evolving surface, within 0.03 brush widths across bare, thin set and valley-filled controls. Halving the movement step preserved the dose trend, but weakened the breakup result. On bare ground the median was 2.23 widths in both models with the smaller step. The thin wet film still dropped from 2.28 to 1.85 widths. Many runs extend beyond the late window. [Pre-contact snapshots](evidence/painted-surfaces/snapshot.json) · [Finer movement](evidence/painted-surfaces/fine.json)

On a separate four-width pull at fixed brush width, the stock rule deposited about 3.3% more on the conforming coat than on bare ground at both 50 and 25 µm. The relative rule kept the gap below 0.08% at both pitches, and the next two clean prints stayed closely matched. Both rules pushed about 17–18% less new paint at the finer pitch. The shorter pull checks dose across pitches and the 25 µm run samples the same ground map. [Material pitch comparison](evidence/painted-surfaces/grid.json)

## Loaded brush and wet crossing

On prepared ground the loaded brush still delivered 790 units with the relative rule, compared with 794 with the stock rule. Against an identical wet donor stripe, the first and second clean prints carried 20.74 and 7.51 units of tagged paint, compared with 20.70 and 7.43. Pressure displacement on the crossing was 97.04 versus 97.07 units. The dose checks support trying the local rule on accumulated paint in a representative passage. The prepared relief and coating geometry in this study are modeled, and the brush response setting remains experimental. [Loaded passes and wet crossing](evidence/painted-surfaces/controls.json) · [Smooth control](evidence/painted-surfaces/smooth.png)

Reproduce the controls with `python3 bench/tooth_origin.py` and the coated surfaces with `python3 bench/painted_surfaces.py`. Add `--frozen`, `--fine` or `--controls` to the second command for the corresponding comparisons.

On Counterweight's accumulated paint, the local rule left the loaded glints nearly identical. Delivery over three pulls from one wiped load fell 10% on the 3 mm flat and 17% on the 0.60 mm flat. Much of the additional unreleased paint remained in the belly. This variant stays experimental. [Matched passage on replayed underpaint](evidence/counterweight/README.md#local-relief-on-accumulated-paint)
