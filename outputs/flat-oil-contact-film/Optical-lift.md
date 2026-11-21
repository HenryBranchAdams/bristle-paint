# Where the flat leaves too little visible paint

The current renderer leaves 45.3% of the sampled stroke endings pale. The corresponding figure in thirteen scanned red-over-blue oil strokes is 11.6%. Changing how light passes through the deposited paint raised the simulated figure to 47.1%. On the long pull below, the real flat leaves a continuous red band where both digital replays leave a few threads. The current color rendering remains the default. [Saved stroke](evidence/wet-crossing-14.json) · [RealBrush archive and acquisition method](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

![Two registered oil lifts, their engine replays, and the same digital deposit viewed on dark and light ground](Lift-and-backing.png)

## How much ground shows through

The headless tool replays the gesture on a dark and a light neutral ground. It checks the deposited volume, donor paint, mobile and bound stocks, bristle inventories and whole-canvas ledger across both runs. It records each coated and bare backing under the same relief light. The first output is the dark-to-light luminance ratio. The second divides the coated backing difference by the local bare difference in linear light. A value of one on the second map means that the full brightness difference between the backings survives. Zero denominators produce NaN. [Public observer](agent/backings.py) · [Paired images, material and optical arrays for study 14](evidence/optical-lift/crossing-14-backings.zip)

The comparisons follow the last 9% of the recorded path in the central 60% of brush width, past the original blue stripe. A sample is pale when its strongest RGB difference from local paper is below 12% of the reference paint contrast. Each mark has equal weight. Existing paint occupies most of the simulated pale region. Pale samples retain 96.8% of backing contrast and visible samples retain 60.2%. The corresponding per-mark median depths average 0.00252 and 0.0904 engine units. In a limiting calculation that turns every occupied cell black, 1.15% of all sampled endings still have visible scanned paint beyond the simulated footprint. That extreme establishes a geometric limit. It supplies no pigment calibration. [Protocol](bench/lift-photometry.json) · [Material and brightness by stroke](evidence/optical-lift/registered-2x.json)

| Reading on 13 crossings at 2× | Scanned oil | Current engine | Trial optics |
| --- | ---: | ---: | ---: |
| Pale lift samples | 11.6% | 45.3% | 47.1% |
| Mean visible blue, 0.125–1 brush widths past the stripe | 0.400 | 0.389 | 0.324 |
| Mean visible blue, 1–2 brush widths past the stripe | 0.333 | 0.226 | 0.239 |
| Mean absolute per-sample blue error, near / far | — | 0.184 / 0.186 | 0.179 / 0.175 |

The trial projects each deposited layer using three-band Kubelka–Munk absorption and scattering. The source paint codes, layer order, native thickness, camera and relief light are fixed. A single optical rate was fitted on exposed pure blue from eight earlier development scans. The fitted value was 5.99 per native depth unit. The receiving strokes were excluded from this fit. They were previously inspected for other engineering work. On the three designated cases, pale endings also increased at 1× and 4×. A fresh documented brush trial is still required to establish physical prediction. [Development fit](evidence/optical-lift/blue-development.json) · [All 13 crossings](evidence/optical-lift/blue-fit-held-2x.json) · [Three cases at 1×](evidence/optical-lift/blue-fit-held-1x.json) · [Same three at 4×](evidence/optical-lift/blue-fit-held-4x.json)

Across the same three designated gestures the current pale fraction is 39.3%, 40.5% and 40.7% at 1×, 2× and 4×. The trial gives 42.3%, 42.8% and 42.7% against 25.0% in those three photographs. The camera stays fixed across simulation scales. Finer cells leave the long pull visibly weak.

## What a slower lift changes

The pressure, path, loaded brush and every bristle store match exactly up to the last full-pressure pose. Only the subsequent elapsed times change. In the ordinary replay the brush reaches that pose holding an average of 440 native paint units, prints 74.8 and lifts away holding 365. Four times as long to lift raises the printed volume to 89.0 and reduces the pale fraction to 43.4%. A fourfold quicker lift prints 60.1 and leaves 49.7% pale. Gross print and pickup are recorded separately. These are reproducible simulator inventories. The original artist’s pressures, loads and timing were not captured in the scans. [All 39 lift traces](evidence/optical-lift/lift-inventories.json)

The amount available at release differs sharply across marks. Studies 25, 26 and 27 reach the release with only 61, 29 and 92 units. Study 27 prints about 24 of those units over the lift. Its scanned ending has no pale samples, compared with 78% in the current engine. Other marks begin the lift with several hundred units. The next mechanical comparison should track what a bristle spends per unit travel and what it can deliver from its tip and belly when pressure falls. Fix the initial charge, then check both the long pull and the independent sequence of four robot strokes from one initial charge. [Per-stroke results](evidence/optical-lift/blue-fit-held-2x.json) · [Four physical robot strokes from one load](../paint-physics/Flat-brush-trials.md#four-successive-real-strokes-from-one-load)

All thirteen red brushes start with about 5,826 native volume units. The transfer events show aggregate paint left on the brush at each distance, including blue picked up along the way. After half the path, study 14 still holds 47% of its starting amount. Long pulls 25, 26 and 27 hold 13%, 9% and 20%. Three quarters of the way along, those long pulls have only 2.3%, 1.2% and 4.0% left. This identifies when to weigh interrupted real pulls and where a change to bristle delivery must first make a difference. [Per-segment discharge and pickup](evidence/optical-lift/lift-inventories.json)

The scanned marks also show *when* the paper begins to appear. The table counts pale samples in the central band, excluding the original blue stripe. All thirteen strokes contribute to each interval with equal weight. By 75–91% of travel, about a quarter of simulated samples are pale, while the corresponding scanned band is still almost continuously painted. [Registered readings by distance and stroke](evidence/optical-lift/blue-fit-held-2x.json)

| Fraction of red path traversed | Scanned oil pale | Current engine pale | Trial optics pale |
| --- | ---: | ---: | ---: |
| 0–25% | 2.7% | 3.7% | 4.0% |
| 25–50% | 0.0% | 0.7% | 0.8% |
| 50–75% | 0.0% | 8.4% | 9.2% |
| 75–91% | 0.1% | 24.7% | 26.7% |
| 91–100% | 11.6% | 45.3% | 47.1% |

## Independent optical measurements

H. D. Bruce’s Table 2 gives both dry film thickness and measured brightness ratio on backings of 5.3% and 75% reflectance. The transcription includes all 48 observations for five separate formulations. The fit used alternate interior thickness groups from each formulation and reserved both extremes. Across 27 reserved observations, the equal-weight mean of the five within-formulation RMS errors was 0.0200 for the neutral version of the current renderer, 0.0118 for the two-flux model and 0.0144 for Bruce’s one-parameter rule. Bruce’s rule had the lowest error on four of the five individual formulations. These measurements test hiding in dried coatings. They supply neither the spectrum nor the wet thickness of the oil in the crossing photographs. [Original measurements, Table 2 on printed page 182](https://nvlpubs.nist.gov/nistpubs/nbstechnologic/nbstechnologicpaperT306.pdf) · [Transcribed observations](bench/bruce-films.csv) · [Fits and reserved predictions](evidence/optical-lift/measured-hiding.json)

For a separate instrument check, 29 Delft dry paint and backing pairs have measured spectral reflectances. The brightness ratio computed from 8-bit D65 RGB differed from direct spectral luminance integration by an average of 0.00374 and a maximum of 0.00936. The mean absolute difference in the normalized backing response was 0.00186. [Delft authors’ tools and data index](https://github.com/rubenwiersma/painting_tools) · [Comparison by specimen](evidence/optical-lift/delft-instrument.json)

## Replay and measurement

Run these commands from this directory. The first writes the images and float32 fields to a portable ZIP. The optional palette in the second command selects the optical trial. The normal render command and the saved journal preserve the preferred colors. The benchmark scripts require NumPy and Pillow. The headless tool itself uses Python’s standard library and its bundled native brush.

```sh
python3 agent/paint.py backings evidence/wet-crossing-14.json /tmp/backings.zip --at 4 --crop 48 48 512 704
python3 agent/paint.py render evidence/wet-crossing-14.json /tmp/trial.png --film-palette evidence/optical-lift/blue-fit-palette.json
python3 bench/trial_photometry.py evidence/receivers/2x/design.json evidence/receivers/2x/prediction.zip /tmp/weighed-optics.json
```

An agent can also send `{"op":"backings","at":4,"crop":[48,48,512,704]}` to the live journal. Bulk and journal observations produce identical ZIP bytes, including at the same historical revision in a fork. A separate vectorized film calculation reproduces every RGB value in the registered optical trial. The three saved artist swatches reproduce byte for byte with ordinary rendering. [Public controls](evidence/optical-lift/public-checks.json)

The two-backing observer replays the A–F controls, including dry depletion by 15 mm segments, wet, thinly coated and wiped receiver landings, and the entire wet height field after 60 seconds. The joined prediction also records optical readings on the original straight release and the two separately weighed synthetic receiving coupons. The 2× example contains 1.118 and 0.482 mg of tagged paint at the first and second landings. These are numerical checks with manufactured inputs. The physical test still needs tared coupons, wet relief and a donor assay on the same brush, oil batch and primed ground. [1× gestures](evidence/optical-lift/gestures-1x.json) · [2× gestures](evidence/optical-lift/gestures-2x.json) · [4× gestures](evidence/optical-lift/gestures-4x.json) · [Joined 2× prediction and optics](evidence/optical-lift/joined-2x.json) · [Physical capture procedure](../paint-physics/Registered-capture.md)
