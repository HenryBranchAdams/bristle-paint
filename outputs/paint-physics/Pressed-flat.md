# A loaded press, a slow drift and a moving flick

The recommended flat now treats a drifting hold continuously as the handle approaches a standstill. An earlier replay lost 30% of its held deposit when the handle moved 0.00001 pixel. With the contact clock, the two deposits agree to 0.00001 native volume units. The improvement is in numerical behavior and agent control. Matching the body and broken tracks of a real oil flick remains open. [Recommended artist study](../../studies/contact-clock-flat.json) · [Hold measurements on both supports](evidence/press-impression/hold-clock.json)

## What the brush leaves while pressed

The earlier sampler establishes what triggered the investigation. One 50-pixel flat presses at a fixed position for 100 ms, holds at 0.76 pressure for 330 ms and lifts over 132 ms. One branch withdraws vertically. The other follows the estimated filmed movement after the hold. Both branches start withdrawal with matching hashes of the paint field and brush stocks. Two clean landings follow with no reload. All volumes below are native engine units. [Phase, transfer-route and brush ledgers for 48 sequences](evidence/press-impression/impressions.json)

| Prepared proxy | After press | After hold | After vertical lift | After moving flick |
| --- | ---: | ---: | ---: | ---: |
| 86% charge | 5.44 | 8.65 | 10.31 | 71.77 |
| 20% charge | 1.62 | 2.52 | 2.77 | 33.90 |

![The same two loads at full pressure, after the hold, after a vertical withdrawal and after a moving flick](evidence/press-impression/Press-and-flick.png)

On wet blue, the lightly loaded flat had picked up more than it deposited by the end of the hold, a net change on the canvas of −2.05. After the moving flick the brush held 24.22 units of donor blue and delivered 4.19 and 2.96 to its clean prints. At heavy load those prints held 4.72 and 2.70. The original filmed trajectory also drifts four pixels before withdrawal. Separate runs preserve that travel. The physical footage conceals the surface beneath the tuft during the press.

## A numerical discontinuity at near-zero speed

The old solver took time steps on a stationary wet contact. A nonzero drift could switch it to spatial stepping and leave just one update during the hold. A second discontinuity occurred when the solver assigned a sliding direction. That direction could invoke the full lateral bristle lag for very little motion. Keeping the clock alone with an unbounded unit-direction response produced 17.89 units at 0.01 pixel of drift, against 8.71 at rest.

The new `pose_sampling` value `contact_clock` bounds a contact step by both swept distance and elapsed time. For a slow segment the temporal step starts at 12.5 ms and grows as the brush settles. Each step advances the correct fraction of handle motion. In the low-speed limit the drag offset is bounded by speed times the tip’s settling time. The 61 ms effective time follows from the existing per-step spring response at the nominal settling cadence. It is an assumed response of this simulated brush. This bound applies to the local probe of the surface, the actual tip target and the lateral drive on a bundle. The brush’s fully sliding deflection still bounds the high-speed response. [Time-only and fourfold geometric controls](evidence/press-impression/integration.json)

| Drift in a 330 ms loaded hold on the prepared proxy | Previous held deposit | Recommended held deposit |
| --- | ---: | ---: |
| 0 px | 8.65418 | 8.70928 |
| 0.00001 px | 6.05620 | 8.70929 |
| 0.01 px | 7.59123 | 8.70888 |
| 0.10 px | 7.53977 | 8.72186 |
| 3 px | 7.70710 | 12.24696 |

For a 0.00001-pixel drift over wet blue, the recommended brush’s two donor prints agree with its stationary control within 0.000002 units each. The same continuity survives fourfold geometric refinement. Absolute deposition still depends on sampling. The prepared moving flick at zero drift left 71.85 units at ordinary spacing and 78.44 at the finer spacing. The accelerated clock took 169 observed samples for an hour-long near-stationary test without resting flow. [Wet and bare comparisons](evidence/press-impression/hold-clock.json) · [Public regression](evidence/press-impression/verification.json)

The five-stroke artist sequence produced the same final image under both settings and carried blue through the red crossing and the three subsequent strokes. Enabling the new setting separately on the older loaded and dry controls gave identical decoded images. The old crossing changed by one code level in one pixel with the setting enabled. The strict historical replay suite passed with original settings. A separately executed 49-action journal from commit 07b9ca1 reopened and forked under the new engine with its original history digest and zero decoded-pixel differences. [Whole-stroke integration](evidence/press-impression/integration.json) · [Previous journal replay](evidence/press-impression/preceding-journal.json)

