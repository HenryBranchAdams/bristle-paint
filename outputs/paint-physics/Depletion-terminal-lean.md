# When to lean during the last brush width

Keep oil-fast as the default. An artist can use terminal lean to place the thin end to one side, and can delay the lean to keep more of the wet crossing's pickup for the next marks. These controls did not make the depleted flat leave separate substantial tracks.

Earlier work varied the pressure schedule, in-plane rotation, tip height and local contact recovery. The Counterweight trial mirrored terminal lean and separately withheld the moving sheet and pinned bridges. The lean moved the thin tip, while the bridge edits cut the thick cap. This follow-up fixes the lean direction and its final magnitude. It varies the point of onset while retaining all ordinary transfer routes. [Release timing](Pressed-flank.md) · [Tip geometry](Last-bristles.md) · [Local terrain and group recovery](Group-contacts.md) · [In-plane rotation](Terminal-turn.md)

## Hold the path and pressure fixed

The 3 mm flat follows the same timed centerline, ferrule rotation and pressure in all three arms. The straight arm stays level. The early arm ramps the dimensionless lean from 0 to +0.75 over 0–35% of the last brush width. The late arm reaches the same lean over 45–80%. Both hold that value to the finish. The clean coupons share a linear pressure ramp down over the last 3 mm. The wet crossing keeps its archived pressure curve and turn. Added pose times are the same in all authored arms. The renderer can collapse redundant poses, so comparisons with the straight arm can change where motion is sampled. The half-step runs check that sensitivity.

- **Depleted.** One initial 0.20 charge prints two unedited 0.36-pressure pulls before the third pull gets the terminal edit. No paint is added between the five pulls. The two following clean receivers use the same unedited actions in all arms.
- **Loaded.** Start the first pull with a 0.86 charge and 0.58 body pressure. Follow it with two unchanged receivers.
- **Wet pickup.** Use the published artist-flat crossing with the same wet tagged blue donor and the same orange charge. The donor precedes the terminal edit spatially. Two clean receivers follow with the paint the crossing actually leaves in the brush.

We measured the last brush width in native cells. On the thickness panels, black means zero or negative gain and white means at least 8 µm. Connectivity uses the native crop around the last-width window and permits paint outside the window to join tracks inside it. A component only qualifies if its portion inside that window spans at least 0.45 mm along travel and covers 0.01 mm². The report gives four- and eight-neighbor counts at any positive net gain, 1 µm and 5 µm. On clean ground any positive gain is the deposited film. On the wet control these masks describe new net thickness and can include redistributed paint. Transfer during the release interval comes from the full-canvas tape, separately from what remains in the spatial window.

## What the lift changes

| Oil-fast at 50 µm | Straight | Early lean | Late lean |
| --- | ---: | ---: | ---: |
| Depleted third pull, gross terminal deposit | 1.143 | 1.903 | 1.363 |
| Depleted third pull, retained after lift | 451.95 | 451.19 | 451.73 |
| Depleted, two following prints | 11.42 / 9.93 | 11.31 / 9.88 | 11.39 / 9.91 |
| Loaded, gross terminal deposit | 44.32 | 48.09 | 49.34 |
| Loaded, retained after lift | 1987.89 | 1984.13 | 1982.87 |
| Wet crossing, gross terminal deposit | 16.78 | 31.61 | 20.93 |
| Wet crossing, retained after lift | 1999.60 | 1985.63 | 1995.54 |
| Wet crossing, blue on the next two prints | 20.51 / 7.37 | 19.23 / 7.04 | 20.22 / 7.33 |

Paint quantities are in native volume units. During the third depleted pull, both lean arms put the final bearing cluster about 0.66 mm toward the selected edge. The straight lift ended near the center. Early lean puts down more paint before converging on the same bearing side as late lean. The depleted terminal transfer travels through ordinary tip contact. The positive-thickness film in the last width stays connected in all three arms at every sampling. The final quarter-width has no 5 µm paint. At 50 µm the 90% transverse interval of positive gain in that quarter moves from −0.90 to +0.44 mm on the straight lift to −0.45 to +1.20 mm on late lean. The sparse colored streaks in the images sit on a thin film. The two subsequent prints each remain within 1.1% of straight at all three samplings. [Depleted sequence at ordinary size](evidence/depletion-terminal-lean/depleted-50um-overview.png) · [Native color and thickness](evidence/depletion-terminal-lean/depleted-25um-detail.png)

