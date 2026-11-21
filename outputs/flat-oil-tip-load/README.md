# Loading the tips of a flat brush

A partial dip and a thoroughly worked brush can carry the same weight of paint in different places. The headless engine now accepts a preferred fraction of the fresh dose to put in each bristle's tip. The rest enters the belly. Each store's capacity bounds the result. The agent can inspect the actual tip, belly, outer coat and paint between hairs at any saved action. [Replayable 13.5 mg pull](evidence/joined/2x/straight.json) · [Readout and controls](evidence/placement.json)

![How starting paint placement and time before contact change the same low-pressure pull](Tip-loading.png)

On a synthetic 15 mm flat carrying 13.5 mg, the original loading procedure placed 15.0% of the internal volume at the tips. Asking to fill the tips first placed 57.2% there. Contact, travel, ground and color were identical. At 2× the flat printed effectively zero under the original load, 0.00365 mg when aiming for 25% at the tips, 0.03415 mg at a 50% request, and 0.05662 mg with tips filled first. The last result was 0.05656 and 0.05663 mg at 1× and 4×. The degree of agreement is numerical. The paint lot, dip and delivered mass of a corresponding physical oil stroke still need measurement. [Ninety pulls at three scales](evidence/placement.json) · [Numerical straight, crossing and two receiving coupons](evidence/joined/2x/result.json)

## What the two interventions established

The earlier near-blank stroke had 77 bristles reporting contact 192 ms into its 570 ms travel. A temporary instrumented build tested initial placement and ground contact independently. With the original initial distribution, allowing the geometrical contact patch to accept paint directly raised the deposit from effectively zero to 0.07777 mg. Tip-first placement alone gave 0.05662 mg. Applying both gave 0.13894 mg. The ordinary engine exposes the loading control. The alternative ground-contact law is available in the experiment for evaluation on same-ground dry tracks and wet relief. [Independent changes to placement and surface contact](../flat-oil-feed/evidence/partial-interventions.json) · [Reproducible experiment](../flat-oil-feed/bench/partial_interventions.py)

Waiting also changes the result. With the synthetic metered brush, a 0.16 s pause after a tip-first dip reduced the 2× deposit to 0.00621 mg. At 0.64 s it was below one millionth of a milligram. The fitted time constant and the ground's threshold both contribute to this steep response. We need interrupted oil pulls with recorded dip depth, contact force and the actual delay before landing. Kim and Mahadevan measured equilibrium uptake and shape between wet flexible sheets. Duprat, Aristoff and Stone measured the influence of sheet flexibility on the rise time of a liquid connected to a bath. Those experiments give distinct mechanical controls for future loading work. The off-surface redistribution in a finite, already loaded oil brush requires its own reference. [Capture method](../paint-physics/Registered-capture.md) · [Equilibrium sheet experiments](https://fluids.snu.ac.kr/Publication/capillary.pdf) · [Time-resolved sheet experiments](https://www.cambridge.org/core/journals/journal-of-fluid-mechanics/article/abs/dynamics-of-elastocapillary-rise/CB60F8226CAAFF277268942A1C58A8B6)

## Use it in a headless session

A load action accepts `tip_fraction` from 0 to 1 alongside the existing `mass_mg` or `amount`. It applies to fresh paint after the ordinary replacement or top-up step. A full compartment sends any excess to the other store. A fully saturated load gives the same result at any preference. Leaving out the field uses the existing distribution by capacity. A top-up preserves the pigment already inside each compartment. An over-capacity measured dose fails before any store changes.

```json
{"op":"load","id":"charge-01","brush":"flat","mass_mg":13.5,"color":"#2847a4","tracer":0.25,"tip_fraction":1}
{"op":"inventory","brush":"flat"}
```

The inventory returns the stored share of internal volume at the tips and separate paint and donor quantities in each of the four stores. A study with a charge calibration also reports milligrams and cubic millimetres. Replay from the repository root with Python 3 and a C++17 compiler.

```sh
PAINT=outputs/flat-oil-tip-load/agent/paint.py
STUDY=outputs/flat-oil-tip-load/evidence/joined/2x/straight.json
python3 "$PAINT" inventory "$STUDY" --brush flat --at 1
python3 "$PAINT" render "$STUDY" pull.png
python3 "$PAINT" weigh "$STUDY" --at 2
```

## Checks on earlier work

The previously accepted loaded pull, dry tail and wet crossing reproduce their exact PNGs. Across thirteen physically scanned oil crossings at 2×, both starting brushes were already saturated. Favoring the tips repeated every saved material and color sampling field exactly. The three registered 1× and 4× checks also repeated. All 80 contrast samples on the four-pull robot test repeated, and eighteen pressure and travel cases returned the earlier discharge values for three independently weighed emulsion brushes. These checks preserve the observed strengths and shortcomings of the [previous oil comparison](../flat-oil-feed/README.md). [Oil crossings](evidence/oil-2x.json) · [Robot profiles](evidence/robot.json) · [Weighed charges](evidence/weighed.json)

The synthetic A–F trials completed at 1×, 2× and 4× on measured cotton relief. At 2× the wet receiver printed 7.17 and 4.18 native donor units on two subsequent landings. The thin-coat crossing printed 0.371 and 0.350. The wiped, absent and set controls printed zero donor on both coupons. In the separate trial with a synthetic mass calibration, those two donor masses were 0.0425 and 0.0368 mg. Both numerical trials track each paint component as the load redistributes. [A–F and 60 s rest](evidence/gestures) · [Weighed prediction bundle](evidence/joined/2x/prediction.zip)
