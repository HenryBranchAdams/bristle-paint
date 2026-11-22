# Base paint release on the local surface

New oil journals save `canvas.ground_map.surface_response: "local_relief"`. Flank transfer, the moving film on lift, paint left by a pinned foot, and film between bristles now read relief around the receiving spot. The same local term accounts for paint that was already there. Tuft drag uses a wider, signed average of height. The working datum still sets the brush's actual clearance to the surface.

## Move the height reference with the brush

The earlier trial found that moving the ground and brush together changed flank delivery by −31% at −125 µm and +37% at +125 µm. The saved local rule held the same native contact states at all 32 tested translations of ±125 and ±500 µm. With pressure displacement active, the largest paint-depth difference was 0.00015 µm and the crossing images decoded identically. The exchange-only test changed at most one 8-bit RGB code in one pixel. This verifies behavior under a change of coordinates. The rough surface in the test is the prepared proxy. [Current translation results](evidence/local-surface-response/translation.json) · [Original diagnosis](evidence/release-origin/README.md)

## Loaded, light and overpainted marks

The two supports use the same brush, starting paint, path, pressure and light. The prepared coupon uses the reconstructed cotton and modeled primer. In the matched body windows every site held some paint. The lifts still included real gaps and a larger area of positive films thinner than 1 µm. Backing visibility comes from replaying the same material over two different backings. The 5th–95th percentile free-surface span includes the ground and any paint on it. [Matched coupon records](evidence/local-surface-response/coats.json)

| New rule, prepared ground | Mean paint body, µm | Body backing contrast remaining | Body free-surface span, µm | Bare sites in lift window |
| --- | ---: | ---: | ---: | ---: |
| Loaded | 19.09 | 11.2% | 58.25 | 0.7% |
| Light | 5.44 | 43.3% | 57.12 | 8.6% |
| Over wet paint | 28.18 | 0.5% | 59.46 | 0% |
| Over set paint | 39.49 | 0.2% | 71.39 | 0.7% |

The same loaded gesture on smooth ground left 19.23 µm of mean paint and 24.00 µm of free-surface span. On both supports the loaded dose changed by at most 0.53% compared with the previous oil-fast. The rule kept pickup on the wet coat and zero pickup on the set coat. [Whole marks on both supports](evidence/local-surface-response/Coats.png)

## Crossing, later prints and a whole painting

On the prepared proxy at 50 µm, making the donor stripe and then crossing it with the new setup changed blue pickup from 73.38 to 72.88 native units. The next two prints changed from 20.66 and 7.42 to 20.51 and 7.37. Pickup and both printed blue volumes stayed within 1% on both supports, including half movement steps and a 25 µm material grid. Total pressure displacement stayed within 0.06%. The extent of the thicker color stayed nearly identical. Some individual pixels near the crossing had larger color changes. On the prepared 25 µm replay, 1,068 of 720,000 pixels changed by at least five RGB codes. [Brush, paint and tagged receiver records](evidence/local-surface-response/crossings.json)

The 131-action replay of *The Last Light on the Sound* applied each rule from the start, including all underpainting. Across the last three reflection pulls from the live brush, the deposited volumes changed from 464.32, 160.21 and 92.40 to 461.70, 158.86 and 92.61. The whole painting and native reflection kept similar handling. Long parallel tracks and conservative breakup remain visible. [Painted passage receipt](evidence/local-surface-response/last-light.json)

![The Last Light on the Sound under both saved setups, followed by the native reflection detail](evidence/local-surface-response/Last-Light.png)

The strict regression reopened and forked nine journals from released builds. Two actual journals from the previously released engine, including its seven-action wet crossing and two prints, matched their original RGB, material statistics, and all 18 material export members. `pack_ground.py --current` carries the surface selection to a replacement height map. A registered bare scan and wet measurements on the selected primed canvas still determine how much of the modeled depth, relief and backing response is physically correct. [Compatibility check](evidence/local-surface-response/compatibility.json) · [Measured support intake](Prepared-canvas.md#import-a-measured-support)

The bench commands use NumPy, Pillow and the native compiler. The painting input is the gesture study from the [fresh-agent trial](Agent-authoring-trial.md).

```sh
PYTHONPATH=engine:bench python3 bench/release_origin.py --output work/relative-height
PYTHONPATH=engine:bench python3 bench/surface_response.py work/local-surface --part coats
PYTHONPATH=engine:bench python3 bench/surface_response.py work/local-surface --part crossings
PYTHONPATH=engine:bench python3 bench/surface_response.py work/local-surface --part painting --painting 'The Last Light on the Sound.study.json'
```
