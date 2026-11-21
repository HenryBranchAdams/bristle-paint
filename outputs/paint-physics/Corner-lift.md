# Where the last loaded corner lands

On a prepared-cotton ground, leaning the flat to the right kept a corner painting as far down the image as the filmed tip. The streak landed to the right of the oil mark. Moving the handle half a brush width left during that lean put visible paint on 46 of the last 69 photographed sites, at the cost of broader tracks and more paint outside the tail. This gives the artist a replayable way to place a corner. The overhead footage leaves the actual handle path and pressure during withdrawal unresolved. [Original oil footage by Nic Thurman](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Registered source frames and timing](Pressed-flat.md)

![Filmed oil and four gesture replays at the same pixel scale. Each lower panel enlarges the same patch at lift by three.](evidence/edge-lift/Corner-path.png)

| Loaded flick | End of broad band / faint tip, rows | Tail length, px | Median track width, px | Visible at 69 photographed tip sites |
| --- | ---: | ---: | ---: | ---: |
| Filmed oil | 80 / 124 | 44 | 5 | 69 |
| Level flat | 93 / 109 | 16 | 28.5 | 0 |
| Lean right | 103 / 124 | 21 | 23 | 6 |
| Lean right and ease pressure earlier | 87 / 123 | 36 | 8 | 0 |
| Same early release, follow the corner | 91 / 122 | 31 | 15 | 46 |

The table uses rows relative to a common scoring window. A broad band is a connected run at least 13 pixels wide above 60% of the filmed contrast scale. The faint endpoint requires three sites above 10% in a row. The 69 sites are the photographed faint sites within native rows 118–132. All four simulations placed material at all 69. Before the handle correction, the early release left visible color at x=105–113 in native row 130. The filmed streak occupied x=78–81. Following the corner brought the model to x=82–88 there. Across the larger tail window, extra visible sites outside the photographed mark rose from 790 to 1,105. The tip still ends in a rounded deposit. A match in length alone would favor a different gesture. [Per-row coordinates, paint transfers and two-print ledgers](evidence/edge-lift/corner-path.json)

The estimated path through 463 ms, pigment, charge, brush, prepared ground and fitted pink optics are matched. The two rightmost replays use the public squared-pressure edit over the final 99 ms. Both ramp transverse lean from 0 to +0.75 over 496–529 ms. Only the last shifts the center left by 25 pixels over that ramp, then holds the offset to lift-off. The brush is 50 pixels wide. Its in-plane angle stays fixed. The saved pose list can be replayed with the ordinary engine. Its next two landings continue from the same loaded brush. [Replayable four-action study](evidence/edge-lift/corner-follow.json) · [Pink optical fit and limitations](Flick-optics.md)

Halving the motion steps after the shared state at 463 ms changed the corrected result from 46 to 51 visible tip sites. Median track width went from 15 to 13 pixels. For the two early releases, overlapping projected disks occupied about 77% of active adjacent-tip pair time at both spacings. This measures disk overlap at the sampled tip positions. Paint can also transfer between and beyond those disks. The two subsequent net deposits were 100.10 and 90.84 native volume units after the path correction, compared with 100.22 and 90.86 before it. A separate pressure-datum experiment let the lowest corner reach only the centerline indentation. It withdrew too early, with a faint tip at row 93 on the loaded, late right lean. That calculation remains experimental. [Matched lean, load, support and sampling trials](evidence/edge-lift/flicks.json)

## What the receiving surface changes

![The corrected gesture with light and heavy loads and with wet and set underpainting on smooth and prepared surfaces. Crops show the tail on bare grounds and the crossing on blue.](evidence/edge-lift/Working-surfaces.png)

The following comparisons use the recommended artist study’s pigments and optical settings. The same corner gesture runs on a sealed smooth control and on the effective prepared ground. The red charge is matched across supports within each condition. Both overpainting cases use the loaded charge. Resting flow is disabled during this comparison. Before the crossing, the wet and set blue surfaces agree within 0.000008 µm on each support. Ground, paint thickness, free-surface height, backing visibility and both clean receiver prints are available separately. [Registered material fields, crown and valley measurements, and brush inventories](evidence/edge-lift/surface-pairs.json)

