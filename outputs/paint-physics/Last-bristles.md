# Which bristles print at the end of a lift?

The headless engine accepts a transverse profile of free tip heights. A robot’s measured width-versus-travel curves give a first test of this control. A separate oil-scan experiment checks whether extending the last few hairs or releasing their paint faster can recover missing dark tracks.

## A measurable brush input

On a mapped surface, `tip_recession_um` assigns each named brush a list of pairs. The first coordinate runs from 0 to 1 across the ferrule. The second is the free tip’s recession in micrometers relative to the brush’s nominal zero plane. Positive heights shorten the tip. Negative heights let it project below that plane. Heights interpolate linearly between knots. The engine uses this geometry when evaluating contact with both the ground and the wet paint surface. Each hair retains its separate stiffness and paint stores. A commanded zero pressure releases the brush.

For a physical input, record a silhouette of the unloaded tuft at the working orientation against a scale. Register its normal coordinates to the same contact zero used for the surface map. A front silhouette sees the outer envelope. Multiple hairs at one transverse location, deflection under load and the height of liquid on the tips require additional observations.

```json
{"tip_recession_um":{"flat":[[0,110],[0.5,-30],[1,100]]}}
```

These example heights are illustrative. The CLI and journal can return the current geometry in the same format. The regression checks interpolated height and exactly which hairs press on a level plane at three material pitches. [Numerical controls](evidence/last-tips/regression.json)

```sh
STUDY=outputs/paint-physics/evidence/last-tips/oil2/three-tips-09.json
python3 paint.py inventory "$STUDY" --brush flat --at 0 --tip-profile
python3 paint.py render "$STUDY" lift.png
```

## Width predicted at three intermediate heights

