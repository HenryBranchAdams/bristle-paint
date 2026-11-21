# Where the first stroke goes on a wet return

A loaded flat that crossed its own fresh stroke returned some paint immediately, carried some off the stroke and released some on each of two clean prints. Emptying the brush just before the return increased how much of the first stroke it carried off, yet halved the amount it printed. This is a result from the headless simulator with assumed wet densities. A matching physical sequence would tell us whether the difference in release is believable.

![Matched loaded pulls, lightly loaded pulls, and wet returns on smooth and prepared panels. Each mark has the same crop enlarged by nearest-neighbor sampling.](evidence/wet-return-carry/Support-comparison.png)

## What the surface changes

The paired simulations use the same 3 mm flat, two paints, charge, seed, stroke timing, pressure and lighting. The smooth control has zero relief. The rigid prepared proxy combines reconstructed cotton geometry with assumed primer fill and fine tooth. The setup has no oil uptake or support deflection. The brush loads adjacent halves of the ferrule with 20% and 80% blue by volume. It travels 11.2 mm, lifts, returns over its trail and prints twice without reloading. The stepped offsets are −0.2, 0 and +0.2 mm. Each pair starts on a fresh panel. Resting flow is disabled in all runs so aging the first stroke preserves its relief.

The table uses a fixed 8.4 × 2.6 mm window through the body. Surface relief is the difference between the 90th and 10th percentiles of the **top of the paint**. Median thickness measures paint above the local ground. Brush mass includes everything still on the flat. The return is offset by +0.2 mm.

| Pass | Median wet thickness, smooth / prepared | Surface relief, smooth / prepared | Remaining brush mass, smooth / prepared |
| --- | ---: | ---: | ---: |
| Light first pass | 3.8 / 4.2 µm | 11.7 / 44.5 µm | 0.867 / 0.866 mg |
| Loaded first pass | 18.2 / 18.1 µm | 18.8 / 44.0 µm | 4.150 / 4.159 mg |
| Loaded wet return | 20.7 / 20.5 µm | 15.0 / 44.4 µm | 4.057 / 4.063 mg |

All three body windows contained paint in every cell on both panels. On the prepared ground, the loaded return increased the area containing any paint from 51.1 to 60.9 mm² in the 13.5 × 5.75 mm stroke window. That footprint includes extremely faint films. Native details show regular dots and ribbons on both grounds, especially through the lighter passage. Primer relief alone cannot explain their repetition. Diffuse contrast against two backings and changes under raking light provide separate checks on transmission and relief. [Backing contrast and native hiding maps](Brush-hiding.md) · [Measured relief and lighting controls](Surface-light.md)

## Where recovered paint goes

The observer labels only material already on the canvas after the first pull. The brush can carry both original colors at that moment. It returns to the mark using exactly the saved gesture. Each entry below is milligrams originating in the first stroke on the prepared proxy, at +0.2 mm. The first stroke left 0.8354 mg. Both later prints start on clean surface.

| Brush on return | Picked up | Put back during return | Carried away | First print | Second print | Final wipe |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Same loaded brush | 0.657 | 0.394 | 0.263 | 0.120 | 0.060 | 0.084 |
| Wiped before return | 0.631 | 0.229 | 0.403 | 0.062 | 0.026 | 0.314 |
| Same loaded brush, set first stroke | 0 | 0 | 0 | 0 | 0 | 0 |

The wiped brush acquired slightly less paint gross. It put much less back during the return and retained most of what it carried through two further strokes. Of its 0.403 mg of recovered paint, 0.396 mg rode on the modeled exterior coat immediately after return. The loaded flat held 0.168 mg on the exterior and 0.091 mg between hairs. These stores identify where to investigate release. The comparison varies the whole entering brush inventory, so it cannot assign causality to one store.

![Three lateral return paths and the two subsequent clean prints at the original material sampling. Labels give only paint recovered from the first stroke.](evidence/wet-return-carry/Three-landings.png)

