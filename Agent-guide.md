# Paint with Bristle Paint

Keep one live journal open for a painting. Its brushes retain paint between strokes. Use `--oil-fast` for the general-purpose oil flat and `--context` to start with the saved setup and journal head. The process reads one JSON object per line and sends one response per request.

```sh
python3 paint.py serve painting.sqlite --oil-fast --context
```

Use `brushes_px` for the available brush names and widths. Paths and crops use material pixels, with x increasing right and y increasing down. A point is `[ms, x, y, pressure, ferrule_angle_deg, optional_lean]`. Start the clock at zero. Pressure is 0 to 1 and lean is −1 to 1. At 90° the flat presents its broad face to a horizontal pull. Use `cell_pitch_um` when the saved support has a physical scale. A smaller preview leaves the path coordinates and simulation grid in material pixels.

## Make a wet crossing and carry its paint

These seven actions fit a fresh 600 × 300 `--oil-fast` journal. Blue is tagged so its pickup and release can be measured. Two clean pulls use the remaining red charge and the blue it picked up. Inspect the new passage before deciding whether to load again.

```jsonl
{"op":"load","id":"load-blue","if_revision":0,"brush":"flat","color":"#24548f","amount":0.86,"tracer":1,"tip_fraction":1,"coat_fraction":0.15}
{"op":"stroke","id":"blue-bank","if_revision":1,"brush":"flat","points":[[0,224,54,0,0],[65,224,78,0.78,0],[450,224,202,0.72,0],[560,224,244,0,0]],"preview":false}
{"op":"wipe","id":"clear-blue","if_revision":2,"brush":"flat"}
{"op":"load","id":"load-red","if_revision":3,"brush":"flat","color":"#bb482d","amount":0.86,"tip_fraction":1,"coat_fraction":0.15}
{"op":"stroke","id":"cross-bank","if_revision":4,"brush":"flat","points":[[0,50,140,0,90],[70,78,140,0.78,90],[565,313,140,0.78,90],[675,364,140,0,90]],"preview":false}
{"op":"stroke","id":"first-print","if_revision":5,"brush":"flat","points":[[0,374,218,0,85],[68,402,220,0.46,85],[303,522,225,0.42,85],[378,555,229,0,85]],"preview":false}
{"op":"stroke","id":"second-print","if_revision":6,"brush":"flat","points":[[0,374,68,0,96],[68,401,68,0.46,96],[303,521,65,0.42,96],[378,555,64,0,96]],"preview":false}
{"op":"observe","crop":[24,36,568,228],"paint_summary":true}
{"op":"inventory","brush":"flat","bins":8}
```

`load` replaces the specified charge by default. Use `mode: "topup"` to add paint to the current charge. A `range` such as `[0,0.5]` follows the ferrule through rotation and works with `load` or `wipe`. Use a fractional wipe to trim a color or keep one edge charged. `inventory` reports the brush stores. Its bins help you find which side has paint left.

## Revise a gesture from feedback

Read saved setup and recent actions with `{"op":"context"}` in the live process. To recover the crossing above, send `{"op":"context","action_revision":5}` or run this from a new shell.

```sh
python3 paint.py context painting.sqlite --action 5
```

The response includes the current head and `selected_action`. The selection contains the exact action, its revision and the parent revision and digest. This query verifies the history from the journal. The eight-entry recent list contains action types and brush names. Use `action_revision` or `--action` to get the full pose array for one action.

1. Prepare a change to `selected_action.action`. For “lift earlier,” pass the saved stroke to `shape-lift` as `stroke` with `last_ms` and an `exponent` above 1. `turn-lift` changes ferrule angle near release. `set-pressure`, `retime` and `move-stroke` isolate other changes. These operations return a proposed stroke without updating the painting.
2. Run `python3 paint.py fork painting.sqlite 4 earlier-lift.sqlite` using the selected parent revision. Open the branch with `serve --context`. Submit the proposed stroke with a new `id`, `if_revision: 4` and `if_revision_id` from the saved parent. The branch starts with the same brush charge, paint layers and elapsed time as the original stroke.
3. Replay the two later pulls on the branch, then inspect the original and revised passages at the same crop and resolution. `context` can retrieve those exact actions too. Keep both journals so the change in carryover can be revisited. If a guarded write fails, read the head again. Retry a lost response with the same request ID and same action.

In the reference run, `last_ms: 145` and `exponent: 2` kept blue pickup at about 112 native volume units. The two later prints went from 19.55 and 5.18 units of blue to 21.83 and 5.62. Looking at the edited stroke alone would miss that change in the charge it left for later marks.

## Choose how much to inspect

| Question | Tool |
| --- | --- |
| How does the new mark look in the painting? | `observe` with `view_divisor` for an overview, then a native `crop` for track and edge detail. |
| Is a pale passage thin or actually open? | `observe` with `paint_summary` for the amount and positive cells. For a closer diagnosis, use `measure` on a crop to compare amount, occupancy and appearance. |
| Has the flat lost its charge, or is the paint farther up the brush? | `inventory` before another `load`. Use `bins` to inspect the charged edge and `weigh` when the setup has a mass calibration. |
| Did blue move onto the brush and into later marks? | `carry` with `after` set to the donor stroke’s revision. Bound the `source` or `receiver` to answer a location-specific question. |
| Which bristles made the mark, and what sits underneath it? | `trace` or `measure` with `layers` on a small crop. These detailed reads can replay history and generate large files. |
| What did the surface look like as the stroke formed? | `texture-replay` on a bounded revision interval and crop. It saves the pigment and surface height at each frame. |

A live `observe` with a crop and a brush `inventory` are the usual paint–inspect loop. `context` can read a saved journal before a preview is rendered. The first material operation after a cold reopen can reconstruct the painting, so keep the live process open while you work.
