# Wet links between successive pulls

The current brush updates wet links from paint supply and differential bristle deflection when the pair has support. The trial lets separation between adjacent bristle groups also control when a wet link forms or ruptures. One arm applies this while the tuft is free. The other applies it during contact as well. Both use the same stored paint, transfer and displacement equations as oil-fast. The reach and rupture thresholds are empirical. Experiments with liquid on two isolated fibres support considering spacing and liquid amount together. [Protière, Duprat and Stone](https://pubs.rsc.org/en/content/articlehtml/2013/sm/c2sm27075g)

![Three pulls from one edge-wiped charge and three successive reflections from The Last Light on the Sound. Each group shows oil-fast above the spacing experiment.](evidence/relative-bridges/Between-pulls.png)

## Three pulls on prepared and smooth supports

On the 50 µm prepared-ground coupon, changing spacing during contact increased wet-link ruptures from 4, 4 and 3 to 15, 16 and 12 as an edge-wiped flat turned during three successive pulls. The area of strong blue in the second body rose from 17.1% to 23.2%. The third fell from 7.3% to 5.5%. Both effects persisted at half the movement step and on the 25 µm material grid. No strong tracks broke and resumed in this test. Updating wet links only while free had little visible effect. [Whole marks, material balances and other load and lift conditions](evidence/relative-bridges/clean.json)

## Wet crossing and painted passage

The same spacing rule changed how long tagged pigment stayed in the loaded brush. Pickup at the crossing rose from 73.38 to 74.68 native units. The first clean print received 7.1% less tagged paint and the second received 19.2% more. The direction of both changes held with the two finer samplings. The crossing's pressure-driven displacement changed by under 0.1% at the normal step. [Crossing and both clean prints](evidence/relative-bridges/tagged.json)

Changing only the crossing left 37.48 tagged units on the brush, against 33.63 in oil-fast. After the modified crossing, the ordinary first print released 18.23 units, down from 20.66. It retained about 19.24 units for the next stroke. Changing only the prints from the ordinary crossing released 20.84 on the first. The first-print loss therefore follows the state left by the crossing. A brush weighing tracks total inventory. Assaying donor in the brush and receiver coupons distinguishes retained blue from what the brush actually prints.

On the previously painted seascape, the same preset produced zero strong track resumptions in all three reflection pulls at both movement steps. The first later pull put down about 20% less tagged paint even though it deposited slightly more paint overall. This is a held passage for the spacing rule. Its recorded underpaint and brush charge are digital. [Native passage and source-study digest](evidence/relative-bridges/painting.json)

Oil-fast is the recommended setup. The useful physical observation now is which neighbouring wet groups stay connected as the flat turns and lifts, paired with the transfer and remaining brush mass across three pulls. This would distinguish loss of contact from changed delivery among hairs that are still touching.

Run the diagnostic from the repository root in the research Python environment. The seascape run takes the exported study ending with its original three reflection strokes.

```sh
PYTHONPATH=engine:bench python3 bench/relative_bridges.py work/wet-links --part clean
PYTHONPATH=engine:bench python3 bench/relative_bridges.py work/wet-links --part tagged
PYTHONPATH=engine:bench python3 bench/relative_bridges.py work/wet-links --part painting --painting "The Last Light on the Sound.study.json"
```
