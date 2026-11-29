# A straight brayer for a broad oil passage

The experiment for [issue #7](https://github.com/HenryBranchAdams/bristle-paint/issues/7) rounds a finite paint charge around a cylinder. A horizontal pass prints at the current angle, collects workable paint into the same surface bins, and carries it around to a later contact. The prototype uses the released canvas and oil-transfer functions in a separate benchmark build.

## Salt on the Tide Gate

I painted a cool tide gate with set rust-colored ridges below a pale horizon. The pass lays a thin salt-colored veil over the face before the two posts and foreground accents. All three arms use the same native underpainting, later strokes, offered paint, horizontal path and commanded pressure. The path starts and ends outside the frame. The different footprints and uptake laws are part of the comparison.

![Matched native whole paintings and raking-detail crops for the cylinder, card and sponge](evidence/brayer/matched-passage.png)

At the 480 × 260 painting size, the cylinder makes a light band that continues past the second post. The card forms a stronger opaque ledge in the left half. The sponge leaves a localized patch near the entry. The cylinder keeps some of the dark set relief exposed and supports a broad weathered film in one pass. Vertical changes in density remain visible at the narrow contact line. Stock tools can approximate a broader film with multiple loads and placements. This result establishes a use for an opt-in experiment on one original passage.

| Tool | Fresh oil offered | Net fresh oil on whole canvas | Net fresh oil in native crop, left / middle / right |
| --- | ---: | ---: | ---: |
| Cylinder | 211.200 | 144.541 | 16.356 / 33.863 / 69.172 |
| Card | 211.200 | 211.200 | 126.522 / 58.134 / <0.001 |
| Sponge | 211.200 | 211.074 | 90.867 / 7.282 / 0.977 |

Amounts use native volume units. The offered light paint carries a tracer and the painted prefix carries none. Gross prints from the card and sponge reach 212.745 and 225.065 units because both pick up and return some of that fresh paint during their own pass. Their tagged pickups are 1.545 and 13.991 units. The cylinder's gross 144.541-unit print matches its net fresh deposit in this set-ground passage. Each arm's ledger separates existing underpaint, retained charge, newly supplied paint and disposal. The largest whole-painting residual is 0.00710 native units including the common brush prefix. [Frozen cylinder actions](evidence/brayer/study.json) · [Native measurements](evidence/brayer/report.json) · [CPU relief still](evidence/brayer/rolling-relief.png) · [2.3-second rolling replay](evidence/brayer/rolling.mp4)

## Material and phase checks

The configured surface carries 64 angular sectors across 40 axial sites. With a 64-site circumference, marked sectors 8–15 print at columns 32–39 and again at 96–103. The marked charge deposits 20.903 units across those first two turns. Two later prints on clean lanes deposit 3.200 and 1.521 units from the same diminishing charge. Lifting and repositioning preserve both the nonzero two-site phase and the reservoir. Adding timed interior points on the same straight path reproduces native color, relief, donor and reservoir exactly. This also holds when fractional interior points divide a path that starts and ends at site centers. A microscopic reverse step across the seam saves and restores a valid phase just below the circumference. The benchmark rejects sideways motion in contact and checks that the rejection leaves state unchanged.

The unloaded pass over wet blue collects 40.410 tagged units and prints 35.397 back onto the path. Two previously clean windows at one and two rotations downstream receive 26.177 and 9.220 units respectively. The next clean lane receives another 4.391 units. A fully set version of the same source supplies zero pickup and leaves native color, height, donor and the empty roller inventory byte-identical. The panel's largest volume or pigment residual is below `1e-7` native units. The native snapshot plus the roller's stored phase and bins reproduce the complete remaining panel and disposal exactly after reopening.

## Contact assumptions and journal boundary

Motion is straight and horizontal, with a vertical axle and signed travel applied without slip. The registered canvas has 100 µm native pitch. The tool's modeled width is 4 mm and radius is about 1.02 mm. At each native column the axle rides the crest. The saved compliance setting is 100 µm and scales with commanded pressure. Cells below that bearing window remain untouched. One contact divides an existing wet canvas parcel from the old roller charge, so new pickup cannot immediately be reprinted at the same site. This is a sampled line contact with uncalibrated compliance and transfer rates. It omits rotation while lifted, side slip, skew, dwell transfer, pressure displacement and automatic leveling. The probe stores 2,560 contact bins and visits the swept band's native sites, with no extra canvas history in the tool state.

The [benchmark driver](../../bench/brayer_cases.py) stores a versioned action stream and bench-source digest. It resumes its own saved state alongside the regular native restart stream. The benchmark archive is separate from the supported SQLite journal format. It is replayable now and exercises the current FFrames adapter on native pairs. Ordinary `serve`, capability discovery and disk checkpoints do not advertise or restore the roller.

A small opt-in public integration can preserve the native canvas and its other tools. Add a versioned `brayer` kind to the saved wet-tool setup, with explicit axis, radius, compliance, bounded sectors and capacity. Use ordinary `load`, `wipe` and timed `stroke` actions, with a sector range for brayer loading. Validate unsupported motion before saving a stroke. Dispatch the contact through the same wet-tool transfer routines, and expose aggregate retained charge and angular phase through inventory. Store the bounded reservoir and phase in the native restart payload with a format version change. The existing build and setup checks can continue to read prior SQLite journals and replay when an old checkpoint is incompatible. Verify a guarded continuation, fork, intermediate native replay and all 14 archived fixtures before promoting discovery or settings. This integration needs a new tool-store payload and capability validation. The existing canvas composition, layer order and pressure solver can remain as shipped.

## Reproduce

From the repository root, use Python with NumPy and Pillow, a C++17 compiler, and the optional FFrames CPU renderer for the film.

```sh
python3 bench/brayer_cases.py work/brayer
python3 bench/brayer_cases.py work/brayer-replay --replay outputs/paint-physics/evidence/brayer/study.json
cmp work/brayer/brayer/measurements.json work/brayer-replay/measurements.json
cmp work/brayer/brayer/rolling-native/manifest.json work/brayer-replay/rolling-native/manifest.json
cmp work/brayer/brayer/rolling-native/fields.bin work/brayer-replay/rolling-native/fields.bin
python3 paint.py relief-replay render work/brayer/brayer/rolling-native work/brayer/rolling.mp4 \
  --cpu --long-edge 720 --fps 30 --speed 1 --hold .7 --tilt 8 --light 315 24 --profile current-v1
python3 paint.py relief-replay still work/brayer/brayer/rolling-native work/brayer/rolling-relief.png \
  --cpu --long-edge 720 --tilt 8 --light 315 24
python3 evaluation/evaluate.py run work/brayer-native-tools native-tools
```

On the recorded build, replay reproduced the measured JSON, native whole PNG, 19-frame capture manifest and the full paired field stream byte for byte. The short film has 69 H.264 frames at 720 × 390 and 30 fps. The stock `native-tools` case and agent link checks passed. The matched images were inspected at painting size and native detail. No human ballot or laboratory calibration was collected.
