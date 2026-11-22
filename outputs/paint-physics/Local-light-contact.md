# The working edge prints from its own charge

New oil journals use the paint in each bristle and its immediate neighbors to set the light-contact dose and printing footprint. Loading the side of the ferrule held in the air previously changed what the working edge could print. The new rule reads each group once at the start of a pose, then uses those readings through the pose. As the tip peels, it blends back to the tuft-wide response. The leading pickup face retains its separate span.

## Load one edge and leave the other in the air

The same light pull leans 0.85 toward the charged side at peak pressure 0.20. Both replays give that side the same 0.38 load. In the second replay the opposite side receives a separate charge of another pigment. The contact observer and transfer tape record no contact and no transfer from that side.

| Prepared proxy, 50 µm | Working edge alone | With a spare charge on the opposite edge |
| --- | ---: | ---: |
| Previous oil-fast, native paint units | 8.88 | 39.93 |
| Local light contact, native paint units | 40.08 | 40.08 |

The two local marks match pixel for pixel. This also holds on smooth ground, at half movement steps, and at 25 µm. The receiving sites include overlapping deposits from neighboring tips. Localizing demand alone brought the amounts closer but left the outline dependent on the spare charge. The current rule also localizes the printing footprint. [Matched edge readings](evidence/local-light-contact/edge.json)

![The same overlaid load on the working edge, with and without a charge on the edge held in air.](evidence/local-light-contact/Opposite-edge.png)

## Wet carry and a painted passage

On the controlled crossing with a lightly charged, leaned flat, sharing the narrower print with the leading pickup reduced the second blue print from 3.57 to 2.75 units. With the separate pickup face, blue picked up changes from 70.17 to 71.00 units. The next two prints change from 6.17 and 3.57 to 6.52 and 3.19. Their combined blue stays within 0.4% at all three samplings. The new edge leaves more body, uses more blue on the crossing and gives less blue on the second return. Net pressure gains in the registered front and two side bands at midstroke stay within 6% at all three samplings. The total volume moved during the finest crossing falls from 26.85 to 20.70 native units. [Crossing and prints](evidence/local-light-contact/wet-edge.json) · [Moving ridge measurements](evidence/local-light-contact/wet-relief.json)

The fully loaded first pull and ordinary wet crossing with two prints reproduce exactly. The lightly loaded even wipe still gives pale later marks. Local light contact improves deliberate use of a charged edge. Filling and interrupting strong tracks as the whole flat depletes remains open. [Prepared and smooth controls](evidence/local-light-contact/clean.json) · [Loaded wet control](evidence/local-light-contact/wet.json)

The archived painting *The Last Light on the Sound* supplied a separate partial-charge mast stroke over accumulated paint. The local brush laid 13.61 units, up from 12.20, and kept picked-up tagged paint within 0.5%. The center of the narrow line is a little stronger. The change holds at half movement steps. [Native mast comparison](evidence/local-light-contact/Mast.png) · [Paint and pigment accounting](evidence/local-light-contact/mast.json)

Applying the setting from the start of the complete 91-stroke painting changed 706 of 180,000 pixels by at least five RGB codes. The saved journal and standalone export matched pixel for pixel and in paint and pigment statistics. Both comparisons used local surface relief, fast pressure and resting flow off. [Archived gestures](<evidence/coated-refill/The Last Light on the Sound.study.json.gz>) · [Complete painting](<evidence/local-light-contact/The Last Light on the Sound.png>) · [Replay receipt](evidence/local-light-contact/full-painting.json)

## Replay

New `--oil-fast` journals save `brush_feed.light_contact: "local"`. The `--oil` starter uses the same transfer setting with optional resting flow. Existing journals continue using their saved configuration and revision chain. A genuine journal from the previous build reopened and forked with identical PNGs, statistics and all 18 ordered-material export members. [Original-build compatibility](evidence/local-light-contact/compatibility.json)

```sh
PYTHONPATH=engine:bench python3 bench/local_skim.py edge work/local-edge --fine
PYTHONPATH=engine:bench python3 bench/local_skim.py clean work/local-clean --fine
PYTHONPATH=engine:bench python3 bench/local_skim.py wet-edge work/local-wet-edge --fine
PYTHONPATH=engine:bench python3 bench/local_skim.py mast work/local-mast
PYTHONPATH=engine:bench:outputs/paint-physics/bench python3 bench/local_skim.py wet-relief work/local-ridges --fine
```

The wet and prepared comparisons are numerical. A physical test can charge the same edge twice, with the idle edge clean and charged in separate runs, and record local force, width, depth and deposit mass. The wet-crossing measurement can then assess the split between visible donor carried through the first passage and donor left for the next two prints.
