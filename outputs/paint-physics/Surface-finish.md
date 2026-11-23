# Surface finish on frozen paint

Keep the released constant material. A depth-dependent clearcoat can quiet exposed support in a coupon. Its contribution was smaller on two paintings, where broader reflections followed the prepared ridges and competed with the painted shapes. The age-weighted mobile inventory also changed the reflection, but this inventory includes paint below the exposed coat. An optical observation of the selected surface is needed before using that ratio for gloss.

![Matched finish comparison in the tool coupon, Cutbank at Dusk, and The Last Light on the Sound](evidence/surface-finish/finish.jpg)

## What changed in each comparison

The input is an existing visual-corpus receipt, with RGB and float32 height from the same saved revision. The registered measurement supplies ground height in µm, positive paint amount, and the age-weighted mobile amount in the same engine depth units. The prototype subtracts ground from free-surface height at occupied sites and uses a smooth transition over 0–40 µm. It keeps the native color and displacement in the same viewer, with identical camera and lights within each pair. The parameter values are heuristic. The [receipt](evidence/surface-finish/receipt.json) records the exact settings, source hashes, and outputs.

| Control | Change | What it isolates |
| --- | --- | --- |
| Constant | Released roughness 0.73 and clearcoat 0.10 | Native color and displacement under the released material |
| Depth | Roughness moves from 0.87 to 0.64 and clearcoat from 0.018 to 0.12 as thickness increases | A heuristic contrast between the exposed support and a loaded body |
| Bulk mobile | Adds at most −0.04 roughness and +0.04 clearcoat to the depth mapping, weighted by the mobile share of bulk paint | Increment from the inventory ratio |
| Uniform softcoat | Same released scalar material, with 0.22 clearcoat roughness | Broader reflection with zero spatial material input |
| Depth-gated softcoat | Same 0.22 clearcoat roughness and nominal 0.73 body roughness, with clearcoat running from 0.018 to 0.10 | Additional suppression on the bare and thin sites under the broader reflector |

The 100 µm tool coupon has 21,804 bare sites, 960 occupied sites at or below 5 µm, 506 sites at or above 30 µm, and 413 sites that lost more than 0.5 µm from the prior knife state to the pad state. These groups can overlap. The raking detail, neutral, and near-reflection views use the same coupon revision throughout. Both paintings have continuous coverage inside the saved frame. That makes them a useful check on what the coupon can establish about exposed support.

Near a reflected key, the uniform softcoat changed the mean RGB channel by 2.37 codes in the coupon, 3.89 in *Cutbank at Dusk*, and 2.88 in *The Last Light on the Sound*. Depth-gating that softcoat added 1.37, 0.74, and 0.18 codes respectively. The coupon's diffuse bare patch loses much of its apparent glare while the knife ridge stays legible. On both paintings the wider reflections still trace the quiet ridge pattern. The added mobile ratio shifts the held-out painting more than it shifts the tool coupon. That dependence on bulk inventory supplies no test of exposed-coat gloss. Under the lower raking key the mean changes were below 0.32 RGB codes in each tested close-up. The neutral controls matched pixel for pixel.

## Format and costs

This is an offline browser study. The extra map has registered RGBA8 texels with one clearcoat and one roughness channel and uses the existing native UVs. The harness checks the map and revision hashes and tests that the source RGB, height, digest and revision survive the view. It rejects replacement or incremental updates in finish-study mode. The application viewer and BRSL v1 reader use the released constant material. V1 snapshots, patches and native replay bytes keep their current meanings.

The raw map adds four bytes per native site before mip levels. It used 720,000 bytes on either 600 × 300 painting and 96,000 on the coupon. The browser reported one additional texture and one shader program. Warm synchronized calls fell near the timer resolution on SwiftShader. This experiment establishes texture cost and resource counts. Throughput under continuous map upload and capture transport would need a separate measurement if a field is introduced.

The pinned FFrames material API can sample a metallic-roughness map and takes clearcoat and clearcoat roughness as uniform scalars. Its paint adapter has no equivalent per-site clearcoat map. A future optical comparison should first separate gloss on the exposed paint coat from ground pattern and film thickness, using registered polarized and unpolarized views of bare, thin, loaded, and reworked oil. If a spatial term adds a useful effect on a held painting, evaluate one narrow derived finish channel and same-revision live/replay publication. Independent visual review is pending.

## Reproduce

With the visual evaluator's usual Chrome, Python and viewer dependencies:

```sh
python evaluation/evaluate.py run work/finish-native visual-corpus
python evaluation/surface_finish.py work/finish-native work/finish-study
```

The output saves the matched views, texture inputs, native provenance, and decoded differences. Source hashing and neutral comparisons are checked during the run. [Visual evaluation](../../evaluation/VISUAL.md)
