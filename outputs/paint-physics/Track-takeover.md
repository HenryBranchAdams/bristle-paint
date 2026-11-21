# Turning the flat changes which hairs feed a track

The loaded flat can change which hairs supply a stroke while keeping the handle on a straight path. Vary the ferrule angle around broadside during the body. The mark narrows as the ferrule turns and opens as it returns. Leaning can also change which hairs print, and it moves a light mark sideways more strongly.

![Straight, leaning and turning twelve-width pulls on prepared ground](evidence/track-takeover/prepared-1.png)

## Hold the handle path and charge fixed

The 3 mm flat travelled 36 mm at the same speed and pressure in each arm. The test used two smooth excursions between ±0.45 lean or ±45° from its broadside angle. Both controls returned to neutral before the pressure ramp down. Each loaded or wiped brush made a long pull and two short level landings without adding paint. We recorded direct tip deposits per hair, then compared transverse sections one millimeter apart. A one-millimeter running center removes the movement of the whole band. The source overlap score measures how much of the same hair mixture supplies both sections, weighted by the smaller deposit at each site. The final thickness includes paint moved after it landed. [Prepared and smooth measurements](evidence/track-takeover/tracks-1.json) · [Smooth control](evidence/track-takeover/smooth-1.png)

| Load and gesture on prepared ground | Lateral center range | Direct source overlap after centering | Deposit, native volume units |
| --- | ---: | ---: | ---: |
| Loaded straight | 0.09 mm | 0.927 | 787.4 |
| Loaded with changing lean | 0.49 mm | 0.769 | 778.7 |
| Loaded with alternating angle | 0.15 mm | 0.790 | 793.6 |
| Edge wipe straight | 0.17 mm | 0.808 | 134.4 |
| Edge wipe with alternating angle | 0.31 mm | 0.774 | 137.3 |

On the loaded pull, turning reduced the late color-pattern correlation from 0.885 to 0.640 at one-third of a brush width. The two photographed real oil marks were lower at 0.40 and 0.42. The edge-wipe comparison changed from 0.878 to 0.816 and still had strong color on only about 3% of the late sample. The light even wipe stayed pale. Turning supplies visibly different tracks when the brush has enough paint. The photos show a wider range of breakup through depletion, with unknown handle paths, forces and paint stocks. [Common-scale color measurements](evidence/track-takeover/color-tracks.json) · [Photographed oil and sampling method](Contact-delivery.md#compare-an-independent-oil-sheet)

Adding redundant authoring poses reproduced all 54 stroke images and transfer measurements. Halving both internal movement steps held the loaded source comparison at 0.928 straight and 0.792 turning. The accumulated pressure-displacement total changed from 163 to 270 units on the straight pull and from 208 to 299 on the turning pull under the same refinement. The source handoff is stable on this material grid. Quantitative pressure transport remains sampling-sensitive. [Redundant-pose check](evidence/track-takeover/tracks-4.json) · [Half-step check](evidence/track-takeover/tracks-fine.json)

## The end of the stroke and the next landings

On the same wet-stripe prefix, turning the red brush through the crossing put 21.08 and 7.62 units of tagged blue on its two clean prints. The straight control gave 20.70 and 7.43. Turning the opposite way gave 21.52 and 8.03. The same turn during a separate rounded lift shifted the outline while moving-film release changed from 23.85 to 22.62 or 22.47 units, depending on direction. The lift and crossing hold pressure and translation fixed. The angle excursion changes the footprint and the resulting paint exchange. [Pigment ledger and release timing](evidence/track-takeover/wet-and-lift.json)

![Wet crossing and rounded lift with opposite angle changes](evidence/track-takeover/Wet-and-lift.png)

## Test attraction between moving tips

Some touching hairs pass close to others that are farther away in ferrule order. In a temporary build we kept the paint exchange rules and added an attraction between nearby coated tips. One arm linked adjacent roots. The other allowed a pair to link and separate based on its apparent tip distance. A three-tip control verified attachment, hysteresis, replacement by a new pair and zero net lateral pull. The radii and gaps here are effective footprint measurements and do not establish the actual separation of fibers in oil. Across prepared and smooth ground the tested attraction barely changed the body. It tended to make the loaded tracks more persistent. The shipping flat keeps its existing mechanics. [Three-tip control and full brush replays](evidence/tip-menisci/comparison.json)

## Carry more paint into the end of a long pull

The speed control keeps the path, pressure by position, entry, lift and total time fixed. It redistributes time through the middle of the stroke. On the prepared edge wipe, the same late segment took 72 ms in the slow-first pull, 174 ms at constant speed, and 276 ms in the fast-first pull. The three deposits in that segment were 8.80, 9.64 and 10.23 native units. The corresponding 95th-percentile heights were 3.26, 3.69 and 3.89 µm. Compared with constant speed, the fast-first pull deposited almost exactly the same total and its next two landings also matched closely. A longer late contact helped this firmer edge wipe. On the very light wipe, the same late segment held about 2.0 units at all three speeds. The test changes time and the actual contact history together. A held-contact and a travel-time control would help distinguish brush replenishment from release during the moving contact. [Segment times, bristle inventory and two landings](evidence/speed-delivery/comparison.json) · [Prepared-ground replays](evidence/speed-delivery/prepared.png)

## Replay

The example holds a charge through all three marks. It exports an ordinary study whose only angle edit is in the first body.

```sh
python3 bench/track_takeover.py --export-example turn-and-two-landings.json
python3 paint.py render turn-and-two-landings.json turn-and-two-landings.png
```

Run `python3 bench/track_takeover.py` for the prepared and smooth controls. Pass `--subdivide 4` to verify redundant authoring poses and `--fine-movement` to halve the internal step. Pass `--color` or `--wet-and-lift` to generate the respective receipts. Run `python3 bench/tip_menisci.py` after creating the straight-pull baseline to test attraction.

Run `python3 bench/speed_delivery.py` for the matched-duration speed comparison.
