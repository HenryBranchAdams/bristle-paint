# Release while shifting the height datum

Each pair gives the 3 mm flat the same charge, path, and clearance to the mapped surface. The wet crossing starts with the same tagged stripe. The profile uses the shipped local rule for direct tip transfer. Resting flow is off throughout. [Reproduce the comparison](../../../../bench/release_origin.py)

In the exchange-only prepared crossing, adding 125 µm to the normal-coordinate heights changed flank delivery from 64.43 to 88.45 native units. Subtracting 125 µm changed delivery to 44.63. The largest decoded differences were 63 and 70 RGB codes. Correcting only the flank cut those maxima to 9 and 7. The moving sheet, pinned foot, and between-hair film each had their own remaining height dependence. With the broad bed compensated in the control, using the existing local relief term on all four routes gave identical decoded loaded-crossing pixels across the translations. [Paired exchange trials](exchange.json)

The pinned foot also used the broad bed to determine how much paint stays at first contact. In the candidate it reads local relief at that contact. Local relief samples about 0.10 mm from the cell and includes a separate response to an existing coat. Tuft drag still sees the longer grade of the bare or firm surface. The candidate averages signed height over that broader span, centered on the fixed input-ground mean, and measures a difference between averages. Clamping each input cell before averaging can erase the grade when the datum moves. In the prepared crossing with pressure displacement active, the clamped broad bed gave a 110-code difference at ±500 µm even after localizing the release and pinning reads. The signed bed gave identical decoded pixels at ±125 and ±500 µm. [Paired pressure trials](pressure.json)

At the original datum on the active prepared crossing, the candidate changed displaced paint from 105.231 to 105.189 native units. The two tagged prints changed from 19.134 and 6.839 to 19.264 and 6.909 units. The candidate is compiled only in the benchmark's temporary kernel. Its response remains experimental.

```sh
python3 bench/release_origin.py --output /path/to/release-origin
```
