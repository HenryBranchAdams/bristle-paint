# Three pulls from the shoreline of Thaw at Dusk

A partially wiped 2 mm flat crossed bare primer and set snow paint into a freshly painted blue bank. The next two pulls marked neighboring ledges from the existing charge. This checkpoint replays the painting through the wipe at revision 133 on the original 850 × 620 support. Both the authored poses and the prepared-canvas state before the crossing are shared by all trial arms. The stock runs reproduced the archived before, crossing and final crops exactly. The middle crop has its own reference from an ordinary replay. The first crossing newly occupied 239 previously bare cells. Most of that paint arrived directly from the brush. These are comparisons inside the model.

## Which routes make the mark

| Pull | Tip | Flank | Moving sheet | Foot and interhair | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Crossing | 52.54 | 16.05 | 11.11 | 2.68 | 82.38 |
| First later pull | 33.50 | 0.27 | 2.54 | 1.27 | 37.59 |
| Second later pull | 23.12 | <0.01 | 0.19 | 0.13 | 23.44 |

Entries are native volumes. In the 68–86% path segment of the crossing, the moving sheet delivered 7.20 units and the tips delivered 7.03, out of 17.27 in all. The next two pulls got 89% and 99% of their total paint and almost all their carried blue through the tip route. That route includes paint on the outside of the bristle. In those pulls about 82% of sites with at least 3.2 µm of direct deposit on set paint received meaningful contributions from more than one hair. The strongest contributors to a given site were usually adjacent hairs. [Native route map](evidence/thaw-shoreline/Transfer-routes.png) · [Route volumes and ownership](evidence/thaw-shoreline/transfer-trace.json)

## How much can a pair interrupt

The fixed windows come from the stock transfer tape. Each is inside a later pull, where an adjacent pair supplied most of a roughly 2 mm lane and another track stayed thick. Replay one arm that holds the pair's directly delivered core paint in the tips during the chosen interval. Replay a second arm that also holds their portion of exterior paint normally printed by that same route. Flank transfer, wet pickup, pressure displacement and release still run. The two arms are prescribed controls to find what can make the lane break.

![The two later pulls at native scale with ordinary transfer, core held, and both direct supplies held](evidence/thaw-shoreline/Two-hair-control.png)

On the first later pull, the median net gain in the selected lane went from 8.01 to 3.95 µm with the core held, and to 0.45 µm with both supplies held. On the second later pull the corresponding values were 7.43, 4.00 and 0.19 µm. The neighboring lanes stayed within 0.04 µm of their stock medians. Holding both supplies brought 35 of 36 and 30 of 31 lane sites below a 1 µm net gain, with similar results at half movement steps. The same intervention lowered the two tagged prints by 6.2% and 6.8%. Holding only core paint kept the tagged volumes within 0.1%, but left a continuous visible track in both windows. Both controls share the exact stock crossing. [Fixed windows and zero-based hair indices](../../bench/fixtures/thaw-shoreline-windows.json) · [Matched runs and both inventories](evidence/thaw-shoreline/transfer-trials.json)

A firm-relief trial reduced core transfer when a hair's local firm surface dropped below its recent contact. It left exterior transfer available and tapered the reduction over wet paint. This protected tagged carry to within about 3% while cutting the last total deposit 14–24%, with no consistent gain in strong interrupted tracks across the two movement samplings. Excluding a stroke's own wet ridge from the empirical tip acceptance barely changed either subsequent pull or its appearance. Two mirrored ferrule rolls changed where both marks landed, with tagged print changes under 3%. Their native break counts held or fell and gross pressure displacement increased. [Core relief and fresh-ridge tests](evidence/thaw-shoreline/transfer-trials.json) · [Two ferrule rolls](evidence/thaw-shoreline/roll.json)

A second relief trial shut both direct routes together when one of two linked hairs encountered a sufficient firm-surface setback. The older wet coat could keep the connection open. The 9 µm control increased strong breaks alongside another track on the third pull from zero to two at standard steps and from one to four at half steps. It reduced that pull's total paint by 23–28% and its carried blue by 12–14%. The 16 µm control still lost 10–15% of the last deposit, with smaller gains in breaks. Neither reproduced the clean test windows. Keep these mechanisms experimental. Look for a shared contact that can resume delivery and use retained exterior paint in the rest of the same pull. A successful rule should retain the adjacent strong track, the total late dose and both blue prints. [Linked-hair trial](evidence/thaw-shoreline/transfer-trials.json)

## Pressure and movement sampling

The stock movement refinement increased gross displaced paint from 9.80 to 15.83 units on the first later pull, and from 6.32 to 10.57 on the second. The optional 25 µm swept-pressure step reduced the difference between those two cadences to 19.06 versus 19.29 and 12.65 versus 12.90 units. The optional rule moves more paint overall and does not visibly break up these tracks. Gross displacement counts repeated movement of a parcel, so its convergence is distinct from improvement in final ridge height or appearance. Retain both checks when evaluating any new contact rule. [Per-stroke pressure, RGB and paint accounting](evidence/thaw-shoreline/transfer-trials.json)

## Reproduce

The fixture includes the actual first 136 actions, their original brush setup and 50 µm support. Native pixel hashes are checked against the archived authoring crops and the independent stock replay. The interventions compile in a temporary kernel. Use this actual painting alongside the loaded, wet-stripe and overlapping-tip controls when a candidate is ready to evaluate.

```sh
PYTHONPATH=engine:bench python3 bench/thaw_shoreline_trace.py --output /path/to/stock
PYTHONPATH=engine:bench python3 bench/thaw_shoreline.py --output /path/to/shoreline --half-movement
```
