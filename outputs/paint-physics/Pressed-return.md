# Reworking an oil mark while the flat stays down

A short reversal exposed a distinction between a bristle revisiting the canvas and a parcel of paint flowing back into the same spot. In the current oil starter a 1 mm pressed return recovers zero paint from its own trail. An experimental rule that follows bristle contact recovered 15.50 native volume units and carried some of that original paint onto two subsequent prints. The result survives a finer movement step. How much a real flat should recover remains open.

## Following the paint that was on the canvas

A 3 mm flat, loaded blue on one side and red on the other, pressed outward and returned over fresh paint. At 240 ms we tagged the mobile oil already on the canvas. The brush held zero tag at that instant. The tag changed neither paint depth nor visible color. A tagged deposit on a later clean panel therefore had to come from the earlier trail. Gross recovered volume counts repeated pickups. Brush inventory gives the amount still on the tuft at the end of the return.

The contact trial uses the union of moving bristle footprints, conservative tip disks, attached wet feet, connected neighbor spans and local film exchanges. Paint becomes accessible on the next exchange after two or more absent samples span over 60 ms. One comparison also counts arrivals from the pressure solver as exchanges. Both trials retain the starter's contact-depth, uptake and deposition laws. The outward stroke and its material state were identical within each comparison. Resting flow was disabled in these tagged trials.

| 1 mm outward leg on the prepared proxy | Original trail oil picked up | Original oil held after return | First clean print | Second clean print |
| --- | ---: | ---: | ---: | ---: |
| Starter, pressed return | 0.00 | 0.00 | 0.00 | 0.00 |
| Trial, bristle contact and incoming paint both count | 0.00 | 0.00 | 0.00 | 0.00 |
| Trial, bristle contact determines re-entry | 15.50 | 14.62 | 9.67 | 3.13 |
| Same trial, half the movement step | 14.75 | 13.88 | 9.21 | 2.97 |
| Starter, full lift before return | 33.59 | 30.04 | 19.24 | 6.50 |

Counting incoming paint produced 670 local layer promotions. Of the 170 subsequent tip evaluations at those promoted sites with accessible paint, **zero had a positive pickup footprint**. Omitting parcel arrivals from the contact history produced 4,318 evaluations with accessible paint, a positive pickup footprint and space on the bristle. At the same pressure and with the same loaded tips, making the entire trail accessible at the turn gave 33.23 units of recovery. That is a diagnostic intervention.

The straight continuation recovered zero tagged oil on both the smooth and prepared surfaces. At 5 mm, the pressed return already worked in the starter. The contact trial increased gross recovery from 105.16 to 143.81 units on the prepared surface. Simply keeping the previous contact distance when fresh paint arrived, with the original distance cutoff, gave 118.05 units on the long return and zero on the short one. The largest paint or tracer balance residual across the 108 runs was 0.000306 native units. [Matched runs and transfer accounting](evidence/local-return/returns.json)

![Normal-size pressed returns on prepared ground, followed by maps of paint recovered from the short trail and deposited on two clean panels.](evidence/local-return/Prepared-returns.png)

## A comparison an artist can see and a lab can measure

In a second test the two brush halves again started with different paints. Blue pigment carried the tag throughout. The flat reversed while shifting sideways by 0.9 mm, bringing its red half toward the blue trail. The two subsequent impressions used fresh locations and the original ferrule orientation. We enabled the starter's ridge leveling and read each impression at release.

On prepared ground, a fixed 3 × 0.6 mm band on the red side of the first print contained **0.53% blue by paint volume in the starter and 9.44% in the contact trial**. Mean rendered RGB changed from (209, 79, 39) to (187, 79, 45). On the second print the blue fractions were 0.52% and 4.37%. Reversing the loaded halves and mirroring the path gave 0.23% and 6.75% on the first print. Both orientations discriminate between the rules. Tuft asymmetry, the sampled ground and prior mixing also affect the values. On the first orientation, the red half already held 1.15 blue units at the turn.

![First clean prints and enlarged red-side bands for three return directions. The bottom row shows the trial's marks on the original panel.](evidence/local-return/Split-load.png)

At twice the motion speed, changing the minimum absence from 10 to 120 ms reduced the trial's first-print blue fraction from 8.67% to 0.54%. A second rule allowed re-entry when a site had cleared an expanded brush footprint for at least one resolved pose. With disks and spans expanded to twice their radius, it gave **9.97%, 9.62% and 8.54%** blue at half, nominal and double speed. Increasing the radius multiplier to three lowered those values to 6.82%, 6.01% and 4.26%. Neither the clearance distance nor the elapsed-time threshold has been measured for this brush. The recommended setup stays at the previous release. [Both brush orientations and grids](evidence/local-return/split-load.json) · [Speed and clearance controls](evidence/local-return/controls.json)

**Physical comparison.** Use one documented flat and two identified paints. On duplicate smooth and primed coupons, weigh the side loads, record normal force and handle pose, and compare the centered return with returns toward and away from blue. Include a full lift and a straight continuation. Keep both receiver prints on the same charge. Register each print at release and assay the band on the originally red side, mirrored with the side load. A color photograph can test the visible darkening. A blue quantity needs a pigment assay or calibrated mixtures with local film thickness. Interrupted repeats at the turn establish how much blue was already on the red half. If possible, use underside footage on the smooth control to measure how far the wet footprint clears a site before it returns. Freeze the contact rule and repeat at fresh sites on the prepared canvas. [Capture and registration](Registered-capture.md)

## Whole-stroke and native-detail check

We also replayed the previously studied natural-bristle flick from Nic Thurman's footage. In the registered crop, both the starter and the 60 ms contact trial produced an 18-pixel broken tail with median track width 10 pixels. The film shows 44 pixels and median width 5. Their contrast RMS errors were 0.26919 and 0.26918. The re-entry change addresses the pressed reversal. The pale loaded body and broad, short tail remain visible. The filmed flick uses an estimated handle trajectory and supplies no direct pickup measurement. [Source film](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Registered frames and scoring](evidence/local-return/controls.json)

![Filmed flick beside two simulated versions. Enlargements below show the same native region in each.](evidence/local-return/Filmed-flick.png)

## Replay

Start in the repository root with a new journal. The five actions use the recommended ground, leave the brush loaded between impressions and can be forked at the turn experiment's starting load.

```sh
python3 paint.py serve split-return.sqlite --oil < outputs/paint-physics/evidence/local-return/split-load.jsonl
```

The exported study reproduced all three rendered strokes pixel for pixel. The experimental comparisons compile temporary kernels from the corresponding checkout. In the scientific Python environment run `python bench/local_return.py`, `python bench/return_color.py` and `python bench/return_controls.py /path/to/thurman.mp4`. The last command verifies the source film digest and the public journal. [Replay actions](evidence/local-return/split-load.jsonl) · [Journal verification](evidence/local-return/public-replay.json)
