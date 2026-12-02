# Oil flat operating guide

Run these examples from the repository root. For a first render or to find the active engine and evaluation tools, see the [project README](../README.md).

## Start with the oil flat

Start a blank painting from the repository root. This saves the recommended 3 mm flat and its 30 × 15 mm effective primed-cotton ground in the journal. The material grid samples the ground at 50 µm. The flat reads the firm surface under accumulated paint at each new landing. Send one JSON action per line. Reopen an existing painting with `python3 paint.py serve my-oil.sqlite`. The bundled C++17 renderer builds on first use.

```sh
python3 paint.py serve my-oil.sqlite
```

Fresh journals use the prepared cotton with narrow crowns reduced before priming. The pressure solver follows the brush at intervals of one material cell. As neighboring tips lift from the same patch, they share the mobile film there. The oil they leave comes out of their individual brush stores. `--oil-fast` also selects this setup. Choose `--oil` to add resting capillary flow during pauses. A saved journal carries its own original surface and brush law. [Ground and pressure evidence](../outputs/paint-physics/Prepared-ground-audit.md#a-quieter-ground-and-a-moving-brush) · [Four filmed lifts and a measured-volume study](../paintings/one-brushload/README.md)

While painting, send `{"op":"capture-relief","output":"work/my-surface"}` to write the live color and height from the current revision. An optional `crop` uses native canvas coordinates. Each output uses a new directory. Render that capture under either light with `python3 paint.py relief-replay still work/my-surface work/my-oil.png --cpu --output-profile srgb-still-v1`. [FFrames renderer setup](../integrations/fframes/README.md)

### Loading, wiping and wet pickup

For a light edge mark, load the working part of the ferrule with `range` and lean onto that edge. New oil journals use the charge near each bristle to set its light-contact print. [Partial-load and wet-crossing evidence](../outputs/paint-physics/Local-light-contact.md)

For the usual paint–inspect–adjust loop, send `{"op":"observe","crop":[40,103,200,100],"paint_summary":true}`. This returns a preview, the amount and mobile volume in the crop, positive cell count and, on the mapped ground, mean and peak thickness. A trace of paint counts as a positive cell. Use the preview to judge coverage and opacity. Add `"preview":false` to strokes when you plan to inspect a group afterward. Use `measure --layers` on a bounded crop and revision when you need deposit order. [Timings on six gestures from *A Break in the Squall*](../outputs/paint-physics/Field-checkpoint.md)

To see the same flat load, wipe, cross wet blue and continue from the red charge, render the [example sequence](../studies/studio-oil.json).

```sh
python3 paint.py render studies/studio-oil.json oil-flat.png
```

![A single flat lays down blue, wipes, crosses it with red and continues from the same load](../outputs/paint-physics/evidence/studio-oil/flat.png)

Load the flat once and keep using it across strokes. In the example, `amount: 0.86` with `tip_fraction: 1` and `coat_fraction: 0.15` puts the red charge toward the tips with a small exterior coat. Press to about 0.78 for the body. Ease pressure to zero over the last three brush widths while moving for the example lift. Rotation is in degrees across the ferrule, so a 90° angle presents a broad face to a horizontal pull. A `wipe` empties paint from the brush before loading the next color. Use `inventory` to inspect the remaining paint. The red crossing and its next three strokes all share one load. The journal and its forks save the effective primer relief, physical pitch, contact settings and optical response. The cotton geometry comes from a published reconstruction. Primer fill and fine tooth are assumptions for this support. The starter doubles film attenuation to give a loaded band more body. Change the load when the next stroke needs a different amount of paint. [Matched marks, prepared-surface controls and limits](../outputs/paint-physics/Loaded-body.md) [Prepared support, operating checks and physical limits](../outputs/paint-physics/Prepared-canvas.md)

For a flat load specified only by RGB, a version-two study can set `"coat_extinction": "uniform-rgb-v1"`. All three channels then uncover the backing at the same rate as the paint thins. This suppresses false-color rims from channel-dependent hiding and keeps the deposited relief. It is an RGB coverage approximation. Omit the setting for the original selective response. The journal saves this choice with the initial setup.

To leave a lighter scumble over a set coat, try the saved partially wiped flat. It starts with the same total paint as a direct light load, carries less at the tips, and deposits about half as much through the same gesture. [Replay and settings](../outputs/paint-physics/Feed-retention.md#wiping-to-the-same-load)

For a scumble across raised dry paint, a pressure-routed study can set `wet_rework.pressure_relief` to `"set_underpaint"`. It leaves more of the set coat visible when a lifted row of bristles would otherwise be filled by shallow pressure flow. [Matched painting details and wet-paint tests](../outputs/paint-physics/Set-underpaint-pressure.md)

To keep one edge charged, wipe the other half of the flat. In a live journal send `{"op":"wipe","id":"wipe-left","brush":"flat","range":[0,0.5],"feather":0.08,"fraction":1}`. The range follows the ferrule as the brush turns. The fraction applies to the paint in those hairs. A second pull can use the charge that remains. [Two matched pulls and wet pickup](../outputs/paint-physics/Selective-wipe.md)

For a fuller wiped mark, retain more paint on the charged side and turn the ferrule through the pull. The medium-wipe example uses the standard flat and continues onto two clean lanes from the same charge. [Replayable study](../studies/medium-wiped-flat.json) · [Matched straight and turning marks](../outputs/paint-physics/Light-contact.md#put-enough-paint-in-the-late-band)

For a longer operating example, follow the same flat through 13 strokes, two charges, two timed waits and a fork after wet pickup. The saved journal example distinguishes the material grid from the preview size. [Handling sequence and replay costs](../outputs/paint-physics/Second-pull.md#recommended-journal)

To explore dry gaps with the experimental swept-pressure flat, open the [saved light pull and two prints](../outputs/paint-physics/evidence/first-wetting/light-flat.json). Its receiving film can collect oil before transmitting pressure into the next thin area. [Measured behavior and limits](../outputs/paint-physics/First-wetting.md)

After a wet pickup, lift the brush to move it to the next mark. New oil paintings drive exchange between wet hairs from their contact with the surface. In the 265 ms clearance test, carrying the flat through air and waiting in place gave identical images on both subsequent prints. [Brush operation, clearance test and filmed lift](../outputs/paint-physics/Suspended-coat.md)

To find how much of an earlier stroke the flat carries forward, run `python3 paint.py carry studies/artist-flat.json --after 2`. This follows paint already on the canvas through the subsequent wipe, crossing and prints. Add `--source X Y W H` to follow one part of the mark. Add `--routes` to see how much recovered paint each stroke prints at the tip, on the sliding flank or during lift. [Inspect a wet pickup on two clean prints](../outputs/paint-physics/Print-contact.md) [Wet returns on smooth and prepared surfaces](../outputs/paint-physics/Wet-return-carry.md)

To follow paint that was on the brush immediately after a load, wipe or pickup, add `--brush-store flat skin` to the carry query. Choose `tip`, `belly`, `skin` (the exterior) or `pocket` (between hairs). The trace includes paint still on the brush, its destination on the canvas and any later wipe. [Worked edge-wipe example](../outputs/paint-physics/Coat-access.md#replay-the-measurements)

For a two-paint load, set `color` to the base paint, `donor_color` to the second paint and `tracer` to the second paint’s **volume fraction**. For example, `{"op":"load","brush":"flat","color":"#dea6ab","donor_color":"#212647","tracer":0.5,"amount":0.86,"tip_fraction":1,"coat_fraction":0.15}` loads an even mixture by volume. Use `mode: "topup"` with a `range` across the ferrule to load neighboring bands separately. Putting one color toward the tips brings it out earlier in a run of strokes. A painting journal records these choices with the brush and support. [Replay a split load and two prints](../outputs/paint-physics/Mixed-load.md)

The oil flat prints a broader band while the tips and belly supply most of the paint. A thin exterior coat can leave narrower tracks after pickup. New journals save `wet_tip_shape: "exterior_fraction"` with the brush setup. [Registered oil close-up and contact profiles](../outputs/paint-physics/Wet-tip-width.md)

To rework fresh paint, bring pressure to zero and press down again over the trail. Keep the paint on the flat. The oil starter saves `wet_rework.contact_boundary` as `lift_off`, so the lift can sit inside one stroke or between two strokes. [Matched returns through wet paint](../outputs/paint-physics/Return-contact.md)

### Pressure, lean and rotation

For a dab, press in place, hold, and lift straight up. Moving sideways while lifting spends more of the same charge. The starter saves `pose_sampling: "contact_clock"` so a slow drift receives time for the bristles to settle. [Matched press, moving flick and two subsequent prints](../outputs/paint-physics/Pressed-flat.md)

For an edge-led lift, ease pressure and lean the flat toward one corner. The last loaded tracks can land to the side of the handle path. This four-action study shifts the handle half a brush width toward the opposite side, then prints twice from the same brush. It includes the prepared ground used for the comparison. [Replay and inspect the corner lift](../outputs/paint-physics/Corner-lift.md#replay)

To shift the weight partway across a straight mark, vary the sixth pose coordinate (lean) and return it to zero before lifting. On a lightly wiped 3 mm flat, sweeping between −0.45 and +0.45 moves the painted band about 1.25 mm. Reversing the sweep steers it the other way. [Wiped pull and level return from one charge](../outputs/paint-physics/Accepted-feed.md#an-artist-can-move-the-weight-across-a-straight-pull)

On a medium-wiped flat, try brief lean changes at steady pressure to interrupt parallel tracks. Start around +0.45, then −0.45, returning to level between changes. Use ±0.70 for more breakup. Spread each change over about half a brush width late in the pull and taper the final lift separately. [Matched pressure, track length and two more pulls](../outputs/paint-physics/Thick-tracks.md#shift-weight-between-the-edges-at-steady-pressure)

To vary the tracks within a loaded stroke, turn the ferrule partway from broadside and back through the body. The band narrows and opens again, and different hairs supply some of the same tracks. The replay example holds the charge for two more landings. [Angle changes, wet crossing and replay](../outputs/paint-physics/Track-takeover.md)

To keep a curved band broad, turn the ferrule with the bend so it stays broadside to the direction of motion. To narrow one part, roll toward the edge through that section and recover afterward. Set this with the fifth pose coordinate. Use lean separately to shift the weight toward the charged side of a wiped brush. On accumulated paint, the roll can also change how much old color comes through on the next pulls. [Native curve, two landings and wet carry](../outputs/paint-physics/Track-takeover.md#hold-the-path-fixed-through-a-change-of-direction)

### Inspecting paint relief

To inspect whether a texture comes from paint relief, send `{"op":"observe","light":{"azimuth_deg":180,"elevation_deg":25,"ambient":0.4}}` on a mapped ground. Set azimuth to 0 to light the same stroke from the other side. Set ambient to 1 to inspect the pigment color alone. Save the lamp in `canvas.light` to use it for replay. [Prepared-canvas examples and photographed comparisons](../outputs/paint-physics/Surface-light.md)

Use `paint.py relief-replay` to capture a painting's native surface and render it in FFrames. The default is freshly laid oil in soft Studio light. The replay pairs every captured color frame with its contemporaneous height, and supports close-up crops, a smooth camera tilt and shifting light.

```sh
python3 paint.py relief-replay capture my-painting.sqlite work/surface --journal
python3 paint.py relief-replay render work/surface work/relief.mp4 --long-edge 1920
```

The bounded `texture-replay` ZIP includes unlit pigment, paint height and a directional image for each frame. On a mapped version 2 canvas, the directional image uses the saved lamp or the current oil finish with cast shadows. Pass `--light AZIMUTH ELEVATION AMBIENT` to inspect the same paint under another raking light. A full `render --film-palette` also lights the calibrated pigment layers. Use `backings --film-palette` for a diffuse measurement. [FFrames setup and close-up recipe](../integrations/fframes/README.md) · [Native fields and Counterweight glints](../outputs/paint-physics/Surface-light.md#export-a-textured-passage)

### Changing a gesture

To leave a lighter passage and keep paint for the next one, ease pressure before reloading. In the earlier raw-cotton study, lowering the second pull from 0.58 to 0.20 let the third pull deposit 294 native volume units, up from 210 at steady pressure. [Four pulls from one load](../outputs/paint-physics/Depletion-tracks.md)

For a lighter streak within a loaded passage, use a partial-width charge. The example keeps the total amount of paint fixed and moves the lightly loaded fifth of the flat from one side to the other. The difference remains visible on the next pull without reloading. [Matched strokes and how to export the artist fork](../outputs/paint-physics/Contact-sampling.md#reproduce)

For a faint ending on a lightly charged flat, start easing pressure earlier while the handle is moving. In the prepared-canvas comparison this moved the broad film about 4.5 mm toward the middle of the stroke and used more paint from the brush. Turning the ferrule through the final brush width produced an angled ending and left more for the next two strokes. Inspect `last_stroke.peeling_sheet_sources` to see how much of the broad film came from the tips, exterior coat and belly. [Three replayable gesture edits](../outputs/paint-physics/Lift-supply.md)

A stroke also reports `last_stroke.release_timing`. Compare the mean deposit time and last deposit time for the moving film and the paint pinned to the surface. On a mapped ground the readout gives how much paint each route deposited after the hair center rose above the existing paint. The prepared light flat retained more paint for its next two landings when it travelled a shorter distance during lift. [Filmed flick and three travel settings](../outputs/paint-physics/Lift-width.md)

To move a stroke on the canvas, run `python3 paint.py move-stroke studies/artist-flat.json moved.json --at 5 --by-widths 0.75 0.25`. This moves the red crossing three quarters of a flat’s width right and one quarter down. Render the revised study to see how paint from the crossing reaches both later prints. A journal can preview the same edit with `{"op":"move-stroke","stroke":…,"by_widths":[0.75,0.25]}`. [Registered flicks and wet-crossing replay](../outputs/paint-physics/Flick-registration.md)

For an edge beside a quiet area, allow for wet paint being pushed beyond the bristles. The saved brush width is nominal, so it does not bound every deposited cell. Try previewing a small shift toward the painted side with the same pressure, charge and lift. For a 24-pixel flat, `by_widths: [0,0.25]` moves the stroke 6 pixels down, or 0.30 mm on the 50 µm ground. Inspect the quiet area in native pigment and raking views, and leave intentional wet joins unchanged. The visible edge moves too; choose the direction and clearance for the passage rather than treating a quarter-width shift as a guaranteed clean boundary.

To slow down one part of a stroke, run `python3 paint.py retime studies/artist-flat.json slower.json --at 5 --start-ms 250 --end-ms 485 --speed 0.5`. The flat takes twice as long through that interval. The edit preserves the path and the pressure, roll and lean at each original position in the timed gesture. A journal can preview the same edit before forking. [Timed wet crossing and two clean prints](../outputs/paint-physics/Pickup-on-lift.md#edit-the-speed-of-one-part-of-the-stroke)

To change just the pressure, run `python3 paint.py set-pressure studies/artist-flat.json lighter.json --at 5 --peak 0.31`. This scales one stroke’s pressure profile, including its lift. The path, roll, lean and timing stay fixed. A journal can preview the edit before a fork. [Brush inventory and matched receiver prints](../outputs/paint-physics/Print-pressure.md)

When a light pull joins highlights that should read as separate marks, try a brief full release at each intended break. Taper into and out of it at neighboring poses. Edit only those pressures in a journal fork, with the pressure-displacement setting and the rest of the gesture held fixed. Compare the breaks and later prints from that charge. The shorter contact can leave more paint available for those prints. [Matched painting and replay](../outputs/paint-physics/Depleted-tail-diagnostic.md#put-the-break-at-a-deliberate-release)

After a wet pickup, a light first landing can save color for the following stroke. On the same loaded-blue pickup, changing the first peak pressure from 0.31 to 0.93 moved most of the visible blue into that first print. Both paths and the second pressure curve stayed fixed. [Matched pressure edits and two clean prints](../outputs/paint-physics/Support-handoff.md#directing-the-next-print)

### Drying, ground and experimental contact settings

The starter saves a drying clock with the painting. Waiting reduces pickup from an undercoat. Once the simulated film is set, leveling it across neighboring cells leaves it set. The example uses a 60-second open time and a twelve-open-time cutoff. Actual working times depend on the paint and ground. [Timed crossings and two clean prints](../outputs/paint-physics/Leveling-age.md)

The oil starter saves `canvas.ground_map.tuft_surface` as `"firm_at_touchdown"`. A set layer contributes to tuft drag on the next landing. Individual bristles also sample the wet and firm interfaces as they move. Keep the material pitch at 50 µm for this ground. Use `view_divisor` on observations when you need a smaller preview. [Operating and resolution checks](../outputs/paint-physics/Firm-touchdown.md) [Buried-ground comparison and two clean prints](../outputs/paint-physics/Support-handoff.md) · [Same brush on bare, wet and set panels](../outputs/paint-physics/Coat-release.md#the-receiving-surface)

New oil journals save `canvas.ground_map.surface_response` as `"local_relief"`. Tip, flank and lift transfer respond to neighboring relief and paint already on the canvas. The tuft follows a broader surface grade. Journals replay with their saved transfer settings. [Prepared-ground controls, wet carry and a painted passage](../outputs/paint-physics/Surface-response.md)

The experimental `brush_feed.tip_affinity` setting keeps more of a partial charge at the tips. A value of `2` gives fuller successive pulls. It can also reduce the blue left on the second clean print after a wet crossing. [Eight pulls and a native painting passage](../outputs/paint-physics/Tip-refill.md)

Two experimental options improve numerical sampling of a moving bristle and wet pickup. The strongest visible discrepancy on the reference crossing is still the continuous red entry where the oil breaks into fine tracks. [Matched oil details, lift on two supports and replay settings](../outputs/paint-physics/Swept-transfer.md)

The experimental `wet_rework.swept_pressure_scope: "thin_film"` reduces repeating dots in thin marks by interleaving pressure and transfer at the saved `swept_pressure_um` step. The ordinary solve still handles thicker film. [Native marks, wet ridge and runtime](../outputs/paint-physics/Swept-pressure.md#restrict-pressure-substeps-to-thin-film)

An experimental gap model preserves more exposed ground as the flat runs dry. On a loaded crossing it leaves a much smaller pile ahead of the brush at fine resolution. [Matched marks, native oil details and an experimental replay](../outputs/paint-physics/Moving-gap.md)

Sliding contact can also be tested on the same gesture. The depth-resolved experiment moves the upper and lower colors at the expected speeds in a shear test. A narrow streak still blurs on reversal. A related squeeze experiment moves the expected fraction of lower pigment under a test plate and slightly worsens downstream color in scanned crossings. [Pressure and clean prints](../outputs/paint-physics/Pressure-layers.md) [Whole oil marks, streak profiles and two receiver prints](../outputs/paint-physics/Layered-slide.md)

## Comparison with physical oil

![Whole real oil stroke alongside its replay, with native details of the crossing and lift](../outputs/paint-physics/evidence/pressure-rim/Real-oil-crossing.png)

The real flat leaves a dark streak and a broken edge at lift. The engine carries the blue through the stroke, but its tracks repeat and the lift ends too evenly. The two lower rows show the original scan pixels beside the registered render. [Oil comparisons, three isolated thick-oil lifts and replay](../outputs/paint-physics/Pressure-rim.md)

To hold pressure longer on an existing release, run `python3 paint.py shape-lift studies/artist-flat.json /tmp/later-lift.json --at 5 --last-ms 75 --exponent 0.5`. An exponent above 1 releases pressure earlier. To keep the current pressure for the first half of that interval and still lift off at the original time, use `--hold-fraction .5` in place of the exponent option. These edits also work on a stationary lift. [Four filmed lifts and matched canvas trials](../outputs/paint-physics/Pressed-flank.md) · [Timed lift controls](../outputs/paint-physics/Receding-contact.md)

For a quick flick, add `--speed 2` to spend half as long in the selected release. For a slower turn, use `--speed 0.67`. The editor finds the last lift-off and clips the requested window to the final nonincreasing pressure run. An earlier contact and the duration of any later hover are preserved. A journal can preview `{"op":"shape-lift","stroke":…,"last_ms":75,"speed":2}` and receive a stroke with ordinary timed poses. [Release timing on four filmed paths](../evaluation/OIL.md#what-an-artist-can-change-at-lift)

An agent can edit the lift on one stroke and replay both versions. Across three thick-oil endings, releasing pressure two brush widths earlier raised the pale fraction from 20% to 48%. The scans averaged 73% and retained darker broken tracks. [Matched endings and replay command](../outputs/paint-physics/Lift-inputs.md) An agent can also turn the flat during the last brush width using `turn-lift`. [Six real oil endings and the next touchdown](../outputs/paint-physics/Terminal-turn.md) A measured tip-height profile can also drive the simulated flat. [Brush calibration and six oil endings](../outputs/paint-physics/Last-bristles.md)

An optional directional bend carries from lift to the next print. A quarter-turn in the air rotates the tip offset. [Experiment and measurements](../outputs/paint-physics/Retained-bend.md)

A whole curved oil stroke now has a registered replay on measured cotton relief. The weave breaks the broad tracks and a fitted blue profile improves thin-film color. The darkest blue on both sides of the bend still exceeds the model’s color range. [Whole stroke, close-ups and headless replay](../outputs/paint-physics/Tracks-on-cotton.md)

The agent can hold the ferrule angle through a curve, inspect the charge across the tuft and weigh the blue on the next two prints. [Headless controls and whole-stroke comparisons](../outputs/paint-physics/Ferrule-turn.md)

## Render a saved stroke

Run `python3 paint.py` from the repository root. The active renderer lives in `engine/` and compiles its bundled C++17 kernel on first use. The example paints a blue stripe with a freshly dipped flat, then picks up that blue with a second, red brush.

```sh
PAINT=paint.py
STUDY=outputs/paint-physics/evidence/pressure-rim/native-crossing-14.json
python3 "$PAINT" render "$STUDY" crossing.png
python3 "$PAINT" measure "$STUDY" crossing-fields.zip --layers
python3 "$PAINT" backings "$STUDY" crossing-backings.zip --at 4
```

A fresh `load` can direct part of its dose to the outside of the bristles. With `coated_contact`, that film can reach the ground between thread crowns. On thirteen blue stripes, it reduces the square pattern visible through the paint. A matched red stroke shows how far the brush carries that blue. [Matched oil scans and what the displacement trial changes](../outputs/paint-physics/Live-squeeze.md)

For a partial load, the agent can direct the fresh paint toward the tips and inspect how much reached them. A recorded 13.5 mg charge includes the paint densities and reservoir calibration needed to read all four stores in milligrams. [Tip placement and replayable example](../outputs/flat-oil-tip-load/README.md)

```sh
python3 "$PAINT" inventory outputs/flat-oil-tip-load/evidence/joined/2x/straight.json --brush flat --at 1
```

Use `regrid study.json fine.json --pixels-per-unit 8` with the same CLI to replay the canvas on a finer material grid. Then `render fine.json preview.png --view-divisor 4` produces a quarter-size view of the same wet paint. Crops and stroke edits stay in the fine study’s material coordinates. [Real oil endings, two clean prints and memory cost](../outputs/paint-physics/Material-pitch.md)

For wet overpainting, a study can set `wet_rework.full_contact_depth` in native paint-depth units. Each bristle can reach farther into a fresh coat as contact increases. Set `wet_rework.pickup_layers` to `"workable"` to recover a lower wet film after its cover has been removed. [Single-cover measurements](../outputs/paint-physics/Single-cover.md) The saved deep and shallow studies share a tagged blue stroke and two fresh red passes through revision 9. Each makes a different pressure edit, then prints twice on clean ground. [Blue on the two receiving strokes and comparison to real oils](../outputs/paint-physics/Wet-reworking.md)

```sh
python3 paint.py render outputs/paint-physics/evidence/wet-rework/deep.json deep.png
python3 paint.py measure outputs/paint-physics/evidence/wet-rework/deep.json underpaint.zip --at 9 --layers
```

The standard oil studio preserves the order of buried wet coats. A thin trickle displaced from a nearby stroke can then reveal the existing underpainting continuously. Pickup and pressure-driven movement use the same aggregate material stores. A version-two study specifies this with `wet_rework.buried_optics: "ordered"`. The separate `--oil` starter with resting leveling uses aggregate optics. [Street and heron comparisons](../paintings/studio-commissions/README.md) · [Earlier curtain and snow-dab replays](../evaluation/authoring/Quality-trials.md#keep-the-color-of-wet-coats-in-order)

To find thin places on a saved stroke, use `backings --film-palette` with a matching two-paint palette and a crop. It reports material gaps, mean physical thickness when available, and how much backing contrast survives through the paint. The same observation is available inside a painting journal. [Nine-pass example, physical units and replay commands](../outputs/paint-physics/Brush-hiding.md#what-the-agent-can-measure)

For an experimental measured-paint replay, the lapis and red-lake study uses fitted optical coefficients from oil drawdowns. Supply its palette to see the thin layers over the prepared ground. [Render command, reference swatches and thickness assumptions](../outputs/paint-physics/Flick-optics.md#using-the-measured-paint-study)

## Edit a stroke

The example puts down the blue stripe in the first two actions and loads the red brush in the third. Start a journal, fork revision 3, then send a new stroke to paint across that same wet blue.

```sh
printf '%s\n' '{"op":"quit"}' | python3 "$PAINT" serve painting.sqlite --study "$STUDY"
python3 "$PAINT" fork painting.sqlite 3 changed-lift.sqlite
python3 "$PAINT" serve changed-lift.sqlite
```

The live process reads one JSON object per line. An edit has a stable request ID. The five numbers in each point below are milliseconds, canvas x, canvas y, pressure and ferrule angle in degrees. The coordinates in this illustrative edit are pixels of the saved 2× study.

A saved painting can reopen directly to a verified local preview. An exact retry with its preview disabled and a stale revision guard are handled from the verified action log. The first edit or material inspection needs the live brush and canvas. Keep the session open through several strokes. A clean close after 10 seconds of uncached simulation work saves a restart file up to 64 MiB, which the next ordinary session can reuse. For a larger painting or a manual save point, choose `serve --checkpoint-mib 2048 --progress`, send `{"op":"checkpoint"}` and reopen with the same budget. The journal always keeps your painting's configuration and revision chain. [Restart instructions](../Agent-guide.md#resume-a-long-painting) · [Recent build fixtures](../tests/fixtures/recent-journals/README.md)

```json
{"op":"stroke","id":"my-lift","brush":"receiver","if_revision":3,"points":[[0,393,110,0,30],[100,355,175,0.8,30],[500,220,390,0.8,30],[750,145,530,0.22,30],[820,135,550,0,30]]}
{"op":"observe"}
{"op":"quit"}
```

To paint from a clean canvas with the same brushes and wet-paint settings, run `python3 "$PAINT" fork painting.sqlite 0 blank.sqlite`, then `python3 "$PAINT" serve blank.sqlite`. Revision zero contains the ground and two empty brushes.

For a study with a physical charge calibration, `weigh` returns base and donor masses on each brush, on the canvas, supplied and wiped. The measured-load example includes a complete eight-traversal gesture.

```sh
python3 "$PAINT" weigh outputs/flat-oil-charge/evidence/flat-E-eight-traversals.json --at 1
```

## Physics and evidence

The regression command reports the kernel, compiler and platform, checks the wet-paint and journal behavior, and checks decoded RGB on three version-one archive fixtures. Use `--strict-reference` for exact historical replay on the reference host. Current oil appearance is evaluated separately against physical marks. Add `--performance` to also time 1,024 strokes and a journal fork and replay at 1080 × 1920 and 2160 × 3840.

```sh
python3 paint.py regress --strict-reference --output regression.json
```

- [Pressure-driven displacement, grid refinement and thick-oil endings](../outputs/paint-physics/Pressure-rim.md)
- [Earlier native oil detail and displacement under live bristles](../outputs/paint-physics/Live-squeeze.md)
- [Wet-layer reworking, loading delay, displacement and replay cost](../outputs/paint-physics/Wet-reworking.md)
- [Wider flat at fixed paint load, photographed oil edges, sliding and squeeze-flow checks](../outputs/paint-physics/Brush-displacement.md)
- [Earlier comparison of wet-bristle contact, thirteen oil crossings, single-fibre coating data and three-scale replay](../outputs/flat-oil-dip/README.md)
- [Matched oil lifts, two-backing measurements and an experimental finite-film rendering](../outputs/flat-oil-contact-film/Optical-lift.md)
- [Earlier wet-contact model, real oil comparisons and remaining errors](../outputs/flat-oil-contact-film/README.md)
- [Weighed loads, transfer and brush discharge experiments](../outputs/flat-oil-charge/README.md)
- [Research roadmap](../outputs/paint-physics/Roadmap.md) and [engineering progress](../outputs/paint-physics/Progress.md)
- [Historical color and texture studies](../outputs/flat-oil-color-texture/README.md) and [stroke-specific lift replay](../outputs/flat-oil-microrelief/evidence/artist-lift-01/Replay.md)

The versioned directories keep earlier engine sources, their gestures and their recorded evidence together. The default render needs the bundled source and the chosen study. The image-analysis tools for the current comparisons additionally use Python 3.11 or newer, NumPy, Pillow and Matplotlib. The published comparison scores can be recomputed from the included sampled fields.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install numpy pillow matplotlib
.venv/bin/python bench/oil_reference.py work/overnight/RealBrush.zip
```

To replay all thirteen source-image comparisons from the authors’ data, place Princeton’s original archive at `work/overnight/RealBrush.zip`. Its SHA-256 is `24e582caf45d391982776c7ba761139fb8cd532a5166964fec0a11ffc1f16928`. Other historical studies identify their raw experimental inputs in their individual methods and source records. The checkpoint includes engine source, stroke documents, evaluation code, numerical results and comparison evidence. Large source downloads, local runtimes, machine binaries and the rendered art-video gallery stay with the working project. [Dataset download](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/Dataset.zip) · [RealBrush authors and project](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)
