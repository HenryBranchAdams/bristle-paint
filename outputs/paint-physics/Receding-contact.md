# What reaches the end of an oil flick?

On Nic Thurman’s filmed oil flick, the faint tracks continue 39 native pixels beyond the strong body. In the 20%-charge replay they continue 13 pixels. The engine already gets paint almost to the observed endpoint. Its last deposit is on row 131, while the photographed faint mark ends on row 132. Three pixels of simulated material persist through row 130, yet the comparable visible trace stops on row 112. This shifts the next experiment toward the quantity and concentration of paint in the last few tracks.

![Filmed oil mark beside the light and loaded replays, with separate edits to the tips and the pressure release](evidence/receding-contact/Flick-reach.png)

## One edit an artist can use now

The new `shape-lift` command edits pressure during the final release. An exponent below one holds pressure longer. An exponent above one takes pressure off sooner. The edit keeps the authored motion, roll, lean and lift-off time, and works on a stationary press. It uses four linear segments in pressure space. The requested time window stops at the beginning of the final nonincreasing pressure run if the artist had pressed down again.

```sh
python3 paint.py shape-lift studies/artist-oil.json /tmp/later-lift.json --at 5 --last-ms 75 --exponent 0.5
```

A live agent can request `{"op":"shape-lift","stroke":…,"last_ms":75,"exponent":0.5}` with an ordinary stroke object. The reply includes the revised stroke and the actual start and lift-off times. The agent can submit the result on a fork from the preceding revision. The public regression checks a stationary release with roll across 180°, unchanged motion between added poses, a preview with no journal edit, and a fork that reproduces the direct render after subsequent strokes.

| Simulated change to the final 33 ms | Faint tail at 20% charge | Faint tail at 86% charge |
| --- | ---: | ---: |
| Original | 13 px | 12 px |
| Three longest hairs extended 60 µm | 15 px | 15 px |
| Pressure held longer, exponent 0.5 | 18 px | 15 px |
| Both edits | 18 px | 15 px |
| Filmed reference, charge unknown | 39 px | 39 px |