Dividing the first stroke about its horizontal centerline and the first print at its middle row shows where the recovered material landed. With a centered return, 3.1% of that paint printed on the opposite side. With offsets of −0.2 and +0.2 mm the fractions were 8.1% and 4.2%. The slightly angled print and asymmetric ferrule charge make these percentages specific to the saved paths. Refining the prepared material grid from 50 to 25 µm changed the loaded, +0.2 mm first print from 0.1197 to 0.1189 mg. This is a check on total transfer. Native track spacing and side-to-side exchange require their own comparisons.

## Does fresh paint inside the brush change what the exterior leaves?

Starting from the same wiped return, add a weighed amount of fresh paint inside the brush immediately before the first print. Both colors, the original recovered paint in every store, path, pressure and receiving surface stay fixed. Each dose uses a fresh replay of the same pickup. The headless top-up adds no elapsed time or mechanical motion. The measured outcome below is **old first-stroke paint** delivered to the two clean prints combined.

| Fresh internal dose | Placed in belly, prepared | Placed at tips, prepared |
| --- | ---: | ---: |
| 0 mg | 0.0887 mg | 0.0887 mg |
| 0.10 mg | 0.0707 mg | 0.0561 mg |
| 0.25 mg | 0.0507 mg | 0.0718 mg |
| 0.50 mg | 0.0515 mg | 0.1242 mg |
| 1.00 mg | 0.1166 mg | 0.1829 mg |

The dependence on internal loading is nonmonotonic on both grounds. Adding 1 mg at the tips more than doubled the amount of recovered paint printed. Adding 0.10 mg at the tips reduced it. At equal 1 mg doses, the first print received 0.1383 mg from the tip-loaded brush and 0.0634 mg from the belly-loaded brush. Changing internal charge can therefore change how an identical recovered exterior coat prints in the simulator. Pressure and footprint observations during the next landing can separate the effect of hair clustering from redistribution between the exterior and the interhair pockets. [Both grounds, individual prints and the final wipe](evidence/wet-return-carry/internal-load.json)

## Replay and inspect

The study builder uses NumPy and Pillow. From the repository root, reproduce the panels and export the loaded, +0.2 mm study with its surface embedded.

```sh
python3 bench/wet_return_carry.py --export wet-return.json
python3 paint.py carry wet-return.json --after 3 --receiver 270 0 330 300
```

A journal accepts the same read-only action, for example `{"op":"carry","after":3,"at":6,"source":[0,0,270,56],"receiver":[270,0,330,300]}`. Rectangles use native pixels in x, y, width, height order. The observer marks the canvas at the end of the specified revision. Future loads remain distinguishable even with identical pigment colors. It reports source material in every brush store, on the canvas, in the optional receiver, lost to wipes, and gross exchange per stroke. A receiver crop is part of the canvas total. The ledger combines two private replays to recover the original tagged-pigment fraction of the marked volume. Physical volume requires a length and depth scale. Mass also requires the two configured wet densities, assumed here to be 1.1 and 1.6 mg/mm³. [All 17 conditions, surface readings and spatial transfers](evidence/wet-return-carry/comparison.json)

The strict regression passed on the recorded host. The loaded pull, dry tail and wet crossing matched all archived pixels. Independent summed material maps, two disjoint source regions, forked journal observations, a partially set coat and a subsequent weighed reload exercised the origin measurement. [Build and regression receipt](evidence/wet-return-carry/verification.json)

**Next comparison.** Match the incoming brush state on a smooth sealed coupon and a documented piece of primed canvas. Record the exposed primer profile, make the first pass, and measure the wet relief before return. Compare loaded and wiped returns on repeated fresh sites. Register the footprints, weigh both receiver prints and the final wipe, and distinguish undercoat pigment with a separately characterized tracer or color pair. Weighing alone cannot resolve paint origin on a brush already holding the same colors. Compare the pressure footprint and record both print masses across several internal loads. The simulated minimum at an intermediate charge gives this physical comparison a discriminating prediction.
