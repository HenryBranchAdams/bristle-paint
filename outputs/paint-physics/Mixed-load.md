# Where the flat carries its two colors

A single load can now hold two named colors in a specified proportion. Changing their placement across the flat made neighboring ribbons of color. Changing their placement between the belly and tips changed the sequence of colors delivered by one brush. This gives the artist two different controls over a mark that can look equally streaky at first glance.

![Five matched flicks, body detail and two prints](evidence/mixed-load/Same-paint.png)

Each column starts with 2.660 mm³ of paint, half of each paint by volume, spread over the same 23 modeled hairs. Each makes the same registered fourth flick and two strokes on clean ground. The sheet shows the finite-layer renderer at whole-stroke size, a 2× nearest-neighbor body detail and the two prints at native sampling. One paint is lapis. The other is a red lake already tinted with titanium white. Their optical coefficients come from dried oil paintouts. A native unit of depth represents 40 µm and 0.2 nominal drawdowns in this study. Wet densities of 1.25 mg/mm³ are assumed for both paints. The artist’s filmed pink stroke supplies the projected gesture and analysis window. Its paint formulation, load, contact force and prepared surface were unmeasured. [Filmed path and registration](Pressed-flank.md) · [Paintout data, fit and limits](Flick-optics.md)

| Placement of lapis | Lapis in the analyzed body, 10th–90th percentile | Lapis in the flick | Lapis in print 1 | Lapis in print 2 |
| --- | ---: | ---: | ---: | ---: |
| Even throughout | 50–50% | 50% | 50% | 50% |
| Alternating bands across the flat | 12–79% | 50% | 51% | 51% |
| Reverse the bands | 21–88% | 50% | 49% | 49% |
| More at tips and exterior | 85–85% | 85% | 80% | 75% |
| More in belly | 15–15% | 15% | 20% | 25% |

The last three columns are fractions of the net volume delivered during each complete stroke. All five placements produced identical deposited-height maps and per-hair paint volumes after each stroke. The 390-pixel body window spanned 14.2–25.5 µm at the 10th–90th percentiles. The two-color bands increased local brightness-gradient RMS from 0.93 to 3.86 display levels per pixel. The fraction of that energy perpendicular to the dominant gradient fell from 1.17% to 0.28%. Pigment placement makes the ribbons stronger and more parallel here. Disordered fine tracks in the real stroke still need another explanation. [Per-stroke inventories, color fractions, texture and hashes](evidence/mixed-load/comparison.json)

## What changed when the support changed

![The same lift on smooth and prepared ground, with loaded, light, fresh and set passages](evidence/mixed-load/Supports.png)

The same 2.5 mm flat made four matched pulls on each support. The two overpainting controls used the loaded brush over a lapis stripe. The reference was a uniform rigid plane. The prepared proxy used 50 µm samples of cotton-derived height with assumed primer fill and fine tooth. The brush, load, path, pressure, rotation and optical calibration were paired. A 780 s wait let the set stripe lose workability. Rest leveling was disabled for all eight arms to hold the starting wet and set stripe heights equal on each support to within 0.000002 µm. The two small views light the same native samples diffusely and from the side. The side light is diagnostic. [Prepared support provenance](Prepared-canvas.md) · [Complete ledgers, dimensions and lamp settings](evidence/mixed-load/grounds.json)

The window covers the same 22 × 12 samples inside the crossing. Final relief is the 5th–95th percentile span of absolute top height. Backing contrast is the fraction of diffuse black-to-white luminance difference retained through the ordered layers. It is calculated on the frozen material stack, independently of surface lighting.

| Ground and passage | Mean paint thickness, µm | Final relief, µm | Backing contrast retained | Paint left on brush, mg |
| --- | ---: | ---: | ---: | ---: |
| Smooth, loaded | 20.9 | 24.5 | 65% | 3.026 |
| Prepared, loaded | 20.5 | 50.3 | 66% | 3.028 |
| Smooth, light | 4.2 | 9.2 | 92% | 0.683 |
| Prepared, light | 3.8 | 49.6 | 93% | 0.683 |
| Smooth, wet stripe | 22.0 | 18.9 | 63% | 3.159 |
| Prepared, wet stripe | 21.9 | 49.7 | 63% | 3.159 |
| Smooth, set stripe | 39.4 | 32.2 | 43% | 3.021 |
| Prepared, set stripe | 38.7 | 51.7 | 43% | 3.023 |

The loaded and light brushes started with 3.325 and 0.773 modeled mg. Every window contained a continuous film after movement, even though direct deposits from the light brush reached only 96.6% of its sites. A substantial relief difference survived between the two supports at comparable deposited thickness. Changing the starting support alone barely changed this pair’s diffuse backing contrast. The light charge on the prepared proxy exposes the backing optically through a continuous thin film.

A second replay tagged only paint originating in the stripe. It reproduced the material-height maps and retained brush mass. That distinguishes blue picked up from the ground from the blue already on the brush. The loaded flat left the fresh stripe carrying 0.092 mg of stripe-origin blue on prepared ground and 0.093 mg on smooth ground. The following prepared-ground prints received 0.050 and 0.022 mg of that blue. The set controls supplied zero at this precision. The brush already carried blue in all four cases. These are numerical transfers under specified simulated conditions.

## Physical comparison to make next

Use one documented primed panel and a sealed smooth coupon, a weighed two-color charge, a side view of the flat and diffuse and opposing raking exposures. Register the bare and wet heights at the same sites. A separate known-thickness black/white drawdown of the actual mixture would distinguish an optically weak film from insufficient deposit. Record the first pull and two clean releases after crossing fresh or set paint. A contrasting stripe pigment or an independently identifiable tracer would let the physical releases distinguish acquired color from the starting mixture. Repeat on fresh locations with the settings fixed. Keep uptake and deflection as follow-ups if a repeatable residual tracks time or mounting. [Working-surface roadmap](Roadmap.md#the-prepared-canvas-is-part-of-the-contact-model)

## Replay

From the repository root, the study builder uses NumPy, Pillow and the registered gesture already in the repository. The JSON it exports contains the brush, surface and all eleven actions. The headless renderer uses Python and the bundled C++ kernel.

```sh
python3 bench/flick_mixed_load.py --export tip-rich.json
python3 paint.py render tip-rich.json tip-rich.png --film-palette outputs/paint-physics/evidence/flick-optics/lapis-and-lake.json
python3 bench/mixed_support.py
```

To regenerate the five-placement sheet and the original analysis mask, supply the registered documentary video as the positional argument to the first command. The builder verifies the video digest. The recommended single-paint setup remains available through `paint.py serve painting.sqlite --oil`. The new load option works in a journal, after a fork, and with a matching finite-layer palette. A weighed dose uses the two paints’ wet densities in proportion to their volumes.

The strict regression also exercises both pure endpoints, premixing versus two matching top-ups, a weighed mixture with unequal densities, an invalid palette pair and a fork after loading. It reran the unmoved two-color aging control and the archived loaded pull, dry tail and wet crossing. On this host the three archived images matched at every decoded pixel.