On the loaded control, either lean brings 0.15–0.20 mm² of 5 µm paint into the final quarter-width across the three samplings. The straight lift leaves none there. The visible effect is a fuller edge. Both later prints remain within 1% of straight. [Loaded comparison](evidence/depletion-terminal-lean/loaded-50um-detail.png)

On the wet crossing, tagged pickup stays equal within each sampling because contact with the donor precedes the terminal edit. Early lean increases peeling-sheet deposition from 9.74 to 17.55 units at 50 µm. The later onset keeps the sheet closer to straight at 10.20 and deposits more through the pinned-foot route. Late lean makes two qualifying tracks at 5 µm at all three samplings. The straight arm has one. Both tracks reconnect in the 1 µm map, so the visible split has a painted floor. The measured terminal window starts bare. With late lean, blue on each following print stays within 1.5% of straight at all three samplings. The earlier lean uses more of the charge in the ending and leaves 6.2% less blue on the first print at 50 µm. [Wet sequence at ordinary size](evidence/depletion-terminal-lean/wet-50um-overview.png) · [Wet native color and thickness](evidence/depletion-terminal-lean/wet-50um-detail.png) · [Half-step crop](evidence/depletion-terminal-lean/wet-50um-half-step-detail.png) · [25 µm crop](evidence/depletion-terminal-lean/wet-25um-detail.png)

## Compare with real oil

In Nic Thurman's natural-bristle flick, the thin tracks reach 39 source pixels past the strong color in a late frame. The earlier registration documents its camera scale, contrast thresholds and frame dependence. The RealBrush ending scans also show irregular dark islands. Neither source gives the underlying wet-height field, normal force, charge or across-ferrule lean in these marks. They are appearance references for ending shape and contrast. [Filmed oil and registration](Lift-width.md#a-filmed-natural-bristle-flick) · [Scanned regular and thick oils](Terminal-turn.md#six-photographed-oil-endings)

A material model for genuine breakup would need a synchronized side or oblique view of the last bearing cluster across the ferrule, and a registered under-tip view or wet-height scan that resolves film between the remaining tracks. Record commanded roll, local tip clearance relative to the bare or already-painted surface, normal force, travel and release speed on the same clock. Weigh the charge before and after the pull and weigh the next clean print. Those measurements would distinguish air gaps from submicron connectors and separate cluster detachment from loss of paint supply.

## Reproduce

```sh
python3 paint.py build
PYTHONPATH=engine:bench python3 bench/depletion_terminal_lean.py /tmp/bristle-terminal-lean
python3 paint.py render /tmp/bristle-terminal-lean/depleted-late.json /tmp/third-lift.png --at 4
python3 paint.py render /tmp/bristle-terminal-lean/wet-late.json /tmp/wet-lift.png --at 5
```

The bench uses Python, NumPy, Pillow, SciPy and a C++17 compiler. Its temporary native build measures bearing and transfer and changes the movement subdivision for the half-step test. The production kernel and saved configurations are unchanged. The tests use the same physical width at 50 and 25 µm and halve the movement step at 50 µm. The independent stock renderer matched all 18 post-lift and post-receiver RGB hashes at 50 µm. The largest combined absolute paint or tracer ledger error was 0.000379 native volume units at the edited lift. [Measurements and replay hashes](evidence/depletion-terminal-lean/report.json)

The pressure-order measurement helper now builds its audit library in its own directory. Its original library could share the public renderer cache. A fresh stock build independently reproduced all 12 prior RGB hashes, the edited journal’s reopen, and all 14 archived checks. [Stock replay receipts](evidence/depletion-terminal-lean/pressure-order-stock-replay.json)
