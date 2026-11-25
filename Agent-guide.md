# Paint with Bristle Paint

Keep one live journal open for a painting. Its brushes and tools retain paint between strokes. A new journal starts with a single general-purpose oil flat. To choose a toned panel and your own brush or knife sizes before the first stroke, open the journal with `--setup kit.json`. Use `--context` to start with the saved setup and head. The process reads one JSON object per line and sends one response per request. [Example kit](Tool-capabilities.md#choose-a-panel-and-tools-before-painting)

```sh
python3 paint.py serve painting.sqlite --context
```

Use `brushes_px` for the available brush names and widths. Paths and crops use material pixels, with x increasing right and y increasing down. A point is `[ms, x, y, pressure, ferrule_angle_deg, optional_lean]`. Start the clock at zero. Pressure is 0 to 1 and lean is −1 to 1. At 90° the flat presents its broad face to a horizontal pull. Use `cell_pitch_um` when the saved support has a physical scale. A smaller preview leaves the path coordinates and simulation grid in material pixels.

The saved width describes the nominal flat. For a fine mark, try the angle, pressure and charge in `preview-stroke` and inspect the crop at native size. To draw a curve, send `{"op":"capabilities","operation":"stroke"}` and adapt its `path_example`. The four cubic controls set the ends and tangents. The ferrule turns with the curve, or you can hold it at a fixed angle. A committed stroke returns an `image` path you can open directly.

## Paint from imagination

For original work, use the brief, your imagination and what appears in your own journal. Let a detail of the prompt decide how the painting should feel or where the eye should go. If the layout is open, imagine two different arrangements of the large shapes and choose the one that does more for the brief. Use the [oil reference atlas](Oil-reference-atlas.md) for a requested study of real artwork. The [native swatches](Swatch-sheet.md) are a way to choose a contact or charge.

**Work stroke by stroke.** Decide what each consequential mark does in its passage. Place it, then look before committing the rest of the passage. Choose its start, direction and release to describe a plane, an edge or a change in the light. Let related marks share a charge when you want the color or strength to change across them. Reach for a wipe, top-up or fresh load when you can name the effect it will give the next mark. Use form-aware paths and small batches for a family of marks you have already seen work in that passage.

## Finish from visual evidence

- **Make the block-in earn its detail.** Open the actual thumbnail. Check where the eye lands, then find the silhouette, opening, overlap or contact the viewer needs to understand a main form. Check a quiet supporting form the same way. When a form bears weight or occludes another, follow the visible edge into and out of the contact. Try the stronger construction while the painting is still simple and inspect it again after finishing. [Matched bird and barrel trial](evaluation/authoring/Quality-trials.md#check-the-supporting-edge-before-detail)
- **Check a key treatment before repeating it.** Decide whether this passage needs new paint, a wet join or paint lifted away. Open the same native crop in standard and raking light if body or texture drives the decision. Use the result to choose contact, pressure and charge for the next strokes. [Paired observation requests](Swatch-sheet.md#try-one-in-the-engine)
- **Choose the last consequential edit from the whole.** Look at the full painting and a native detail together. Point to the specific edge, light or shape that weakens the intended read and name a passage worth keeping. Try the edit on a fork when two outcomes are plausible. Keep the version that reads better at the size the painting will be seen. [Finish a painting](Finish-a-painting.md)

At the first readable painted block-in, before accents or texture, open the whole and one native crop of a junction that matters to the brief. Record the before revision, crop and one plausible wrong reading of that junction. Name the single visible cue that would distinguish the intended reading and a nearby passage to preserve, with its crop. If the cue is weak, make one focused pass of at most six painting strokes to establish it. Open the same whole and crop at matched scale and light immediately afterwards, record the after revision and say what changed before moving on to detail. If the cue is already clear, record how you can see it and leave it alone. [Blinded early junction trial](evaluation/authoring/quality-evidence/early-junction/RESULTS.md)

If you still have two plausible readings of an important connection, a fresh reader can see the brief and the actual painted block-in. Ask what reads first and which single relationship remains unclear. Use that observation to choose your own correction before committing the detailed marks. [Early reader trial](evaluation/authoring/Quality-trials.md#soundings)

## Paint the background in value masses

Decide which part of the background catches the light, which recedes, and where it needs to support the subject's edge. Name those shapes before writing the stroke routine. A quiet wall might need a cool shadow and one broad patch of reflected light. A court needs a receding plane and room for the cast shadow.

1. **Lay in the big shapes first.** Use a broad flat and a few premixed colors. Overlap strokes within each shape and carry the same charge where the color belongs to the same mass. Spend the strongest contrasts and thickest paint where the scene needs them.
2. **Join neighboring masses locally.** While the paint can still move, make a few broad passes through selected joins with a lightly charged brush. Wipe or reload when the carried paint would muddy the next color. Keep some edges soft and some firm. A thin film or an exposed bit of the prepared ground can give a quiet passage room.
3. **Give directional marks a reason.** Follow a cloud belly, the turn of a surface, a reflection or the fall of a shadow. Save long parallel pulls for features that actually run that way. Group short marks around local planes or changes in light. A grid of shorter, jittered strokes can still show the original rows.
4. **Look before adding detail.** Inspect the block-in at thumbnail size for large shapes and the subject's silhouette. Inspect a native-size quiet patch and one transition for repeated furrows, repeated endings and gaps. If rows or evenly spaced patches dominate, rework the underlying masses and joins while the painting is still easy to change.

The same approach works with hand-placed gestures or form-aware procedural planning.

If a thin quiet passage will expose prepared ground, choose its tone when creating the study and check a few native marks against it. A similar ground hue can keep fine gaps subdued while the same relief remains visible under raking light. [Toned-ground comparison](Backgrounds.md#work-that-way-in-bristle-paint)

## Make a wet crossing and carry its paint

These seven actions fit a fresh 600 × 300 oil journal. Blue is tagged so its pickup and release can be measured. Two clean pulls use the remaining red charge and the blue it picked up. Inspect the new passage before deciding whether to load again.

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

`load` replaces the specified charge by default. Use `mode: "topup"` to add paint to the current charge. A `range` such as `[0,0.5]` follows the ferrule through rotation and works with `load` or `wipe`. A ranged replacement leaves older paint outside the charged area. When the next accent needs a clean color, wipe the whole brush before the partial load. Use a fractional wipe to trim a color or deliberately keep one edge charged. `inventory` reports the brush stores. Its bins help you find which side has paint left.

If light pulls fade on one edge, check the stored charge before reloading. Positive lean favors the end of the brush range near 1 and negative lean favors the end near 0. Try the fuller edge on a test strip or a fork and check the next two pulls from the same brush. On a selectively topped-up brush, staying on the charged edge can give a stronger mark. [Compared pulls and a painted passage](outputs/paint-physics/Light-contact.md#put-the-other-edge-down-on-the-next-pull)

For a family of related marks, try successive pulls from a single charge. Read the second or third pull in context and check `inventory` to see where the remaining paint sits in the brush. Keep a fading or mixed mark when it serves the passage. Top up when you need body, and reload when you want a clean color change or equally strong separate accents. [Eight matched water marks](evaluation/authoring/Craft-trial.md#eight-water-marks-from-one-charge)

To check a run you already painted, replay it with selected repeated loads omitted. Compare the native appearance, paint deposited and picked up, and the charge left on the brush. Inspect again at the finished head if other strokes cross the passage. [Replay a charge comparison](evaluation/authoring/Quality-trials.md#compare-loads-in-a-painted-passage)

For a broad plane that turns gradually, try loading successive related values into overlapping ferrule ranges and feathering their joins. Use one connected pull along the form. Compare the first mark at native size to see which side takes the lighter paint and whether the color turn holds through the release. Adjust the charge or the pose when a band or ending reads through unintentionally. [Matched single-tone and split-charge wax](evaluation/authoring/Quality-trials.md#repairing-the-last-curl)

## Spread, scrape or lift with a second tool

Save a `tools` map in a study and start it with `serve JOURNAL --study STUDY`. The normal oil preset contains the flat. Use the same mapped oil settings when adding tools. On its 50 µm grid, one starting pair is a 48 × 28 px knife with 150 native volume units and a 38 × 22 px pad with 95 units. Width follows the pose angle and depth runs across it. Check `settings.tools` in `context` for the saved setup.

- **Knife.** Load a named knife, lay the face down with lean near zero, and pull a short plane. For a scrape, clean the knife and increase absolute lean toward 0.95. A moderate face-down pull on a receiver prints some of what you picked up.
- **Pad.** Save `"pickup_allocation":"proportional"` on a new pad to spread remaining capacity across its contact. Start clean. Touch once at low pressure for a blot. Drag across a fresh coat to thin it, then paint into the revealed area. As the pad fills, its pickup falls and it can leave a weak print. Clean it before the next lift when you need full uptake.

Use `{"op":"stroke","tool":"pad","points":[[0,140,43,0.32,90]]}` for a canvas dab, `{"op":"inventory","tool":"pad"}` to check what it holds, and `{"op":"wipe","tool":"pad","fraction":1}` to send that load to disposal. Give journal edits the usual request IDs. The same tool names and retained charges survive replay and local checkpoints. The first models handle workable bulk paint. Compare a mark before enlarging the contact or working on a high ridge. [Knife panel and recipe](outputs/paint-physics/Painting-knife.md) · [Pad panel and recipe](outputs/paint-physics/Canvas-wiping-pad.md)

### Choose a contact for the mark

Use the ordinary knife for a broken scrape. Save `"profile":"card"` on a knife for a fuller band over set relief, or `"profile":"compliant_edge"` for a thinner, more even film. Wet terminal ridge peaks remain sensitive to movement sampling. [Blade controls and settings](outputs/paint-physics/Blade-profiles.md)

Use a seeded sponge for irregular dabs and short foliage edges. Rotate the same sponge to turn its pore pattern, and change pressure to vary coverage. The pad remains the softer lift. [Sponge and pad comparison](outputs/paint-physics/Porous-sponge.md)

For distinct, stronger tracks use `"firm-sparse-v1"` in the study’s `brush_profiles` map. Use `"compliant-dense-v1"` for wider, lower-relief contact at moderate pressure. The profiles change capacity, so match the supplied paint when comparing the marks. [Profile settings and matched loads](outputs/paint-physics/Brush-profiles.md)

## Choose a wet reworking recipe

Use a fresh observation to name the working area and the neighboring shape to preserve. Check the saved head, tool width, retained load and age of the passage. Fork at that head, and inspect both rectangles after one pass.

| Intended mark | Starting move |
| --- | --- |
| Lay in a mass | Load a flat on prepared ground. Lead in at low pressure, set the broad face across the pull and taper at the exit. |
| Drag a wet edge | Wipe the flat into disposal, then use a short oblique pull with moderate pressure along the edge. Inspect the thinner edge and the paint carried out of it. |
| Pick up and print | Touch the tagged wet donor with a clean sponge, lift to zero pressure, then make a new dab at a separate receiver. Try a second print before reloading or wiping. |
| Lower a knife ridge | Clean the knife, angle the edge, and run a firm bounded pass across the fresh ridge. Check both lowering and the displaced paint beside the mark. |
| Thin with a pad | Start with an empty pad and drag through the wet veil. Check the exposed underpainting. Place the next color with a separate charged brush. |
| Scumble | On dry prepared relief or set paint, leave a small charge on the flat, then skim with light pressure. Inspect whether the underlying value still reads through the film. |

A canvas lift is a `stroke` with a pad, sponge, blade or brush. A tool `wipe` discards its retained load. End the pickup gesture with zero pressure and start the receiving gesture separately when your intent is to lift and recontact. For a continuously pressed turn, keep its true pose history and check actual pickup before counting on carry. The saved oil-fast brush remains the general starting point. [Runnable recipes, controls and Cutbank revision](evaluation/wet-recipes/README.md) · [Pressed-return limits](outputs/paint-physics/Pressed-return-resolution.md)

## Revise a gesture from feedback

Read saved setup and recent actions with `{"op":"context"}` in the live process. To recover the crossing above, send `{"op":"context","action_revision":5}` or run this from a new shell.

```sh
python3 paint.py context painting.sqlite --action 5
```

The response gives the journal head and eight recent action summaries. `selected_action` includes the exact stroke, its revision and the parent revision and digest. Use its pose coordinates to choose a native crop that covers the area you want to compare.

For “lift earlier on this stroke,” run one operation on the saved journal. The destination is a new directory.

```sh
python3 paint.py revise-stroke painting.sqlite earlier-lift \
  --at 5 --edit '{"op":"shape-lift","last_ms":145,"exponent":2}' \
  --crop 24 36 568 228 --full --progress
```

The tool verifies the journal, forks before the stroke and replays every later action. The branch starts from the same brush charge, paint layers and elapsed time. Use `--if-revision-id` with the head digest from `context` to require that exact source version.

- Open `revised.sqlite` with `serve --context` to continue painting. Keep the original journal as the baseline.
- In `comparison.json`, `frames` points to matched native crops right after the edit and at the finished revision. The original is on the left of each comparison. Use `--full` to save both finished paintings at native size during the same replays. The `full_images` field gives both paths.
- Use `--progress` for revision counts during each replay. Updates go to stderr, and the completed comparison receipt is the single JSON response on stdout.
- `strokes` compares the edit and up to two later strokes from that brush. Check the deposited paint, tagged pickup and release, and tip, belly and outer paint stores. `after_load_or_wipe` flags intervening brush operations. Transfer values are in native volume units.
- Use explicit points or `resample` to revise a knife, pad or sponge stroke. The receipt identifies the saved tool and tracks its own later landings and retained load. Bristle traces are for brush strokes.

Use an `exponent` above 1 to release pressure earlier within the last `last_ms`. `turn-lift` changes the ferrule angle near release with `widths` and `degrees`. `taper` eases the pressure over a distance in brush widths. `set-pressure`, `retime` and `move-stroke` isolate other changes. Supply `--edit-file` for a saved JSON request, including `{"op":"stroke","points":[...]}` if you want to supply new poses for the same brush.

Lean toward one edge near release to steer a tapered ending while holding the path and pressure envelope. On the matched wet crossing, a later lean split the thicker part of the ending into two tracks above a connected thin film and kept blue carry within 1.5% of the straight lift on both following prints. Try the timing on a scratch mark or fork. [Terminal lean comparison](outputs/paint-physics/Depletion-terminal-lean.md)

In the reference run, `last_ms: 145` and `exponent: 2` kept blue pickup at about 112 native volume units. The two later prints went from 19.55 and 5.18 units of blue to 21.83 and 5.62. Looking at the edited stroke alone would miss that change in the charge it left for later marks.

### Revise several strokes as one passage

If a fold, silhouette or overlap takes more than one gesture, put the related stroke changes in one JSON file. Each `at` is an existing stroke revision in the source journal. Replace the example revisions and values with those you've inspected.

```json
[
  {"at": 188, "edit": {"op": "set-pressure", "peak": 0.61}},
  {"at": 190, "edit": {"op": "set-pressure", "peak": 0.56}}
]
```

```sh
python3 paint.py revise-strokes painting.sqlite softer-bearing \
  --edits-file edits.json --crop 186 291 270 220 \
  --guard-crop 487 199 231 309 --full --progress
```

Add `--if-revision-id` with the saved head digest to require that exact source. The fork replaces the listed gestures in journal order and replays the intervening and later actions. Open the native pairs after the first edit, after the final edit and at the finished head. An early improvement can disappear as the later paint crosses it. Use the full views to check that the revision still serves the painting.

Repeat `--guard-crop` to compare several places you intend to preserve. The receipt reports exact comparison of finished RGB, paint amount and free height on a mapped support. A false result tells you to inspect the later paint in that region before keeping the fork. The receipt includes the edited strokes and up to two later strokes after the last edit on each brush or tool.

## Choose how much to inspect

| Question | Tool |
| --- | --- |
| How does the new mark look in the painting? | `observe` with `view_divisor` for an overview, then a native `crop` for track and edge detail. |
| Is a pale passage thin or actually open? | `observe` with `paint_summary` for the amount and positive cells. For a closer diagnosis, use `measure` on a crop to compare amount, occupancy and appearance. |
| Did a wet pass build paint where I wanted it? | Subtract `last_stroke.picked_up` from `last_stroke.deposited` for the whole stroke. Use matching `observe` crops with `paint_summary` before and after to check the region you meant to thicken. |
| Has the flat lost its charge, or is the paint farther up the brush? | `inventory` before another `load`. Use `bins` to inspect the charged edge and `weigh` when the setup has a mass calibration. |
| Did blue move onto the brush and into later marks? | `carry` with `after` set to the donor stroke’s revision. Bound the `source` or `receiver` to answer a location-specific question. |
| Which bristles made the mark, and what sits underneath it? | `trace` or `measure` with `layers` on a small crop. These detailed reads can replay history and generate large files. |
| What did the surface look like as the stroke formed? | `texture-replay` on a bounded revision interval and crop. It saves the pigment and surface height at each frame. |
| How do I replay a painting as a lit 3D surface? | Use `relief-replay capture` from a saved study or journal, then `relief-replay render` for an MP4 or `relief-replay still` for a detail. [FFrames setup and close-up recipe](integrations/fframes/README.md) |

A live `observe` with a crop and a brush `inventory` are the usual paint–inspect loop. Pass the PNG path in the `image` response to your image viewer while the session stays open. `context` can read a saved journal before a preview is rendered. The first material operation after a cold reopen can reconstruct the painting, so keep the live process open while you work.

An edit receipt with `ok: true`, its revision and a `preview_error` means the stroke was saved. Observe the current painting or retry with the same request ID to recover the preview.

### Preview a stroke on the current paint

Use `preview-stroke` to try a landing, lift, or new contact at the live head. Supply one stroke with any preceding load or wipe actions as ordinary native action bodies. Set the expected revision to the head you inspected. Replace the coordinates below with the working crop and, if useful, a separate crop to check for spill.

```jsonl
{"op":"preview-stroke","if_revision":12,"actions":[{"op":"load","brush":"flat","color":"#ad6343","amount":0.55},{"op":"stroke","brush":"flat","points":[[0,80,100,0,85],[40,94,102,0.46,85],[176,143,116,0.42,102],[225,163,123,0,115]]}],"crop":[60,72,127,78],"guard_crop":[25,25,24,28]}
```

Open `before_image` and `image` at native size. `rgb_change` counts the visible changes and gives their canvas bounds within the requested crop. The optional guard tests exact RGB, paint amount and, on a mapped ground, free-surface height. Use the same `light` setting for both views when checking relief. `trial_stats` includes simulated pickup, deposition and retained paint.

The trial uses a temporary copy of the wet layers and held charge. To keep it, send the returned `keep` object verbatim. For named alternatives, send `variants[i].keep` from the one you choose. The engine records the ordinary actions together and checks that the painting still matches the one you saw.

To compare paint loads or pressure profiles, send `variants` in place of `actions`. Name each alternative and give it its own load, wipe and stroke sequence. Each sequence starts from the same head with its original wet paint and retained charge.

```jsonl
{"op":"preview-stroke","if_revision":12,"crop":[60,72,127,78],"overlay":true,"variants":[{"label":"Light skim","actions":[{"op":"load","brush":"flat","color":"#ad6343","amount":0.25},{"op":"stroke","brush":"flat","points":[[0,80,100,0,85],[85,109,105,0.22,85],[225,163,123,0,115]]}]},{"label":"Fuller pass","actions":[{"op":"load","brush":"flat","color":"#ad6343","amount":0.55},{"op":"stroke","brush":"flat","points":[[0,80,100,0,85],[85,109,105,0.46,85],[225,163,123,0,115]]}]}]}
```

Open `comparison_image` for the original crop followed by the variants in request order. Every panel uses the same native scale, crop and light. The reply also includes the separate variant images and their paint, RGB-change and optional guard results. With `"overlay":true`, `overlay_image` tints the pixels whose rendered RGB differs from the original within the crop. The same flag works for a single `actions` preview. Send up to four variants and choose a smaller crop if the combined image exceeds 16,777,216 pixels.

If a fine stroke shifts wet paint around a detail you want to keep, compare its usual contact with the same brush stroke and `"pressure_displacement": false`. The option keeps that stroke's bristle contact, pickup and deposition active while skipping pressure-driven redistribution. It is saved with the action. The next stroke uses its own setting. [Guarded bell example](evaluation/authoring/Quality-trials.md#keep-the-fine-mark-within-the-edge)

## Resume a long painting

After 10 seconds of accumulated brush simulation or replay, closing the ordinary studio cleanly saves one local restart file of up to 64 MiB. The next session can recover the paint and brush stores from it. To choose a larger budget and save at a particular revision, start the manual checkpoint mode shown below.

```sh
python3 paint.py serve painting.sqlite --context --checkpoint-mib 2048 --progress
```

After a passage, send `{"op":"checkpoint"}` before `quit`. It saves the brush stores, layers and wet paint at the current revision, and gives the path and size. This takes time on a dense canvas. Use the same `--checkpoint-mib` option when reopening. `context` is still immediate. The first operation that needs material state reports `checkpoint_status`, including the restored revision or why it replayed the journal. Saved actions after the checkpoint replay automatically.

There is one local file per journal. A successful save replaces it. The journal is the file to keep, export or share. The checkpoint is disposable and works with its own local build and journal. A missing or stale cache falls back to ordinary replay. `--progress` prints the replay count and checkpoint steps on stderr and keeps stdout as JSON. Forked journals have their own caches.

The 1000 × 660 *Thaw at Dusk II* used 47 MiB. Dense paintings can use much more because the size depends on coverage and paint layers. Start with 512 MiB for a modest canvas or 2048 MiB for a dense 2400 × 2400 painting. The writer leaves a 256 MiB disk reserve.