On the light pull, the pressure edit moved the faint endpoint from row 112 to 119. The end of the stronger body moved from 99 to 101. The photographed body ends on row 93. A longer trace alone leaves the body shape wrong. The camera recorded neither pressure nor the tip profile. The extra 60 µm is an assumed length change for three representative hairs. All other geometry, pigment, load and lighting stayed fixed within each simulated pair. Scores use at least three qualifying pixels in a row and thresholds of 10% and 60% of each mark’s own 95th-percentile contrast. Other film times and thresholds are available in the original study. [Actions, reach and release by route](evidence/receding-contact/flick-reach.json) · [Film source and measurement method](Lift-width.md#a-filmed-natural-bristle-flick)

**Could the existing terminal paint simply be too transparent?** The light stroke’s peak contrast rose from 0.568 to 0.937 when the optical-depth multiplier increased from the starter’s 2 to 8. The film gave 0.940. The tail grew just one pixel. Using the film’s fixed faint threshold, the mean absolute error in visible width by row increased from 14.4 to 19.7 pixels. At heavy charge it increased from 22.2 to 32.2. The archived measurement for each load keeps the material fields and hair inventories identical across optical settings. The recommended multiplier remains 2. [Fixed-deposit comparison and thresholds](evidence/receding-contact/flick-optics.json)

## Releasing a shrinking contact patch

The trial models the end of each wetted hair as a rounded face. Its local contact weight decreases from the center to the edge. As the brush rises, only the lost fraction of that footprint exchanges paint. Where hairs overlap, the donor side sees the newly uncovered portion of the common bed. The brush side spends each hair’s own exterior stock. Set paint shields the wet layer below. Paint and pigment remain accounted for through the split and subsequent clean prints. The radius-deep rounded face and equal split are assumptions. The rough panel uses its registered mean height per material cell. The final zero-pressure pose clears any residual weighted contact.

With a unit-radius tip over a prescribed flat film, the integrated weighted area should be π/2. At the finest spatial pitch the kernel gave 1.5707963 for one, four, sixteen and sixty-four withdrawal steps. It also recovered the limiting common area 3π/4 for two coincident tips. The quantity of paint transferred still changes as the same cell and brush inventory evolve during withdrawal. In the single-tip example, pickup was 0.15708, 0.13967, 0.13424 and 0.13288 native units. The blue printed on the next clean strip was 0.00374, 0.00296, 0.00273 and 0.00268. Reversing tip iteration, shifting the footprint under the grid and changing cell pitch are covered by 128 paired controls. Debiting the exterior once per tip per pose avoids losing many sub-float per-cell debits. The largest paint or pigment balance residual in these controls was below 0.000001 units. [Geometry, pickup, next print and ledgers](evidence/receding-contact/faces.json)

**Stopped flat on prepared ground.** The starting material and hair-state digests matched at 395 ms before each withdrawal. At ordinary sampling the new split gave 0.05939 units to the panel and returned 0.07196 to the brush, a net of −0.01257. At 16× the corresponding net was +0.06046. The moving flick’s visible tail retained its original length. The 8 µm blue bed tested separately yielded blue on both subsequent prints when wet and zero blue when set on either support. The integrated results keep this route experimental. [Matched pulls, returns and clean prints](evidence/receding-contact/pulls.json) · [Undercoat comparisons](evidence/receding-contact/undercoat.json) · [Flick replay](evidence/receding-contact/Filmed-lift.png)

Separate controls located two sources of uncertainty. In the current kernel, each pose advances a bristle toward its target by at least a fixed fraction. At finer sampling the tip can therefore travel differently on the same handle motion. A time- and distance-based relaxation reduced the change in effective released area on prepared ground between 1× and 64× from 22.9% to 2.6%. The net transfer still reversed. Setting the normal-motion weight to one and pinning the footprint at its 395 ms position held the area within 0.2%. That trial returned paint to the brush at all four sampling levels, including 0.249 units at 64×. Allowing the footprints to move while retaining unit weight deposited a net 0.086 units at 64×. The sign depends on which patch of wet paint the receding tips reach. Pinning them throughout a lift with sideways bristle recovery needs direct contact evidence. [Clock, direction and footprint controls](evidence/receding-contact/clock.json)

## What a photographed contact patch can tell us

Karimov and colleagues photographed a wetted synthetic Malevich 6 brush on a semi-matte acrylic screen. I measured the six Figure 9 footprints in the original 2,044 × 601 figure. At intensity threshold 128, the footprint labeled 3 had 68.5% of the area and 67.1% of the width of the footprint labeled 5, but 102.6% of its length. At thresholds 64 and 192 its length still reached at least the length of footprint 5. A contact patch can become much wider while its longitudinal reach changes little. The photographs describe a different tuft and static contact settings. They supply a comparison method for the flat. They do not measure the wet area lost during an oil lift. [Karimov et al., Figures 8–9](https://www.mdpi.com/2218-6581/13/6/94) · [Pixel counts, dimensions and threshold sensitivity](evidence/receding-contact/photographed-contact.json)

**Next physical question.** In the last quarter of a light pull, which still-touching hairs carry enough paint to make a visible streak? Compare a uniform exterior load with a few locally richer bristle groups at the same total load. Record paint by hair, deposited height along and across the tracks, and visible contrast on the same registered patch. For the real flat, pair a synchronized underside view on a transparent control with the deposited mark on a documented primed panel. Track footprint width, length and location through release, then weigh the two receiver prints.

Reproduce the contact study and the edits from the repository root using the benchmark Python environment.

```sh
python3 bench/receding_contact.py
python3 bench/withdrawal_clock.py
python3 bench/filmed_lift.py /path/to/thurman.mp4 --receding
python3 bench/flick_reach.py /path/to/thurman.mp4
python3 bench/photographed_contact.py /path/to/robotics-13-00094-g009.png
python3 paint.py regress --strict-reference
```
