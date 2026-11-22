# Release while shifting the height datum

These are the original bench trials. New oil journals now save the tested local response, including the signed tuft bed. [Current validation and release details](../../Surface-response.md)

Each pair gives the 3 mm flat the same charge, path, and clearance to the mapped surface. The wet crossing starts with the same tagged stripe. The profile uses the shipped local rule for direct tip transfer. Resting flow is off throughout. [Reproduce the comparison](../../../../bench/release_origin.py)

In the exchange-only prepared crossing, adding 125 µm to the normal-coordinate heights changed flank delivery from 64.43 to 88.45 native units. Subtracting 125 µm changed delivery to 44.63. The largest decoded differences were 63 and 70 RGB codes. Correcting only the flank cut those maxima to 9 and 7. The moving sheet, pinned foot, and between-hair film each had their own remaining height dependence. With the broad bed compensated in the control, using the existing local relief term on all four routes gave identical decoded loaded-crossing pixels across the translations. [Paired exchange trials](exchange.json)

The pinned foot also used the broad bed to determine how much paint stays at first contact. In the candidate it reads local relief at that contact. Local relief samples about 0.10 mm from the cell and includes a separate response to an existing coat. Tuft drag still sees the longer grade of the bare or firm surface. The candidate averages signed height over that broader span, centered on the fixed input-ground mean, and measures a difference between averages. Clamping each input cell before averaging can erase the grade when the datum moves. In the prepared crossing with pressure displacement active, the clamped broad bed gave a 110-code difference at ±500 µm even after localizing the release and pinning reads. The signed bed gave identical decoded pixels at ±125 and ±500 µm. [Paired pressure trials](pressure.json)

At the original datum on the active prepared crossing, the candidate changed displaced paint from 105.231 to 105.189 native units. The two tagged prints changed from 19.134 and 6.839 to 19.264 and 6.909 units. The candidate is compiled only in the benchmark's temporary kernel. Its response remains experimental.


## Check the correction at the original height

On prepared and smooth ground, four tapered pulls from each loaded or edge-wiped flat changed no more than 0.45% in gross delivery. Across all 16 pairs, only one pixel in the taper and lift changed by at least five RGB codes. In the prepared wet crossing the candidate picked up 73.218 units of tagged blue against 73.380. It printed 20.597 and 7.416 units on the clean receivers against 20.658 and 7.417. The pressure-driven displacement stayed within 0.01 native units on both grounds. [Juxtaposed native pulls](pulls.png) · [Wet crossing and prints](crossings.png) · [Routes and accounting](marks.json)

The seven Counterweight glints changed by less than five RGB codes at every pixel of the regional comparison. A separate replay of three 3 mm wiped pulls on the same underpainting changed local color more, with 848 of 117,000 pixels changing by at least five codes. The third pull spent about 1.2% less paint, chiefly through the flank. Both versions kept continuous tracks and similar lift shape. These comparisons support the datum correction as a coordinate fix. Its receiving response stays experimental while there is no visible gain on the oily marks. [Native underpainting forks](native.png) · [Transfer and displacement receipts](native.json)

```sh
python3 bench/release_origin.py --output /path/to/release-origin
```

```sh
python3 bench/release_origin_marks.py --output /path/to/paired-mark-checks
python3 bench/release_origin_marks.py --archive "/path/to/Counterweight - Stroke Record.zip" --output /path/to/painted-checks
```
