# Lemon in Blue

I painted this 30 × 15 mm lemon from imagination in a blank standard journal. It took 74 strokes with the 3 mm flat. I laid in the blue cloth, blocked the lemon in ochre, then looked at the painting before placing the yellow planes. The first yellow made a flat cap and the shadow had a square end. I turned the brush to round the fruit, worked cool color back into the shadow, and wiped the flat before charging its central bristles for the glint. [Full-size still](painting.png) · [All 154 journal actions](gestures.jsonl)

![Lemon on a blue cloth, painted with the studio flat](painting.png)

**The surface has body.** In a 52 × 26 cell patch on the lit rind starting at (211, 105), the median paint thickness is 146 µm. A 48 × 26 patch on the cloth at (52, 55) measures 34 µm. Rotating the lamp 180° at 32° elevation changes displayed luminance by 16 levels RMS on the rind and 4 on the cloth, on an 8-bit scale. Both views use the same native surface at 50 µm sampling. At the leaf tip and in the shadow, I could still see separate blunt landings that I had intended to join. [Same rind under opposite lights](rind-under-two-lights.jpg)

## What happens when the brush lifts

The default cotton has its narrow high points reduced before priming. Pressure and paint exchange follow the tip at one material cell per step. As the wet contact shrinks, each tip can leave some of its working paint where it last touched. The amount is bounded by its tip and coat inventories, the size of the bead, how long the site was in reach, and the mobile oil at that site. On a vertical press and lift, the previous brush delivered zero volume by this route. With a 0.90 charge and 0.30 exterior coating, the new brush delivered 158.3 native volume units at 50 µm and 158.9 at 25 µm. This measures model behavior. The split fraction still needs a weighed physical dab. [Ground and pressure controls](../../outputs/paint-physics/Prepared-ground-audit.md#a-quieter-ground-and-a-moving-brush)

Four filmed strokes by Nic Thurman test the change independently of my painting. The comparisons hold the revised ground, color, charge, light and gesture fixed. They use the projected shaft turn in the footage and the same estimated pressure envelope. The table shows mean absolute error in paint contrast in the final third of each registered path, with one unit equal to the sampled paint-to-ground color difference. It includes the unpainted sites in that window.

| Filmed stroke | Previous lift | New default |
| --- | ---: | ---: |
| 1 | 0.092 | 0.115 |
| 2 | 0.362 | 0.335 |
| 3 | 0.164 | 0.192 |
| 4 | 0.399 | 0.349 |

Strokes 2 and 4 gain body toward the end. Strokes 1 and 3 carry too much paint into their sparse tails. On stroke 4, fine grooves persist across the three photographed sections with a correlation of 0.46. Both simulations are around 0.67. Pushing neighboring wet hairs into stronger groups in a separate trial raised it to 0.88, moving farther from the film. The footage records projected motion and color. It gives no normal force, axial rotation or wet height. [Four matched pictures](../../outputs/paint-physics/evidence/studio-oil/four-lifts.jpg) · [Per-stroke measurements](../../outputs/paint-physics/evidence/studio-oil/four-lifts.json) · [Source footage and registration](../../outputs/paint-physics/Flick-registration.md)

**Keep the canvas and lighting fixed for the next brush change.** Follow the last patch actually wetted by each group through the turn. A loaded group should be able to leave a substantial lip while a neighboring group separates into fine tracks. Judge that change on both the full and sparse filmed ends, then on the next two prints from the same charge. A photograph from the side synchronized with the overhead view would resolve when the bristles actually leave the surface.

## Replay and relight

For the original still and filmed comparison, run these commands from the root of the archived studio revision. The capture saves native color and height while the paint is still in memory. Here that took 0.09 s. A separate cold replay produced byte-identical fields and manifest. [Original studio and runner at bc0222a](https://github.com/HenryBranchAdams/bristle-paint/tree/bc0222abe3ba898b8edca0bc9f272105f3be7a10)

```sh
mkdir -p work
(cat paintings/lemon-in-blue/gestures.jsonl
 echo '{"op":"capture-relief","output":"work/lemon-surface"}') | python3 paint.py serve work/lemon.sqlite --context
python3 paint.py relief-replay still work/lemon-surface work/lemon.png --cpu --long-edge 2400 --light 218 32 --output-profile srgb-still-v1
python3 bench/oil_lift.py work/filmed-lifts
```