## What the oil footage reveals

Six central strips span the first filmed flick from body to lower edge. Each strip is 21 pixels across and five pixels deep. The orange of the tuft distinguishes it from the pale deposit. After the tuft appears, two successive frames below a fixed red-minus-blue threshold identify when a strip clears. Results include three threshold choices and exact source-frame timestamps. Frame measurements follow each strip’s brightness and color change relative to unpainted ground along the observed paint-color direction. A contrast of 1 is the sampled loaded color. [Video and brush demonstration](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Readings from the six strips](evidence/press-impression/film-reveal.json)

At rows 45, 55, 65 and 75, the first clear view already showed 95–100% of the contrast measured at 5.40 s. In the 86% replay the central strip at row 45 had zero material at the end of the hold. It acquired more than 99% of its final local thickness by 496 ms, during the moving release. Its final contrast was 0.65 against 1.04 in the film. Row 85 was less stable in the footage. At its first clear frame it showed 79% of its later contrast. Lighting, shadow and compression can change those readings. The painted surface first becomes visible after the tuft passes, so these images cannot measure transfer under the stationary brush or identify the actual pressure schedule.

![The oil mark emerging from under the moving tuft, with the two simulated charges and the normal-contact and later-lift experiments](evidence/press-impression/Visible-after-contact.png)

**Growing contact area.** The first-contact rule gives each new hair a short sliding distance. Two experimental kernels either remove that distance or replace it with paint exchange over the increase in the wetted area of a rounded tip. A half split of the exterior film, a radius-deep tip and a wetted length of one brush width are assumptions. The moving and separating mechanisms downstream stay active. The wet-panel and brush inventories evolve on every increment. Reversing tip order, splitting motion into 1, 4 or 16 steps, two coincident tips and a genuinely set film are covered by 72 isolated controls. A repeated stationary endpoint transfers zero through the advancing-area mechanism. The analytic weighted area is π/2 for one unit tip and 3π/4 for two coincident tips sharing the bed. [Footprint controls](evidence/press-impression/arrival-controls.json)

The three loaded prepared presses left 5.44, 4.56 and 6.46 units respectively at full pressure. After the moving flick they left 71.77, 71.24 and 72.49. Altering how much paint enters on the initial press did little for the deficient body farther down the flick. Over wet blue the growing-face trial carried 12.24 units to lift and printed 4.79 and 2.73. Refining the movement took pickup at lift to 14.36 units. The advancing-area rule stays in the research harness. [Contact forks, both prints and mass balance](evidence/press-impression/arrival.json)

**Time spent moving.** With the new recommended sampler, the same simulated brush and canvas were held fixed through 430 ms. Changing only the duration after that point from 66 to 132 to 264 ms increased the loaded smooth flick’s deposit from 56.73 to 78.32 to 104.85. Slower motion brought the six central strips closer to the photographed colors. Their mean absolute contrast error fell from 0.385 to 0.248 to 0.174. At the same time faint-width error grew from 18.9 to 22.4 to 26.1 pixels. The second clean print received 92.89, 91.93 and 90.75 units. These are responses to a controlled simulation input. The footage has one observed motion. [Speed, width and carry on smooth and prepared grounds](evidence/press-impression/release-speed.json)

![Original oil mark with matched faster, original-duration and slower releases from a light and a loaded flat](evidence/press-impression/Release-speed.png)

**Next question.** Can the moving flat feed more of its charge into the central band while leaving its margins thin and broken? Trace the contributions from the sliding tips, peeling film and interhair bridges in the first newly exposed body strips and on their flanks. Hold the pressure history, initial load, speed and optics fixed when each source of transfer is varied. Compare the effect on both downstream prints. The direct physical counterpart is an in-place impression and a translating press at documented speed and load, with a measured wet profile and residual brush mass on smooth and prepared coupons. A force-sensing brush mount and registered overhead camera are documented in the IMPASTO apparatus. [Apparatus and acquisition](https://impasto-robopainting.github.io/media/appendix.pdf)

## Replay

From the repository root, the production command uses the self-contained artist setup. The remaining commands run the research comparisons in the benchmark Python environment.

```sh
python3 paint.py render studies/contact-clock-flat.json oil-flat.png
python3 paint.py regress --strict-reference
python bench/press_impression.py
python bench/advancing_contact.py
python bench/press_reveal.py /path/to/thurman.mp4
python bench/hold_clock.py
python bench/clock_integration.py /path/to/thurman.mp4
python bench/flick_speed.py /path/to/thurman.mp4
```
