# Cutbank at Dusk

The flat establishes two cool masses for sky and water and a dark tidal shelf. The knife places the broken ochre planes on the shelf, scrapes back through a fresh warm passage, and spreads a trace of the recovered paint on the lower shelf. The clean pad drags along the water to reduce a fresh veil over an established tide line. A separate blot and two narrow brush marks rebuild the edge.

![Cutbank at Dusk at 600 by 300](evidence/cutbank-at-dusk/Cutbank-at-Dusk.png)

![Knife work at native detail under raking light](evidence/cutbank-at-dusk/knife-relief.png)

[Before the dragged wipe](evidence/cutbank-at-dusk/tide-veil.png) · [After the dragged wipe](evidence/cutbank-at-dusk/tide-lift.png) · [FFrames replay](evidence/cutbank-at-dusk/Cutbank-at-Dusk.mp4) · [Saved study](evidence/cutbank-at-dusk/Cutbank-at-Dusk.json.gz)

## What the tools did

| Gesture | Native material change |
| --- | --- |
| First loaded knife pull | Deposited 79.59 volume units over the established shelf. |
| Clean knife scrape | Picked up 20.83 units and pushed 1.20 within the canvas. |
| Recovered knife carry | Deposited 3.70 units on the next pull without a reload. |
| Pad drag | Collected 90.00 units and returned 2.56 locally. The pad held 87.44 units at lift. |
| Cleaned pad and blot | Cleaning sent the first load to disposal. The subsequent blot collected 14.23 units. |

The peak absolute ledger residual across all 51 actions was 0.00210 native volume units against 64,333 supplied. The peak tagged-paint residual at the recorded material checkpoints was 0.000083 units. The checks use the larger of 0.001 units and `1e-7` times total supplied for paint, and the larger of 0.001 units and `1e-6` times tagged paint supplied for donor. The same local build reproduced native albedo, free-surface height, amount and donor exactly from the gesture document, journal replay and restored disk checkpoint. A journal created by the actual prior brush build at `299662a` reopened with identical pixels, saved revision and material statistics.

The separate knife and pad coupons establish the working limits. The pad thins a fresh coat toward the set blue underneath. A set-only wipe preserves the RGB and height, and timed waits reduce pickup. The knife moves both fresh colors, then prints a mixed charge. At fixed position, ground, load and 0.84 pressure, increasing lean from 0 to 0.72 reduced deposited volume from 121.90 to 62.73 units. The short pressed and lifted returns both rework their own fresh paint at the standard and half movement step. The exact ridge footprint changes with the step. [Knife controls](Painting-knife.md) · [Pad controls](Canvas-wiping-pad.md)

The current blade uses a rigid clearance plane. It deposits broken ochre well where it can reach the shelf and leaves sparse skips over higher underpaint. A matched pass across a graded undercoat is the next test for a blade height that follows the surface. The pad operates on bulk wet paint, and the relation between contact pressure, saturation and uptake is qualitative.

## Reproduce

Run from the repository root on the engine build identified in the native manifest. The generator saves the 51-action study and a SQLite journal with the mapped 50 µm prepared support and the two tool configurations. The film starts after the set wait and shows 13 strokes at 136 paired native samples, including intermediate albedo and height changes during the spread, scrape and wipe. The film runs for 7.3 seconds at 1200 × 600. The stills above preserve native detail. The replay identifies engine `f97fa41deef850459615d1ddc81b4a05c9edde37d1d62b2243bc941e71b90f1e` and kernel `41f37715664d32ea`. The renderer uses height in micrometres with a fixed physical scale.

```sh
python3 paint.py build
python3 bench/knife_pad_passage.py work/cutbank
python3 paint.py relief-replay capture work/cutbank/painting.sqlite work/cutbank/native \
  --journal --after 30 --every-ms 35
python3 paint.py relief-replay render work/cutbank/native work/cutbank/Cutbank-at-Dusk.mp4 \
  --cpu --long-edge 1200 --fps 30 --speed .82 --hold 1.6 \
  --tilt 3 --tilt-to 11 --light 320 32 --light-to 300 38 --move-last 2.3
```
