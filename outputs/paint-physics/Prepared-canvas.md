# What the flat encounters on prepared canvas

A two-color flat crossed fresh and set stripes at matched initial relief. In the prepared loaded window, a continuous 20.5 µm mean deposit retained 66% of backing contrast with the study pigments. The 3.8 µm light passage retained 93%. The brush carried 0.092 modeled mg away from the wet stripe. The first two clean prints distinguished that pickup from the blue already in the brush. [Matched smooth control, diffuse and raking details, and brush inventories](Mixed-load.md#what-changed-when-the-support-changed)

Two independent bare patches in the fourth film favored a mostly diffuse light on the proxy. A much stronger side light exaggerated the untouched ground. The lightly loaded brush already varies delivery as individual tips travel over the weave. At high load the same comparison left a nearly uniform set of long grooves. [Prepared and smooth surfaces under matched lights and loads](Groove-direction.md)

Using the current artist tip, a loaded tail spanning smooth and prepared coupons retained 39.8% and 41.9% of backing contrast. Their simulated painted relief spanned 3.27 and 54.64 µm. Both regions were fully covered. The prepared body transmitted 3.9% at heavy load and 39.1% at light load. [Current oil flat and the eight matched receiving surfaces](Wet-tip-width.md)

At light load, which tips supplied the stroke changed more over the prepared weave than over the smooth control. Across two body sections the common share supplied by matching tips was 79% and 92%, respectively. At heavy load it was about 96% on both supports. Wet and set underlayers at matching heights also produced different direct deposits later in the lift. [Per-hair transfer across the surface](Wet-tip-width.md#which-tips-keep-supplying-the-bands)

With the earlier tip on the delayed fourth lift, the loaded tail on smooth and prepared ground held paint throughout. The simulated free-surface span was 3.3 and 54.7 µm, respectively. Both registered sections still transmitted about 40% of backing contrast. [Loaded, light and overpainted panels with brush inventories](Pressed-flank.md#what-the-delayed-lift-encounters-on-the-canvas)

With the frame-tracked flick, the loaded tail patch on prepared ground was 0.7% bare and transmitted 99.6% of backing contrast. Its loaded body patch transmitted 15.8% with 49.2 µm of simulated relief. Fresh blue traveled to both receiver prints. Set blue stayed on the coupon. [Matched smooth and prepared flicks, brush inventories and height fields](Filmed-paths.md#the-same-registered-gesture-on-two-grounds)

The prepared-ground study uses a rigid, warm, prepared-cotton proxy. Here the loaded red body looks more continuous than on the raw cotton relief, while the lighter stroke still exposes fine tracks. The repeated parallel bands and the rounded patch of color at lift occur on the smooth control too. Changing the ground alone cannot explain either feature. [Replay this surface study](../../studies/prepared-oil-flat.json)

![Matched flat strokes on smooth, raw cotton and prepared surfaces, with native marks and enlarged body details](evidence/prepared-ground/Surface-comparison.png)

Start a blank journal with `python3 paint.py serve my-oil.sqlite --oil-fast`. The journal saves this ground, and the flat reads its firm relief under the tuft at touchdown. For smaller views, reduce the rendered preview while keeping the 50 µm material grid. On a numerical coupon this preserved the difference between a level fill and a conforming coat that disappeared at coarser paint pitches. [Resolved relief and current operating checks](Firm-touchdown.md) · [Earlier contact-clock study](../../studies/contact-clock-flat.json)

## Provenance and scale

The raw control uses a reconstruction of the published plain-cotton Figure 5a height field. The prepared profile fills valleys beneath a locally smoothed envelope (0.20 mm Gaussian scale), with a minimum 12 µm conforming coat before adding modeled tooth (3 µm RMS, 0.05 mm smoothing scale, seed 1911). The nominal mean addition is 55 µm. The paper reporting Canvaslot 300 g/m² medium-weave primed cotton provides a **cross-sectional ground thickness** near that scale. The 55 µm value supplies no measurement of exposed surface roughness. Primer fill, fine tooth, rigidity, zero uptake, paint-depth conversion and contact indentation are assumptions. The cotton measurement and the commercial primed canvas come from different specimens. [Cotton relief and reconstruction](../flat-oil-ground/README.md) · [Prepared-canvas mock-ups, Set 1](https://doi.org/10.1038/s40494-025-01861-1)

The starter embeds the exact 600 × 300 height samples on a 30 × 15 mm support, reflected to extend the patch. Its configuration records the specimen label, 50 µm pitch, datum, contact sampling, warm ground color, and the assumed 40 µm per paint depth unit and 500 µm full-pressure indentation. The painting journal and fork retain these settings. Start with the supplied brush and vary the load first. For a sequence, wipe at the color change, then carry the second charge across the wet stripe and onto the clean areas. In the example study with resting flow, both receiver areas contain tagged donor. A wipe after crossing removes donor from both prints. [Example study](../../studies/artist-flat.json) · [Operating checks](evidence/prepared-ground/operating-checks.json)

With the corner lift, the lightly loaded flat left about a third of the tail patch bare at seven positions across this weave. The loaded flat covered that entire patch at every position. At the original position it still transmitted 86% of the backing contrast. A fine visible pattern can persist after physical gaps close. [Paired grounds, registered heights, and the same brush across two prints](Corner-lift.md#what-the-receiving-surface-changes)

## How two real grounds follow the fabric

Campo-Frances and colleagues published cross-sections of two commercially prepared linens with exposed acrylic primer. I traced the outer profile and the buried primer interface together on the SEM images in Table 2. Each measurement spans 0.75 mm using the figure’s scale bar. The profiles were averaged onto 50 µm cells before removing a straight tilt from each interface. The buried line records the interface in the section after priming. It can include sizing and penetration into the fabric. [Materials and Table 2](https://www.mdpi.com/1996-1944/18/17/4041)

| Linen section | Buried interface RMS | Exposed primer RMS | Share of RMS retained |
| --- | ---: | ---: | ---: |
| T3P, Claessens B166 | 11.84 µm | 11.73 µm | 99% |
| T4P, Vicenç Piera T300S-P | 28.99 µm | 6.76 µm | 23% |

Across both 25 and 50 µm sampling and three edge-detection windows, the two ranges were 93–99% and 22–25%. On matched-length row and column slices of the current cotton proxy, the median shares were 22% and 32%. The exposed RMS on both real cuts falls inside the proxy’s central 90% range. In the first cut, the deepest point of the detrended exposed line lies 0.20–0.35 mm from that of the buried interface across the same comparisons. Even similar RMS amplitudes can leave fine tracks in different places. These are two local cuts on different fabrics, with one section per preparation. Selecting primer fill or a surface for full strokes requires registered two-dimensional bare scans across several weave repeats. [Reproducible profiles and proxy distributions](evidence/prepared-ground/primer-sections.json)

Maor measured another part of the surface spectrum with 20 × 20 µm atomic force microscope scans of acrylic grounds cast on Mylar. One of the rougher grounds averaged 0.695 µm RMS and had isolated filler lumps beside smoother areas. The lateral window is smaller than a normal material cell. The proxy’s 50 µm tooth setting and the weave relief require measurements at their respective scales. [Maor thesis, methods and Figures 25–27](https://qspace.library.queensu.ca/items/c84e2003-f952-417b-9b3c-33d74513a040)

From the repository root, rebuild the paired measurement from the original PDF. [Institutional PDF](https://upcommons.upc.edu/bitstreams/3f9d5e2d-26b2-4a0e-8f6d-04b517c32082/download)

```sh
python3 bench/primer_sections.py ground-interaction.pdf primer-sections.json
```

## Matched surface comparison

Each column in the plate uses the same 3 mm flat, pigment, pressure curve, rotation, seed, light and 550 ms horizontal stroke. Red is charged to 0.86 on the loaded and overpainting passes and 0.20 on the light pass. Overpainting repeats the gesture over the same blue deposit, with a wipe before loading red. The set arm waits 13 open times. Resting flow is disabled for all twelve coupon cases to isolate workability while starting the two overpaint passes with equal free-surface relief. The report records the whole-brush inventory and gross exchange for the last stroke. Heights and optical measurements use a fixed 8.4 × 2.6 mm body region. [Inputs, per-arm measurements and valley/crown results](evidence/prepared-ground/support-trials.json)

| Prepared ground | Paint left on brush, native volume | Gross deposit / pickup, native volume | Mean red / total film, µm | Free-surface 5th–95th percentile span, before → after, µm |
| --- | ---: | ---: | ---: | ---: |
| Loaded red | 2,323.8 → 1,937.2 | 386.5 / 0 | 19.1 / 19.1 | 54.6 → 59.9 |
| Light red | 540.4 → 403.5 | 137.0 / 0 | 5.6 / 5.6 | 54.6 → 57.6 |
| Red over wet blue | 2,323.8 → 2,177.5 | 474.2 / 327.9 | 12.3 / 28.2 | 61.3 → 64.6 |
| Red over set blue | 2,323.8 → 1,921.6 | 402.2 / 0 | 19.7 / 40.3 | 61.3 → 77.5 |

The bare support span in that region was 0 µm on the smooth control, 164.4 µm on raw cotton and 54.6 µm on the prepared proxy. Gross loaded deposits were 390.3, 370.7 and 386.5 native units respectively. On the prepared support the loaded stroke left 20.2 µm over the lowest ground quartile and 17.7 µm over the highest. Direct tip transfer reached 95.8% of sites in the light stroke body. After displacement, every sampled body site contained paint.

**Material gaps and transparency.** A second replay changes only the backing between two neutral reflectances. In the prepared body the loaded stroke retained 22% of the bare backing contrast on average and the light stroke retained 56%. In a fixed 1.5 × 2.6 mm region spanning lift, actual bare area rose from 0.7% to 8.9%. That region includes the narrowing footprint. Wet and set overpainting hid at least 95% of backing contrast on 68% and 89% of body sites. Even among those obscuring sites, final relief remained correlated with the ground (0.89 and 0.71). The optional directional view illuminates the total free surface, including the relief below a fully covering film.

The optional scumble rule makes the distinction important at finer scale. In the third edge-wiped pass on the prepared proxy, every sampled body site held paint at both 50 and 25 µm. At 50 µm the share with a film no thicker than 1 µm rose from 68.4% to 73.6%. At 25 µm it rose from 68.1% to 74.2%. The median backing difference rose slightly in both runs. The broken-looking passages in those windows are variations within a thin film. On the smooth control, this redistribution was much smaller. Using the same paint and inspecting over two different backings verified identical mechanics within each arm. [Backing and thickness measurements](evidence/scumble-relief/backing-and-coverage.json) · [Free-surface lighting](Surface-light.md)

In the normal recovery trial, the same medium wiped gesture lost contact repeatedly on the prepared proxy while tracking continuously on the smooth control. Pressure-driven transport filled the thin lanes on the proxy. A companion replay with pressure off on the third pull exposed 26–29% of the same body window. Actual holes, painted relief and visible light bands can therefore respond differently even with the same starting brush and material. The difference is sensitive to the geometry the tip experiences. The prepared proxy alone cannot establish which response a chosen primer will give. [Contact and registered material comparisons](Normal-recovery.md)

**Physical comparison still needed.** Register bare smooth and primed coupons, weigh the same brush before and after each pass, and repeat these four gestures at controlled speed and normal load. Record the actual commercial batch, preparation, warp direction and mounting. Capture whole marks, native details and wet heights in valleys and over crowns at matched times. Reserve fresh patches before fitting. This comparison can establish whether the effective support retains the right amount of weave through a thin film and whether the loaded body fills it enough. A timed uptake comparison and a stretched-versus-rigid contact test can then establish whether either effect matters at this scale. [Working-surface roadmap](Roadmap.md#the-working-surface-and-the-light-it-returns)

### Test how the surface steers individual tips

The brush already responds to broad grades across the tuft. A temporary kernel also lets each supported tip move down the local transverse slope of the firm surface. It averages across the tip and subtracts the wider grade so the new term responds to relief at the tip's scale. The change resolves contact again at the shifted position, with the same paint transfer rules and thin-film pressure sampling in all arms. The two sensitivities, 0.6 and 3.0 mm of displacement per unit slope and normalized indentation before the flex and footprint limits, are trial settings. A manufactured ripple reversed the direction of the shift when mirrored. At matched indentation the shift stayed the same after raising the whole surface. The flat control gave effectively zero tip motion from the new term.

![Whole strokes and native late details from a firm wipe, an even wipe and a full charge on modeled prepared ground](evidence/individual-tip-relief/Individual-tip-relief.png)

| Working-surface test | What the individual slope changed |
| --- | --- |
| Loaded turn and lift | At the lower sensitivity fewer of the strongest-color sites remained connected for a brush width in the late body. The connected share fell from 61–79% to 52–70% across the three samplings, while the body stayed covered. |
| Firm wipe and two later pulls | The lower sensitivity shifted the 99th percentile of supported tip positions by about 0.056 mm. The thick late tracks stayed connected. With five times the sensitivity, some of the tracks narrowed and the two later marks lost paint. |
| Light wipe | The prepared late body's 99th-percentile wet thickness stayed under 1.9 µm. The range of long visible tracks changed little. |
| Tagged wet crossing | The larger response reduced blue pickup by 11–12%, pressure relocation by 18–19%, and blue on the second clean print by 14–15%. The lower response kept each blue pickup and print within 1.5% of the control. |
| Three narrower pulls over the water in *Thaw at Dusk II* | After the third stroke the lower response changed fewer than 0.2% of pixels in the native crop by more than five RGB codes, at either movement step. The larger response visibly shifted some thin edges. |

The coupon replays compare 50 and 25 µm material cells and a halved movement step, with neighboring contacts overlapping. The color comparison measures paths through the strongest quartile of ground-subtracted blue within each sampled late band. The material readout separately checks actual gaps, thickness and direct versus final tracks. The painted comparison starts from the same accumulated state after stroke 100 and uses three strokes from the same charge. [Coupon traces and material readouts](evidence/individual-tip-relief/coupons.json) · [Wet crossing and both prints](evidence/individual-tip-relief/Crossing.png) · [Wet paint and pigment receipts](evidence/individual-tip-relief/wet.json) · [Painted passage](evidence/individual-tip-relief/Three-narrow-pulls.png) · [Painted passage receipts](evidence/individual-tip-relief/painting.json)

**Keep oil-fast for painting.** Local slope changed the loaded grooves in the coupon. The depleted tracks stayed thin and continuous, and the painted passage looked much the same. A useful follow-up is to measure whether particular tips pause against the surface and release during travel. Track their positions through a turn and unloading at two speeds on the same registered ground and smooth control. Compare where contact resumes with the height laid there. [Timing and capture procedure](Registered-capture.md#locate-the-first-break-in-a-thick-track)

Run the comparison from the repository root with NumPy and Pillow.

```sh
PYTHONPATH=engine:bench python3 bench/local_tip_relief.py coupons /tmp/bristle-tip-relief
PYTHONPATH=engine:bench python3 bench/local_tip_relief.py wet /tmp/bristle-tip-relief
PYTHONPATH=engine:bench python3 bench/local_tip_relief.py painting /tmp/bristle-tip-relief
```

## How the mounting changes approach and relief

Del Sette and colleagues advanced a rear probe by 1 and 2 mm on a historical stretched canvas and saw maximum changes of about 0.9 and 1.5 mm on the front. They measured the moving surface relative to references fixed to the stretcher. Iaccarino Idelson also records force and deflection together and reports a stiffer response near the perimeter. These measurements establish a separate contribution from the moving support. The deflection of an artist’s primed canvas under this flat brush still needs its own force and motion readings. [Published maps in Figure 7](https://doi.org/10.1186/s40494-017-0135-4) · [Force and displacement apparatus](https://www.antonioiaccarinoidelson.com/research-project/paintings-mechanical-response-to-an-out-of-plane-force/)

In a simulation, the same ferrule path loses 25 or 75 µm of normal approach at the 0.60 pressure command. The imposed loss grows in proportion to the command and vanishes at release. These are sensitivity inputs for the existing 500 µm approach range. Each clean case uses one charge for three pulls with fixed timing, angle and ground. In the wet case both prints land at their original approaches after the changed crossing.

| Prepared control at 50 µm material pitch | Rigid | 25 µm movement | 75 µm movement |
| --- | ---: | ---: | ---: |
| First loaded deposit, native volume | 802.69 | 769.46 | 689.64 |
| Third light deposit, native volume | 9.20 | 8.84 | 9.57 |
| New film at least 1 µm deep on the third light pull, mm² | 1.84 | 1.25 | 0.70 |
| Gross pressure relocation in the wet crossing, native volume | 97.08 | 82.51 | 54.03 |
| First and second receiver blue, native volume | 20.51 / 7.37 | 21.65 / 7.75 | 30.96 / 11.01 |

The 75 µm arm left a little more paint on the third light pull and reduced the area of its substantial tracks by 62%. The same trend held at 25 µm grid pitch and on smooth support. Blue pickup grew from 72.88 to 99.68 units in the wet crossing. The genuinely set donor gave zero blue pickup and zero on both prints throughout. A change in effective approach can therefore alter both the depleted mark and the next two landings. [Matched physical widths, two surfaces, wet and set donors and balance checks](evidence/support-motion/sensitivity.json)

![Three pulls from one light charge at three effective approaches](evidence/support-motion/Light-pulls.png)

Motion also affects the height measurement itself. Across the frozen crossing’s 3.15 mm² front band, a mean vertical error of 0.208 µm equals the full 0.657 nL relief that oil-fast predicts. A mean error of 0.015 µm equals the difference between oil-fast and the swept-pressure trial there. Those are band-average errors. Estimate support motion at the same time as the wet scan before using those small differences to select a solver. The scorer now subtracts an independently supplied support-motion field on the shared valid area. A manufactured scan with partial overlap recovers a known −40 µm film change beneath two different amounts of downward cloth motion. [Band sensitivity](evidence/support-motion/sensitivity.json) · [Manufactured comparison](evidence/support-motion/registered-control.json) · [Capture fields](Registered-capture.md#compare-moving-wet-relief-ahead-of-and-beside-the-brush)

Use oil-fast for painting. For the first physical comparison, rigidly backing the primed coupon and matching it to a smooth control isolates the surface preparation. On a repeat with the same preparation stretched, record ferrule height, normal force and local support motion together. Compare equal handle travel and equal measured force to tell whether a correction to effective approach is enough. The model still needs a bare prepared height map across several weave repeats.

```sh
python3 bench/support_motion.py /tmp/bristle-support-motion
python3 outputs/paint-physics/bench/successive_pull_checks.py
```

## How a thick coat changes the ground pattern

Duivenvoorden and colleagues imaged a smalt oil drawdown on sized linen with a glue–chalk ground and an intermediate reactive oil layer. The nominal wet application was 50 µm for the intermediate coat and 100 µm for the smalt coat. Figure 9 begins 10 days after the topcoat was applied. I traced the air boundary and the upper edge of the chalk scattering band over 3.5 mm, using the printed ruler, the stated vertical stretch, and 25 and 50 µm averaged samples. A sectional microscope image in the supplement helps identify the chalk boundary. [Study methods and Figure 9](https://pure.uva.nl/ws/files/260457398/s40494-025-01583-4.pdf) · [Supplement, Figures S12–S13](https://media.springernature.com/original/springer-static/esm/art%3A10.1038%2Fs40494-025-01583-4/MediaObjects/40494_2025_1583_MOESM1_ESM.pdf)

![The upper paint surface and buried chalk profile, with amplitudes and aligned relief measured on the same section](evidence/coat-relief/OCT-profile.png)

At the first Figure 9 time point, the thickness between the traced boundaries averaged 91.5 µm. After removing tilt, the paint surface had 19.7 µm RMS relief over a ground with 18.5 µm RMS. Within wavelengths from 0.5 to 1.4 mm, the part of the painted relief aligned with the ground was 0.38 times the ground amplitude. A gain of one would carry that band through at full amplitude. Across the panels and edge-detection settings this gain was 0.24–0.39. The supplementary line gave about 0.12 in that band and 0.68 at wavelengths over 1.4 mm. The two inferred thicknesses beside marked arrows on that line differed from the annotated readings by 8 and 30 µm. Read the estimates at the scale of the ground folds. The main figure deliberately includes protrusions, and its four times revisit one nominal line. Independent specimen variation and wet leveling rates remain unmeasured. [Paired profiles, ruler calibration and detector sensitivity](evidence/coat-relief/oct.json)

### Fill lower receiving sites during the pull

The trial keeps the direct transfer request per bristle and contact event. Within that footprint it favors lower reachable sites when the hair is firmly in contact and has a substantial paint charge. The relative preference decays over 20 µm of height difference. The engine still debits the paint from the brush, and the usual pickup, flank and pressure routes operate. The two versions read either the evolving free surface or the surface just before the pass. A third version buffers the same requests and gives every site its original weight. [Benchmark implementation](../../bench/coat_relief.py)

| Prepared 50 µm body | Oil-fast height span | Favor lower current sites | Favor lower original sites | Mean paint in all three |
| --- | ---: | ---: | ---: | ---: |
| Loaded | 58.28 µm | 45.41 µm | 48.64 µm | 18.84–18.90 µm |
| Wet overpaint | 60.37 µm | 50.47 µm | 49.71 µm | 30.02–30.08 µm |

The span covers the 5th to 95th percentiles. On the prepared ground, the loaded coat retained about 12% of backing contrast and the overpaint about 0.24% at matched thickness. Both bodies were covered throughout. With evolving-height weighting, the light passage still transmitted about 47% and had about 5% true gaps in the lift window. Buffering alone changed the prepared height spans by less than 0.03 µm at 50 µm pitch. Using the original surface preserved the brush's loaded relief on smooth ground within 0.1 µm at both pitches. Using the evolving surface lowered that relief by 3.8–4.6 µm. The smoother prepared body is a material change visible under the same lamp. [All loaded, light and overpainted controls](evidence/coat-relief/coupons.json) · [Transfer order and original-surface controls](evidence/coat-relief/order.json)

![Matched raking views of the loaded, light and overpainted pulls across smooth, modeled prepared and extruded chalk-section controls](evidence/coat-relief/coupons.png)

To compare at a similar total thickness, the bench extruded the first measured chalk line across the stroke and repeated the cloth-side profile by reflection. Five loaded coats separated by simulated setting reached 90–91 µm. The ground-aligned gain from 0.5 to 1.4 mm was 1.06 in oil-fast and 0.49 when delivery favored lower original sites at 50 µm pitch. The gain at 25 µm was 1.07 and 0.51. The original-site rule also reduced the aligned 150–500 µm component to 0.02–0.06 while leaving longer undulations largely in place. The prepared width and thickness therefore both matter. The physical drawdown and repeatedly brushed numerical strip have different histories. The comparison bounds the shape of the response and leaves the wet material settings open. [Matched-thickness series](evidence/coat-relief/stack.json)

Using the original receiving surface kept the crossing's blue pickup, pressure displacement and both receiver doses within 0.32% of oil-fast at the three tested samplings. In a held-out Thaw II passage with three marks from one charge, up to 1.6% of the native side-lit crop pixels changed by five or more RGB levels. The original-surface rule better preserved the brush's own relief on smooth, loaded marks. Compare registered wet height immediately after release and at selected rest times on the target canvas before adopting it. [Crossing and receiver controls](evidence/coat-relief/wet.json) · [Held-out painting](evidence/coat-relief/Thaw-side-light.png) · [Physical capture procedure](Registered-capture.md#one-physical-comparison)

Run in the bench environment with the paper and supplement from the links above.

```sh
PYTHONPATH=engine python3 bench/oil_ground_profiles.py /tmp/article.pdf /tmp/oct.json --supplement /tmp/supplement.pdf --plot /tmp/OCT-profile.png
PYTHONPATH=engine python3 bench/coat_relief.py coupons /tmp/relief-coupons --profile /tmp/oct.json
PYTHONPATH=engine python3 bench/coat_relief.py order /tmp/relief-order --profile /tmp/oct.json
PYTHONPATH=engine python3 bench/coat_relief.py stack /tmp/relief-stack --profile /tmp/oct.json
PYTHONPATH=engine python3 bench/coat_relief.py wet /tmp/relief-wet
PYTHONPATH=engine python3 bench/coat_relief.py painting /tmp/relief-painting
```

### Try the saved relief-fill option

Export a blank oil-fast journal, set `canvas.ground_map.tip_transfer` to `"fill_relief"` in the JSON, and use `serve --study` to start a new journal from it. The study and its forks retain the option and the rest of the support settings. Use oil-fast for general painting. The 20 µm scale and the paint-load response are empirical settings. [Save a new painting from a study](../../README.md#edit-a-stroke)

The engine remembers the surface before the gesture in small tiles. It captures a tile before pressure, pickup or delivery can change it and uses those heights through every lift and re-entry in the action. If resting capillary flow is enabled, it captures the whole grid because paint may move ahead of the brush. The tiled and whole-grid controls matched RGB, free height, ordered paint and brush inventory across 30 checked strokes. These included two material pitches, half-size movement steps, wet crossing and two receiver prints, and motion with a lift and a rest-flow case. The option kept matching appearance and material through a journal fork, standalone export and the first edit after restoring a checkpoint. [Snapshot replay](evidence/coat-relief/snapshot.json) · [Journal checks](evidence/coat-relief/compatibility.json)

On a 2,400 × 2,400 canvas, 15 Thaw II strokes over the same existing paint took 2.18–2.20 s with tiles and 2.41 s with the whole-canvas snapshot. Oil-fast took 2.20–2.45 s across the two runs. The timer covers the passage's paint actions, with setup and image export outside the interval. The snapshot held 0.42 MiB in tiles or 22 MiB for the whole grid. Overall process peaks ranged from 1.16 to 1.22 GiB. The two snapshot methods gave identical results. Between oil-fast and fill, 1.6% of the native detail differed by at least five RGB levels under the same side light. [Full-size workload and matched settings](evidence/coat-relief/workload.json)

![Native details from the same Thaw II passage with oil-fast and relief fill](evidence/coat-relief/Painted-detail.png)

```sh
PYTHONPATH=engine python3 bench/coat_relief.py snapshot /tmp/relief-snapshot
PYTHONPATH=engine python3 bench/coat_relief_workload.py /tmp/relief-workload
```

### Fill valleys and scumble from one charge

A temporary kernel tries both receiving rules at each tip. It subtracts the weaker preference from the stronger one. A loaded tip can favor low sites on the surface as it stood before the stroke. A lightly supplied tip can favor rises in the firm surface. The weighted requests keep the same total before the brush's finite stores and transfer limits apply. Each arm uses the ordinary oil-fast pressure solver. [Trial and measurements](../../bench/combined_relief.py)

Five pulls shared a single charge. On the full-charge sequence, 91% of the first pull's direct deposit used the valley rule. The second used the crest rule for 84%, and the last three used it for at least 93%. Across 50 and 25 µm cells and a halved motion step, no pull on the modeled primer changed gross delivery by more than 0.4%. On the second pull, the share of strongest-color sites connecting for a brush width fell from 59–70% to 34–45%. At the firmer fourth landing it rose from 29–42% to 52–76%. The fourth pull let more of the light backing show at essentially the same mean film thickness. The same loaded sequence changed little on smooth ground. [Whole marks and native crops](evidence/combined-relief/loaded.png) · [Full-charge counts, gaps, thickness and backing](evidence/combined-relief/loaded.json) · [Partial charge](evidence/combined-relief/partial.json) · [Smooth control](evidence/combined-relief/smooth.json)

On four measured patches of finished oil relief, the combination reduced the simulated loaded stroke's free-surface span by 6–13 µm at 50 µm pitch. It increased the light pass's remaining backing contrast by 3.5–5.1 percentage points. On the smooth control the same contrast changed by less than one percentage point. Relief also changed on the smooth panel after a prior coat. The four scan windows represent spatial variation across one aged painting. Repeat variation in the wet marks remains unmeasured. [Scan provenance](Measured-underpaint.md) · [Loaded, light, wet and set comparisons at both pitches](evidence/combined-relief/measured.json)

Wet pickup and blue on both receiver prints stayed within 0.4% of oil-fast. At the registered time during the crossing, total pressure relocation in each of the front and side bands stayed within 1%. The first receiver print developed pale flecks. Across the three samplings they occupied 9.1–10.2% of the fixed body crop and still contained paint. Direct transfer left about 6.6 µm less paint at those sites, and pressure moved a small amount back. Relief fill alone gave the same pattern. Scumbling alone changed at most one sampled site by that criterion. A pale site had less than 40% remaining backing contrast with oil-fast and at least five percentage points more with the candidate. [Crossing and both prints](evidence/combined-relief/Wet-crossing.png) · [Fixed-crop backing and material readouts](evidence/combined-relief/receiver_detail.json) · [Timed pressure bands](evidence/combined-relief/timed_relief.json)

Limiting the valley preference left each site with at least 75% of its original direct request before transfer limits. Pale flecks fell to 0.6–0.9% of the print crop at all three samplings. The second pull kept its shorter color tracks. The loaded relief span still fell by 2.4–4.5 µm on the four scanned surfaces at 50 µm. Wet pickup and both prints stayed within 0.4% of oil-fast, and total pressure relocation in each timed band stayed within 0.1%. The cap is a sensitivity control. A wet-height and backing comparison on the chosen prepared ground would show how much redistribution a loaded passage can tolerate.

**Keep oil-fast for painting.** The combined rule and capped version each went through ten successive narrow-brush strokes over existing paint in *Thaw at Dusk II*. The long bands and similar endings persisted at native size. The capped version changed fewer than 0.5% of the final crop's pixels by more than five RGB codes at either movement step. The coupon effects still need confirmation on a prepared panel with documented relief, film thickness and backing. [Native painting comparison](evidence/combined-relief/Painting-passage.png) · [Paint and pickup by stroke](evidence/combined-relief/painting.json)

Run these from the repository root with NumPy, Pillow and FFmpeg for the measured scan.

```sh
for comparison in loaded partial smooth wet timed_relief receiver_detail painting measured
do
  PYTHONPATH=engine:bench python3 bench/combined_relief.py "$comparison" /tmp/bristle-combined-relief
done
```

### Compare the same surface at release and after rest

The registered scan readout separates the part of the wet surface that follows the bare weave from the height variation that falls elsewhere. I ran the same loaded model stroke with both transfer rules on the prepared proxy and the smooth control. Both arms used the same experimental capillary settings during the stroke and through a three-second rest. The reported patch is 3.5 × 1.8 mm at 50 µm material pitch. An exposed witness stayed bare at both times. [Registered scan readout](Registered-capture.md#measure-how-much-of-the-ground-pattern-survives)

| Modeled prepared ground, horizontal wavelengths | Oil transfer at release | Oil transfer after 3 s | Relief fill at release | Relief fill after 3 s |
| --- | ---: | ---: | ---: | ---: |
| Ground-aligned gain at 0.15–0.50 mm | 0.88 | 0.63 | 0.64 | 0.56 |
| Ground-aligned gain at 0.50–1.40 mm | 0.99 | 0.94 | 0.75 | 0.74 |

In the short band, the usual transfer reached about the same gain after rest that relief fill already had at release. The longer ground folds retained a larger difference after rest. On smooth ground there was no ground-aligned gain to score. The short-band painted relief decreased from about 1.09 to 0.50 µm RMS with both rules. The total paint remained on the canvas. Use scans of a real prepared coupon at both times to distinguish deposition from leveling. The time course here comes from assumed material settings. [Both modeled surfaces, bands and rest measurements](evidence/coat-relief/registered-predictions.json)

```sh
PYTHONPATH=engine:outputs/paint-physics/bench python3 bench/coat_relief.py registered /tmp/relief-registered
```

## Import a measured support

Export a blank oil-fast journal and supply a bare height raster in micrometres. The packed study embeds the heights and saves their physical pitch and datum with the painting. It keeps the exported brush, contact sampling, tip transfer and pressure solver. The scan and canvas must cover the same physical rectangle. At the starter's 0.05 mm material pitch, this example takes a 30 × 15 mm scan. The indentation and paint-depth values shown are the starter's modeled settings. [Import tool](../flat-oil-ground/bench/pack_ground.py)

```sh
python3 paint.py serve template.sqlite --oil-fast </dev/null
python3 paint.py export template.sqlite template.json
python3 outputs/flat-oil-ground/bench/pack_ground.py template.json bare-um.npy registered.json \
  --current --sample-id prepared-coupon-01 --pitch-mm 0.05 0.05 --mm-per-unit 0.2 \
  --datum-um 0 --full-indent-um 500 --paint-unit-um 40
python3 paint.py serve registered.sqlite --study registered.json
```

A 15 × 15 mm journal using the digitized bare cotton replayed a loaded pass, a light pass and a wet crossing after the original raster was moved away. The journal and standalone export produced the same pixels. For a physical comparison, collect the bare prepared surface and the wet film on registered patches. Werner and colleagues report an 80 µm point spacing and saved linen meshes. The article supplies images of the scans. The published views support footprint comparison, while the registered height grid and paired wet measurements for the chosen ground are still needed. [Cotton control](../flat-oil-ground/README.md) · [Linen scanning and figures](https://reference-global.com/article/10.2478/ama-2025-0050?tab=article)

New oil-fast journals save `surface_response: "local_relief"` in the ground. The importer preserves this setting along with the original light and material controls. Moving the brush and ground together in the numerical check left the decoded pressure-crossing marks identical. The correction gives the same transfer response to equivalent input geometry when assessing a measured support. [Height-reference and matched painted-surface checks](Surface-response.md)

Four measured regions of finished oil on canvas paper now exercise the same importer and the current loaded, light, wet and set controls. After two simulated passes, an almost hiding coat can still follow the solid relief underneath. The light endings reveal more true gaps at finer material sampling. These scans supply solid receiving geometry. A registered scan of the exposed primer is the corresponding input for the prepared-canvas test. [Native comparisons and scan format](Measured-underpaint.md)
