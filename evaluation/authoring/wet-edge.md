# Thin color over a wet edge

Use a **separate** brush for a veil that should keep its hue when crossing
fresh dark oil. Keep the normal brush for passages that should pick up and
redeposit underlying paint. In a saved studio setup, the controlled pair is:

```json
{
  "brushes": {"veil": 46, "veil-clean": 46},
  "brush_heads": {"veil": "filbert-v1", "veil-clean": "filbert-v1"},
  "brush_profiles": {"veil": "compliant-dense-v1", "veil-clean": "compliant-dense-v1"},
  "brush_tint": {"veil-clean": "pressure-release-v1"}
}
```

Start with a 0.43 load and test a sustained 0.65 contact that falls to 0.42
late in the stroke and 0.05 at lift. These are this specimen’s values, not
a universal preset. The tinted brush can sample the underlying color as it
releases pressure. It does not physically pick up donor paint; it is not a
replacement for ordinary wet-in-wet mixing, scraping or blending.

## Reproduce

```sh
python3 evaluation/authoring/wet_edge.py --output work/wet-edge/sweep
make check-wet-edge
```

The sweep compares lower pressure, more charge, tip-heavy loading and
pressure-release tint. The curved case uses different geometry and a different
crop, with the selected recipe and its untreated counterpart. Both controls
use the same native oil studio, paper, tracked charcoal donor, path, teal
charge and pressure. The no-donor swatch checks that the recipe does not
combine a different clean-ground footprint with the treatment. PNGs are
native pigment views, with no relief lighting. Measurements include paint
amount, tracer before and after in the downstream window, and reported
physical pickup. Teal chroma is median pixel G minus R on a localized
overlap crop, not a perceptual color metric.

| Specimen | Teal chroma, ordinary → clean | Physical pickup, ordinary → clean |
| --- | ---: | ---: |
| Straight crossing | 13 → 33 | 427.18 → 0 |
| Curved crossing | 25 → 40 | 139.45 → 0 |

A small amount of donor can still move on the canvas without traveling in
the brush. The regression therefore checks new downstream tracer separately.
The crossing becomes brighter and can leave more paint over the bed. The
result addresses muddy crossings on these two swatches, not finish, pigment
chemistry, all pressure profiles, or realism of a full painting. No preset
defaults, renderer, engine or saved-journal behavior changes.