Gülzow, Grayver and Deussen published painted widths against robot tool-center travel. Figure 7a shows a Junior 12 on the IRB 1200 with gouache. Figure 7b shows a College 12 on the RV-20 with acrylic. The authors used 100 mm/s calibration strokes. We read the size-12 blue line at seven displacements measured from its first visible column in each panel. The observed widths differ substantially between these two brush, paint and robot combinations. [Paper, section 4.3](https://www.mdpi.com/2076-0752/7/4/84) · [Original calibration figure](https://mdpi-res.com/arts/arts-07-00084/article_deploy/html/images/arts-07-00084-g007.png)

The replay uses a level ground and the same 100 mm/s speed. For each curve, the 8 mm observation sets nominal ferrule width using the projected span at full pressure. With that width frozen, the 0.25, 1, 4 and 8 mm observations define a symmetric profile. Each flank’s height records the travel at which it must reach the observed half-width, allowing for the modeled fan. The table compares the seeded profile with this fitted profile on the same size head. Both measure the median painted width across the middle 20 mm of a 40 mm pull. Three image thresholds are recorded at 0.1 mm material pitch.

| Published brush and paint | Reserved normal travel | Measured widths | Fitted replay widths | Mean absolute error, seeded → fitted |
|---|---|---|---|---|
| Junior 12, gouache | 0.5, 2, 6 mm | 0.58, 1.68, 3.75 mm | 0.7, 1.8, 3.9 mm | 2.26 → 0.13 mm |
| College 12, acrylic | 0.5, 2, 6 mm | 3.00, 5.97, 9.11 mm | 2.1, 5.7, 9.2 mm | 2.61 → 0.42 mm |

![Painted width versus normal travel, with separate fitting and reserved observations for both brushes](evidence/last-tips/Normal-travel.png)

This is interpolation on two published curves. The fitted shape can absorb bending, initial pose, paint spreading and the optical width threshold. The inferred heights, including the millimeter-scale outer recesses, describe an effective contact profile. Physical bristle geometry needs independent metrology. The figure’s line thickness and the visual estimate of first onset introduce digitization uncertainty. The source pairs different brushes with different paints and robots. No force trace, separate oil trial or fresh repeated run accompanies these fits. [Axis readings, source checksum, heights and predictions](evidence/last-tips/normal-travel.json)

## Registered oil endings

The thick-oil sheet revisits marks 04, 09 and 14. Regular-oil marks 07, 21 and 36 were chosen separately from the previous turn experiment. Both series use a pigment and nominal width estimated from marks 00–03 on their own sheet. Each physical crop is 120 × 120 original scan pixels. The simulated centerline, time, pressure, starting charge, light and mapped cotton all remain fixed across geometry trials. The source supplies a painted spine and final color. Actual handle motion, support relief and local film thickness are unknown. [RealBrush dataset and paper](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

![Thick oil beside geometry and release controls at native detail](evidence/last-tips/oil2/Last-bristles.png)

![Regular oil beside the same controls](evidence/last-tips/oil0/Last-bristles.png)

Raising the brush’s reference plane by 74.27 µm puts it at the cotton patch’s 95th height percentile. Three further controls keep this raised plane and extend the central three hairs, the three latest observed pressing hairs, or every hair by 74.27 µm. The late-contact group is selected from the nominal simulation separately for each mark, without using scan color. Extending all hairs recovers nominal normal reach while other mechanisms can still depend on body clearance and the ground datum.

The fast-release control starts with the original geometry and complete loaded tuft. At the first observation within half a brush width of the end, a benchmark-only switch shortens the effective tip-feed length enough to make the accessible tip stock available at any appreciable sweep. Ground contact, local demand and depletion continue to limit the actual volume deposited. The two runs have identical pre-switch brush inventories and canvas amounts. This gives a diagnostic limit on tip delivery. Each receipt also contains the same switch on the raised brush with three longer central hairs. [Thick-oil traces](evidence/last-tips/oil2/readings.json) · [Regular-oil traces](evidence/last-tips/oil0/readings.json)

On regular oils, faster nominal release increased the number of correctly placed dark samples from **84 to 181 of 1,049** in the final quarter-width. The total number predicted dark rose from 90 to 229. On the three thick oils, correctly placed dark samples rose from **0 to 1 of 78**. The total number predicted dark rose from 6 to 46. These are registered scan positions at or above 65% of the fitted pigment-to-ground contrast. Positions outside the source crop are excluded.

On thick-oil 09, all 42 photographed dark sites contained some simulated paint under the raised, three-central-hair setting. Their mean interpolated wet height was just **0.018 µm** using the study’s assumed thickness scale. The three extended hairs held 21.5 native volume units collectively at the first observation inside the final quarter-width. None of their ordinals appeared in the recorded deposits during that time window. Other hairs and liquid feet supplied the paint. Extending the three latest contacting hairs instead raised terminal tip delivery from 0.041 to 0.173 native units, still with zero dark sites reproduced. At the original height, faster release more than doubled tip-route delivery from 0.522 to 1.251 native units and increased predicted dark samples from 4 to 18. All 18 fell outside the 42 observed dark sites.

We also ranked thickness across each transect and marked exactly as many sites as the scan showed dark. Even with that count supplied, the nominal thickness ranking recovered **0 of 42** dark sites on thick-oil 09. On regular-oil 21 it recovered **207 of 287**. Those results separate a misplaced deposit on the difficult thick-oil point from an under-darkened deposit on parts of the regular-oil sheet. The relative roles of tip path, paint carried around a bristle and pigment optics still require a matched oil capture.

## A wet crossing and two clean landings

In a separate test, a blue stripe received two wet red coats before a clean flat turned through it and printed twice. Extending only its three central tips at the original datum increased the donor on both prints. At 50 µm pitch the first rose from **3.654 to 4.925 µg** and the second from **3.229 to 3.436 µg**. The 100 µm first print still overshoots both adjacent grid sizes. Genuinely set and wiped controls remained below 0.00001 µg on each print. Full brush, canvas and wipe ledgers are recorded. The standard A–F gestures with the seeded brush reproduced their preceding numeric results, including all timed resting-height fields. A journal from the preceding kernel forked and replayed with identical decoded pixels. [Wet prints and controls](evidence/last-tips/two-prints.json) · [A–F comparison](evidence/last-tips/gestures.json) · [Preceding journal](evidence/last-tips/preceding-journal.json)

The next physical test is a synchronized view of the actual tip trajectories and wet deposits through lift. Use the same brush and same zero for the unloaded profile, steady-width calibration and abrupt and gradual releases. Film from above and from the side, register the receiving surface, weigh the brush and collect the next two prints. The numerical experiments identify two different failures worth measuring separately. Some films are too thin where the track belongs. Other tips miss the track entirely.

Run `python bench/last_tips.py /path/to/RealBrush.zip --series oil2` and repeat with `--series oil0` in the analysis environment. Run `python bench/normal_travel.py /path/to/arts-07-00084-g007.png` on the linked original figure. The crossing uses `receiver_prints()` in the oil benchmark.