| Prepared patch | Bare area | Backing contrast transmitted | Final relief span, µm | Paint on brush after lift, native volume |
| --- | ---: | ---: | ---: | ---: |
| Light tail | 34.0% | 93.9% | 56.6 | 356.65 |
| Loaded tail | 0% | 86.4% | 57.3 | 1,593.86 |
| Loaded body | 0% | 22.1% | 45.3 | 1,593.86 |
| Crossing fresh blue | 0% | 1.5% | 54.3 | 1,594.71 |
| Crossing set blue | 0% | 1.4% | 55.3 | 1,592.62 |

In the light tail, direct deposit reached 42% of sites in the lowest quarter of bare-ground heights and 66% in the highest quarter. Final bare area in those groups was 48% and 33%. During the loaded pass, every site in both groups received a direct deposit. Although smooth and prepared loaded bodies transmit almost identical backing contrast (22.2% and 22.1%), their modeled 5th–95th percentile surface-height spans are 1.8 and 45.3 µm. On the optically obscuring sites of the prepared wet crossing, final surface height still correlates with ground height at 0.84. These patch measurements include the position of the stroke relative to the weave. The simulated primer and wet-depth conversion remain assumptions.

The prepared wet stripe returned 0.921 native units of blue to the brush. The next two clean landings received 0.576 and 0.226. The smooth wet stripe gave 0.958 to the brush and 0.605 and 0.233 to the prints. Both set controls returned zero. All eight runs checked paint and donor stocks across the canvas, brush and wipes through both prints. Registration of a physical prepared specimen and its wet underlayer is still needed to judge these differences. [Working-surface roadmap and capture](Roadmap.md#the-prepared-canvas-is-part-of-the-contact-model)

### Moving the same stroke across the weave

Seven runs change only the registration of the effective prepared surface under the gesture. The offsets are zero, 0.25 and 0.50 mm along the image axes and two diagonals. They all use one synthetic primer on the same cotton patch. In the fixed 36 × 20 pixel tail patch, the light brush left **32.5–34.0% bare** (material depth ≤ 10⁻⁸ native units). The loaded brush left **zero bare sites** in all seven. Most runs deposited directly onto more crowns than valleys. One diagonal placement reversed that result, reaching 49.4% of crown sites and 52.8% of valley sites. The smooth translation control had identical pixels, material summaries and remaining brush load. The load effect survives this registration test. A claim that this primer systematically favors crowns would need more locations and a measured surface. [Seven registered placements and smooth null control](evidence/edge-lift/registration.json)

## Independent marks and the next comparison

Qin et al. published a 3,855 × 1,481 pixel figure showing 65 original oil marks on a gridded canvas. Their dataset record covers 520 originals from one artist. We examined the figure from the manuscript source. Each of its 65 cells was scored once, with both ends treated symmetrically because painting direction is unknown. A straight-axis endpoint detector rejects low signal against weave, clipping and compact shapes. At 15% contrast it retained only three marks. At 25% it retained eleven, with median longer-end length of 0.34 body widths. The same detector rejects the curved filmed flick. The figure establishes diversity of real endings but this estimator cannot rank the four flicks against that population. Handle angles, pressure, load, support preparation and physical pixel pitch would be needed for a matched dynamics test. [Paper and original figure](https://arxiv.org/abs/2603.01103) · [Dataset catalogue](https://doi.org/10.21227/t6bd-cs26) · [All crops, exclusions and thresholds](evidence/edge-lift/artstroke.json)

The most informative physical observation would track a marked ferrule corner and the last wetted hairs together during lift, with the final paint registered to the same surface. Compare one smooth coupon and one identified primed roll. A second view of the brush can distinguish a corner shifting sideways from a small cluster staying wet longer. Freeze settings before judging fresh marks.

## Replay

From the repository root, render the lifted mark at revision two. Omit the revision limit to include the two receiver prints. The study embeds the ground map, physical pitch, brush seed, contact model and optical-depth scale. The comparison uses a separately versioned pink palette.

```sh
python3 paint.py render outputs/paint-physics/evidence/edge-lift/corner-follow.json corner.png --at 2 --film-palette outputs/paint-physics/evidence/flick-optics/flick-pink.json
```

The experiment scripts take the original movie as input. The independent geometry check also takes the original manuscript figure `stroke_data.jpg`. Its SHA-256 and each crop’s coordinates are in the result. [Lift controls](../../bench/edge_lift.py) · [Surface and path comparison](../../bench/corner_path.py) · [Independent specimen analysis](../../bench/artstroke_ends.py)
