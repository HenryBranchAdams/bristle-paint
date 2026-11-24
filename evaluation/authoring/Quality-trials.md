# Consistent quality in original paintings

The guidance work is closed. Both blinded model reviewers favored the early junction check in three of four pairs, and the check was added to the artist guide. In the later trial, both blinded model reviewers preferred the ordinary finish at native size on both subjects. Keep the current workflow. Consistently strong native-size finish across subjects remains unproven. Resume controlled comparisons when a real painting exposes a reproducible defect and there is a specific change worth testing. [Early junction results](quality-evidence/early-junction/RESULTS.md) · [Stopping report](quality-evidence/native-finish/Results.md)

The first failure case was *The Last Curl*. The smoke leads, as requested. In the original, the wax ends in blunt marks, the saucer's rim and bowl merge into one brown patch, and their contact with the table is unclear. The repair worked within the original shadow values and protected the smoke and the existing focal order. [Original painting and replay](Prompt-study.md)

## Work from what fails in the image

Open the actual painting at thumbnail, full and native size. Follow a consequential shape from its silhouette to its interior turn and its contact with the next form. In a quiet area, a small value change or a well-placed edge can establish the form. An unfinished silhouette, an unexplained change of plane or a stamp-like end still matters when it undermines the scene.

Try a bounded change from the saved head. Record the visual problem, the material operation and the effect in the whole painting. Compare the same crop under matched light and protect nearby work that already reads. Capture color and native height when an edit is supposed to affect the paint physically. If a change improves the crop and distracts in the whole, try another handling or keep the saved version.

A reusable technique should identify the visual condition where it helps, the first native gesture to try, and what to inspect to decide the next mark. Examples can teach a closed curve with a lost edge, a convincing junction, a turning plane made from a shared charge or a smaller accent with enough body. The artist chooses the composition, degree of detail, marks and tools. Stock paths and sample paintings stay outside fresh assignments unless they are the condition under test.

## Run fresh trials in rounds

Keep the original attempts, exact guidance, brief, preview, tool kit and action history. Start with a fresh baseline and retain the original diagnosis alongside the revised guide. Use matched assignments where a single change needs testing. Follow them with new briefs that require different handling, such as fabricated objects in space, moving figures and atmosphere. Keep the journal, full render and a native view of both the focal passage and a consequential secondary form. Log and keep outright failures.

In each round read the images before looking up the conditions. Ask what leads, whether the quieter forms still hold together, where a repeated stroke or seam weakens the picture, and whether the handling suits this particular brief. Independent approval of a changed crop is useful evidence when the full painting also works better. Judge all-brief consistency across successive fresh runs and held-out subjects before treating the default route as reliable. Replay and paint accounting establish where the marks came from.

## First round

- **Failure case.** Fork *The Last Curl* at its verified saved revision 111 and compare the candle repair with the original.
- **Baseline.** An independent artist works from the current released guide on a rainy bicycle and bakery brief. Retain the result at its chosen finish before introducing new authoring guidance.
- **Guidance trial.** A second independent artist gets the same bicycle brief, setup, time target and guide, with a [short amendment about quieter forms](Quiet-forms-candidate.md). The artists choose their own compositions, palette, strokes and finish. One result per condition can uncover useful differences and failure modes. Further matched and held-out runs are needed to measure repeatability.

### Repairing The Last Curl

![The Last Curl at native size before and after reworking the candle and saucer](quality-evidence/last-curl/compare-native.png)

The original broad shapes left the rim broken into dabs and the body of the candle segmented into flat patches. The repair puts a muted, continuous arc across the brass and keeps local light at the near lip. One soft brush carries several related wax values across the ferrule, then lays them down in a continuous stroke along the candle. This makes the turn across the wax read more continuously. The contact shadows beneath the saucer and the spent match make both sit more firmly on the table. A hard vertical paint boundary remains on the candle's shadow side at native size. [Whole paintings](quality-evidence/last-curl/compare-full.png) · [Matched raking light](quality-evidence/last-curl/compare-rake.png)

Earlier branches with broad strokes close to the wick reached into the smoke despite their commanded centerlines staying below it. Another branch lifted paint and overpainted the front of the candle, leaving a U-shaped mark that looked hollow. The selected revision 213 retains the first 111 actions and matches the original albedo and free-surface height across all 97,800 cells above row 326. The reconstructed painting also matches the selected journal's full PNG. Use exact state to check a protected passage where a soft contact extends beyond the handle's path. [Verification receipt](quality-evidence/last-curl/verification.json)

For a small accent, the repair artist compared a full-width load with a centered range (`[0.34, 0.66]`) at the same initial dose per loaded hair. On this path over painted ground the reduction in total charge and charged width brought the median bright core from 12.5 to 9 pixels. Peak contrast in the red channel was similar. Test the actual footprint before placing a narrow mark at a junction. [Matched swatches](quality-evidence/last-curl/charge-comparison.png) · [Measurements](quality-evidence/last-curl/charge-comparison.json)

![Same wax pose with a single tone and a split charge in native color and relief](quality-evidence/last-curl/wax-tone.png)

The wax at revision 207, the same new stroke loaded with one midtone, and the selected split charge appear from left to right. The middle condition uses `#74604f` for all four loads in the repair's final sequence. The two strokes use identical loading ranges, feather, timing, contact and film settings. Their native height matches exactly across the 80 × 86 wax crop at `[73,331,80,86]`. One tone smooths the joins and still reads as a flat strip. The feathered neighboring tones give the stroke an interior light-to-shadow turn. This comparison demonstrates control over color placement at an unchanged paint relief.

Replay the selected repair with the original prepared support and its action suffix.

```sh
python3 evaluation/authoring/imagination_prompt.py work/last-curl-check
python3 - <<'PY'
import json
from pathlib import Path

folder = Path("work/last-curl-check")
evidence = Path("evaluation/authoring")
blank = json.loads((folder / "blank.json").read_bytes())
original = json.loads((evidence / "imagination-evidence/directed-actions.json").read_bytes())
suffix = (evidence / "quality-evidence/last-curl/repair-actions.jsonl").read_text().splitlines()
(folder / "repaired.json").write_text(json.dumps(dict(blank, actions=original + list(map(json.loads, suffix)))))
PY
python3 paint.py render work/last-curl-check/repaired.json work/last-curl-check/repaired.png
```

A later attempt to redraw the wax lip and drips added blocky value marks and reached the protected upper region. Two low-contrast pulls along the shadow boundary gave the candle a quieter turn while keeping the lit wax. Revision 219 keeps that edit. The upper 97,800 sites match the original in native albedo, directional color and free-surface height. The big front face still reads smoothly at native size. Append the [two-stroke finishing suffix](quality-evidence/last-curl/shadow/actions.jsonl) after the earlier repair actions to replay the current selection. [Whole comparison](quality-evidence/last-curl/shadow/whole.png) · [Native comparison](quality-evidence/last-curl/shadow/native.png) · [Replay receipt](quality-evidence/last-curl/shadow/receipt.json)

### Shallow curved edge

![Four ways to handle a shallow curved edge in native color and raking light](quality-evidence/shallow-rims.png)

In the first two panels the front arc uses one stroke at the same load, speed, pressure and path. Turning the ferrule produces little visual gain for this shallow arc. In the third panel the brush keeps the same initial charge but lifts twice inside the arc. The internal gaps and rounded ends remain visible under both views and break the shape into three marks. In the fourth panel a dimmer continuous turn carries the geometry and a shorter, lighter pull describes the near edge. That treatment changes paint, path and contact together. Try it in a passage where the edge needs to read in shadow.

The native height confirms that the two visible interruptions in the third panel are gaps in the paint. Across the interior of the arc (`x=181…298`), the maximum thickness in the seven-pixel band about the commanded curve dropped below 1 µm in two runs, six and seven columns wide. Neither continuous bright stroke had such a gap. Median band maxima were about 68 µm in both bright versions and the muted treatment. Quiet color alone can therefore hide a substantial ridge in the standard view.

```sh
python3 paint.py build
python3 evaluation/authoring/rim_study.py work/shallow-rim
```

The script saves the exact native gesture documents and renders one crop per condition. The upper row is native albedo and the lower row uses the same native relief lighting. This scratch study isolates useful contact choices for one kind of edge. It does not establish a default for sharply curved edges or different surfaces.

### Author one continuous path

The scratch study uses [`timed_path`](path_poses.py) to turn a chosen centerline, pressure envelope and duration into a native `stroke`. Add the authoring evaluation directory to your Python import path. For example, if these coordinates describe a relevant edge in a study:

```python
from path_poses import timed_path

line = [(42, 65), (51, 71), (63, 73), (73, 71), (81, 67)]
points = timed_path(line, duration_ms=290, pressure=[(0, 0), (.16, .38), (.74, .38), (1, 0)])
request = {"op": "stroke", "brush": "fine", "points": points}
```

Send the request to the usual journal with its current revision guard and request ID. Use a brush in that journal. Charge and inspect it as usual. The helper keeps the chosen vertices and places pressure knots by distance. Give it enough vertices to describe the intended turn. Hold an absolute orientation with `ferrule_deg`. To keep the angle between the ferrule and travel as the path turns, use a signed `ferrule_offset_deg` from the default broad face, such as `-60` to approach the edge. For deliberate pauses, continuous reversals or varying speed, author those poses explicitly. The artist still decides the geometry and paint handling.

### Follow a curved edge at a narrower angle

![Matched curved strokes with four ferrule orientations over the same painted coat](quality-evidence/following-contact/following-contact.png)

The four arms share the same 8-pixel flat, relative charge, pressure, lean, time and centerline over a ten-second-old coat. On this turn, the broad face left tracer above the measurement threshold in 1,323 cells. The −60° following offset reduced that to 1,040 cells and delivered about 9.5% more total tagged paint in the crop. Both signs narrowed the deposited footprint in this trial. The narrow pull can still leave a concentrated ridge and shift where the paint lands. Judge the native mark on that coat before placing a similar accent. [Measurements](quality-evidence/following-contact/measurements.json)

```sh
python3 evaluation/authoring/following_contact_study.py work/following-contact
```

The study writes four exact replay documents. The upper row shows albedo and the lower row shows raking light at the same scale. The signed offset is an authoring control that expands to ordinary native poses.

### Two rainy bicycle paintings

![Two independent paintings from the same rainy bicycle brief](quality-evidence/bicycle/whole.png)

Both paintings used the same prepared blank, native build and 18-minute time target. *After the Last Loaf* uses the released guide. *Last Light at the Bakery* adds the experimental quiet-form instructions. One artist placed the shop at left and made the spokes thin and evenly spaced in the dark. The other moved the warm shop light to the right, painted the tones of the bicycle against blue shadow, and gave the rain ring space away from the reflection. [Native bicycles](quality-evidence/bicycle/native-bicycles.png) · [Native pavement](quality-evidence/bicycle/native-pavement.png) · [Assignment and replay receipt](quality-evidence/bicycle/receipt.json)

The baseline artist saw that isolated dashes divided the pavement and used two pad lifts and a cool glaze to quiet them. The other artist used a separate wiped-flat fork to drag through the wet reflection and a quieter paint value to resolve two similarly bright marks into one projecting sill. Both artists still saw coarse narrow accents and repeated background or pavement lines. The two journals used 202 and 342 strokes respectively, with different compositions and effort spent on revision. This pair shows useful independent choices and specific improvements within each painting. It leaves the effect of the new instructions on finished quality uncertain. [Sill before and after](quality-evidence/bicycle/quiet-sill.png)

A reviewer saw the full paintings and matching native views before learning their assignments. They preferred B's light design and the link from window to pavement. A's thinner spokes, clearer hubs and tapered highlights gave its bicycle a stronger sense of structure close up. They found repeated stroke endings on different materials in both studies and judged that both needed further work. The next controlled edit holds B's composition and light while testing the front wheel's hub, fork overlap and tire contact. The figures and cloth on a roof and ice on a stone sill are separate new briefs testing whether the handling carries across subjects.

#### Front-wheel correction

![The same bicycle wheel before repair, after repainting, and after replaying a narrower initial contact, in native color and raking light](quality-evidence/bicycle/wheel/where-the-edit-happens.png)

A native fork over the finished painting seats the tire and makes the fork pass in front of the spokes. Lacing stayed soft, and a heavier trial brought back thick ends. The rear wheel and frame crop remained exact under both lights, and the right-hand reflection and rain ring matched in standard light. The finest bare-ground probe reduced the median stroke width at half peak contrast from five pixels to three. The same kind of shallow contact on the actual wheel sometimes retrieved more paint than it deposited. [Narrow-contact swatches](quality-evidence/bicycle/wheel/FineProbe-standard.png) · [Fork replay receipt](quality-evidence/bicycle/wheel/Verification.json)

Replaying the seven initial spoke gestures with a smaller charged range, lower pressure and leaning onto the loaded edge limited the old relief more than laying new paint on the finished wheel. At the 95th percentile in a 3,173-pixel interior ellipse, thickness was 148.17 µm in the original, 141.22 µm in the finished-paint repair and 128.26 µm when the thinner contacts were placed earlier. The earlier edit nearly loses the lower spokes and leaves the hub vague. Away from the 99 × 111 crop, 377 pixels changed by up to five RGB levels after the remaining strokes replayed. Changing where and how the contacts meet is a separate artistic problem. [Exact earlier-edit parameters](quality-evidence/bicycle/wheel/earlier-edit.json)

Replay the paintings on the original trial blank.

```sh
python3 evaluation/authoring/craft_trials.py laundromat work/bicycle-replay
python3 - <<'PY'
import json
from pathlib import Path

out = Path("work/bicycle-replay")
evidence = Path("evaluation/authoring/quality-evidence/bicycle")
blank = json.loads((out / "blank.json").read_bytes())
for arm in ("A", "B"):
    actions = list(map(json.loads, (evidence / f"{arm}-actions.jsonl").read_text().splitlines()))
    (out / f"{arm}.json").write_text(json.dumps(dict(blank, actions=actions)))
PY
python3 paint.py render work/bicycle-replay/A.json work/bicycle-replay/after-the-last-loaf.png
python3 paint.py render work/bicycle-replay/B.json work/bicycle-replay/last-light-at-the-bakery.png
```

For the finished-paint repair, append [these actions](quality-evidence/bicycle/wheel/repair-actions.jsonl) to B before rendering. The earlier edit can be reproduced by changing the loads immediately before the seven named stroke revisions and updating the pressure and lean of those same paths. Revisions in the receipt are one-based.

## Transfer to a new brief

### Hold Fast

![Hold Fast, a new oil of two people braced against a gust on a rooftop](quality-evidence/held-out/hold-fast/hold-fast.png)

The artist chose a wind-filled sheet arcing between two figures at dusk. They loaded cream and lavender at the ferrule and used a broad connected pull to turn the cloth. A second split-charge pull bridges a squared landing in the crest. The matched center shows changes in the cloth while the nearby parapet crop stays exact in RGB. A muted continuous stroke around a turn also let the wall's coping read through shadow without competing with the sheet. The artist declined a busier variant after stronger paving seams and skyline lights took over. The close view still shows repeated sky bands and patchy marks in the figure's legs. [Cloth comparison](quality-evidence/held-out/hold-fast/comparison-crest-native.png) · [Parapet comparison](quality-evidence/held-out/hold-fast/comparison-parapet-native.png) · [Figure detail](quality-evidence/held-out/hold-fast/final-left-native.png)

The 480 × 300 prepared blank is the `laundromat` setup above. Use the same replay steps with [the preserved Hold Fast actions](quality-evidence/held-out/hold-fast/actions.jsonl). All displayed pixels matched on the independent export replay. [Replay and native crop checks](quality-evidence/held-out/hold-fast/render-verification.json)

An independent reader observed that the sheet seemed to pass beside the right hand. A five-stroke repair concentrated the pale rim and the warm note at the grip. The reviewer saw both versions at matched scale without knowing their order and called this a tie. The accent changed, and the pinch still read unclearly. [First grip comparison](quality-evidence/held-out/hold-fast/grip/comparison-grip.png) · [First repair receipt](quality-evidence/held-out/hold-fast/grip/verification.json)

The next fork moves the gripping silhouette inward, separates the wrist from the face and carries a pale wedge between two parts of the hand. The overlap is stronger at native size. The tension in the grip remains soft in the whole painting. Replay reproduced all 144,000 pixels, and the left figure and sheet crest matched their original RGB. Both repairs can be recreated by appending their separate action suffixes to the original Hold Fast study. [Three-way native comparison](quality-evidence/held-out/hold-fast/grip-structure/comparison-native.png) · [Structural repair receipt](quality-evidence/held-out/hold-fast/grip-structure/verification.json) · [Structural repair actions](quality-evidence/held-out/hold-fast/grip-structure/repair-actions.jsonl)

### Harbor Thaw

![Harbor Thaw, melting ice on a stone sill with a harbor light in the distance](quality-evidence/held-out/harbor-thaw/harbor-thaw.png)

A different artist used the broad, split-charge pull to soften sky joins and a card to leave broken frost. An early top pass concealed the frost in bright dabs. A late wet rework gave the face a hard crosswise mark. The artist returned to the layer below the highlights, kept its frost and laid in muted ribs and narrower lights. The kept version also strengthened the difference between the harbor light and its reflection. The ice still has a few round highlights, and the sill has long tracks and squared joins that weaken the stone at native size. [Ice before and after](quality-evidence/held-out/harbor-thaw/facets-comparison-native.png) · [Harbor detail](quality-evidence/held-out/harbor-thaw/harbor-thaw-secondary.png) · [Stone sill detail](quality-evidence/held-out/harbor-thaw/harbor-thaw-sill.png)

The 300 × 480 prepared blank is the `orange` setup. Follow the same replay steps with [the retained Harbor Thaw actions](quality-evidence/held-out/harbor-thaw/actions.jsonl). The compact reconstruction and the exported study both reproduced the selected revision 313 PNG byte for byte on the original kernel.

An independent reader located the weakest visible join where the blue face turns into the side and meets the stone. A six-stroke fork darkens part of the contact, carries a continuous change of plane down toward the corner and reserves one short light at the wet tip. The blind comparison preferred the corrected corner slightly. The faces converge into the drip more clearly, and the transition from ice to pooled water remains soft. The distant harbor crop matched in albedo, raking color and free-surface height. The full portable replay matched byte for byte. [Matched native comparison](quality-evidence/held-out/harbor-thaw/corner/native-comparison.png) · [Replay receipt](quality-evidence/held-out/harbor-thaw/corner/receipt.json) · [Six-stroke repair actions](quality-evidence/held-out/harbor-thaw/corner/repair-actions.jsonl)

Both new briefs produced original decisions about scale, color and composition. The same technique had a clear use on wax, cloth and a sky passage. The guide now makes it discoverable alongside native footprint checks, while repeated background marks and provisional secondary forms remain a visible quality limit. A larger daylight pair uses the same 640 × 800 setup and brief to test more room for fine marks and a more explicit local check for material differences.

### Daylight and larger forms

The two daylight artists start with the same 640 × 800 blank and a brief about a green enamel watering can, terracotta and basil. One uses the existing guide at `dcc8985`. The other also receives the [material finish amendment](Material-finish-candidate.md) and the optional timed path helper. Both have a 24-minute working target. The larger blank extends the same prepared height map by reflection at the original 50 µm pitch and adds a nominal 92-pixel flat. This pair can compare authors on a common larger setup. A separate matched comparison at two sizes would be needed to isolate the effect of canvas area.

```sh
python3 evaluation/authoring/studio_trial.py work/daylight-blank
```

![Two original daylight still lifes painted on the same 640 by 800 kit](quality-evidence/daylight/whole.png)

The blind reader preferred A, *The Hour of Watering*, overall. The open handle, nested rim curves and separate pot establish the objects quickly. Repeated brush tracks make parts of the enamel look fluted, and the wall can compete with the plant. B, *The Afternoon Watering*, has a quieter wall and a more legible distinction between reflective enamel, matte clay and softer leaves at picture size. Its handle merges into the foliage and the opening breaks into segments at native size. The reviewer found remaining finish defects in both. The visual tradeoff resembles the bicycle pair. The added instructions gave the later artist useful material decisions and did not produce a clear advantage in finished quality across these independent assignments. [Native enamel](quality-evidence/daylight/enamel.png) · [Native clay and basil](quality-evidence/daylight/clay-and-plant.png) · [Assignments and replay hashes](quality-evidence/daylight/receipt.json)

Both action lists are retained in the [daylight evidence folder](quality-evidence/daylight). Build the blank with `studio_trial.py`, use `studio-blank.json` in the earlier replay steps and load the desired A or B action list. Both portable studies matched all 512,000 rendered pixels on the original build.

## Earlier structural decisions

The blind reviews repeatedly point to openings, overlapping shapes and contact with a supporting plane. Local paint handling resolved part of each problem. Broad color and texture were already useful before the joins needed correction. The next candidate makes the [early structure check](Structure-candidate.md) explicit on the actual painted block-in. Test the can's opening and handle together in the existing daylight composition, then give the workflow to a new artist on an unrelated brief. Record whether overlapping forms read early and whether the improvement survives later paint and revision. Keep finished quality and material realism in the visual review.

### The watering can's opening and handle

![The same daylight painting with the original and the rebuilt opening and handle](quality-evidence/daylight/can-structure/matched-full.png)

The painter returned to the earlier can passage, tried two handle shapes and kept the one that leaves open air behind the handle. The far end disappears behind the rim and the nearer hinge meets the shoulder. One window reflection runs around the lip. The blind reader preferred the revision by a clear margin at both sizes. They still found a soft join where the handle reaches the foliage and abrupt transitions between the body reflections. The large wall crop matched. Small differences in the basil are concentrated on its left where the old handle passed beneath it. All 512,000 rendered pixels matched the revised journal on independent replay. [Matched native crop](quality-evidence/daylight/can-structure/matched-opening-and-handle.png) · [Protection and replay receipt](quality-evidence/daylight/can-structure/verification.json)

To reproduce the rerender, load the original B actions and apply `edits` from [changes.json](quality-evidence/daylight/can-structure/changes.json) in reverse order. Each entry replaces `actions[start:start + remove]` with the entry's new `actions`. The zero-based positions refer to the original list. Use the same `studio-blank.json` and render the patched document with the native CLI.

#### Light on the enamel shoulder

![Three versions of the same enamel shoulder at native size](quality-evidence/daylight/shoulder/native.png)

The can opening reads in revision 754, but a small rectangular glint beneath its rim looks detached. Two native forks covered the rectangle with the same underlying paint and followed the same new bright curve. The narrower ferrule angle tightened the curve and still left a pale hook that competed with the strong light beside the spout. In a separate fork a single broader pull carried two related green values across the shoulder. The blind reader narrowly preferred that treatment to the pale hook and the original rectangle. The blended transition still loses definition where it meets the darker body. [Whole painting comparison](quality-evidence/daylight/shoulder/whole.png)

The two bright recipes change only the ferrule angle of their final stroke. The muted fork changes the charge and shape together. Each fork replayed byte for byte, and the selected muted turn preserved the nearby clay crop's albedo, raking color and native height. Load the reconstructed revision 754 and append the desired [action suffix](quality-evidence/daylight/shoulder). The [receipt](quality-evidence/daylight/shoulder/receipt.json) gives the reported blind order, render hashes and changed bounds.

### After the Shower

The first fresh trial with the early structure check began with two yellow masses against wet tile. In the actual block-in, the upper ends were closed and the tipped shaft merged with the upright boot. The artist painted a slanted dark opening and the overlap together, then put a flatter opening and a distinct ground contact on the upright. The two readings persist through the finish. A late fold gave the tipped boot a dent, while a subsequent partial charge carried unwanted blue from the previous load into the yellow and was rejected. The door still has conspicuous regular tracks, and several wet floor glints and grout lines compete with the boots. [Early overlap and opening](quality-evidence/held-out/rain-boots/structure-comparison.png) · [Kept and rejected finish](quality-evidence/held-out/rain-boots/finish-comparison.png)

Regenerate the shared 640 × 800 blank with `studio_trial.py`, then add the [preserved actions](quality-evidence/held-out/rain-boots/actions.jsonl). The final journal and its standalone replay match all saved material planes and rendered color. [Journal and material receipt](quality-evidence/held-out/rain-boots/receipt.json)

![Two independent rain-boot paintings from the same brief and prepared blank](quality-evidence/held-out/rain-boots/paired/whole.png)

An independent artist used the ordinary guide on the same brief and blank. They chose stronger perspective and more specific tread. The blind reviewer preferred *After the Shower* for the clarity of the two openings, separation and contact with the tile. They found conspicuous parallel tracks and repeated accent endings in both studies. This is one positive trial of the early structure check, with visible finish defects in both paintings. It supports putting the early check within reach in the default guide. The next tests include an unrelated composition and one blind first read of the painted block-in before the artist proceeds. [Native tipped boots](quality-evidence/held-out/rain-boots/paired/focal.png) · [Native upright boots](quality-evidence/held-out/rain-boots/paired/secondary.png) · [Native floor](quality-evidence/held-out/rain-boots/paired/floor.png) · [Assignments and exact control actions](quality-evidence/held-out/rain-boots/paired)

### The Thaw Line

![The Thaw Line, outdoor stone steps rising to an open green door](quality-evidence/held-out/snowmelt/the-thaw-line.png)

The artist chose a gray-violet prepared tone and built the aperture, projecting lower edge of the door and rail joints into the actual block-in. At full view the doorway and rail make the depth easy to read. The blind reviewer found that several meltwater marks still float across weak tread and riser boundaries at native size. The wall gives the doorway space and retains some repeated brush sweeps when opened close. The next detail test follows one path of water through two stair edges while preserving the door and wall. [Native block-in comparison](quality-evidence/held-out/snowmelt/structure-native.png) · [Matched finish](quality-evidence/held-out/snowmelt/finish-native.png)

An unwiped narrow reload dragged old green into the stone from the uncharged side of the fine flat. A clean repeat resolved the unwanted carry. Both this artist and the rain-boot artist caught that behavior in native comparison, so the guide now describes exactly what a ranged replacement leaves on the brush. On this brass mark, a 24% charged area gave a median visible span of 14 rows compared with 16.5 for the full charge. The finish keeps the thinner accent, together with actual paint on the prepared support. [Rejected green carry](quality-evidence/held-out/snowmelt/ferrule-carry-native.png) · [Measured native brass comparison](quality-evidence/held-out/snowmelt/fine-brush-native.png)

To replay the selected study, build the 640 × 800 blank and set `canvas.paper` to `#807d80`. Add the [saved actions](quality-evidence/held-out/snowmelt/actions.jsonl). The export reproduced all 512,000 rendered pixels and the saved material planes byte for byte. [Verification receipt](quality-evidence/held-out/snowmelt/verification.json)

Four local forks tested the meltwater through two adjacent stone edges. The brightest continuous route read as a single painted stripe. The selected revision breaks the lights at each lip, turns a dimmer wet color down the riser and lets the light widen again on the next tread. The improvement is local and the lowest bend remains slightly graphic. The door, rail and upper wall matched their original color, free surface and paint amount. Standalone replay matched all measured fields. Recreate this edit by appending its [action suffix](quality-evidence/held-out/snowmelt/melt-path/actions.jsonl) to the original Thaw Line study. [Matched native color and raking views](quality-evidence/held-out/snowmelt/melt-path/before-after-native.png) · [Four interpretations](quality-evidence/held-out/snowmelt/melt-path/branch-comparison-native.png) · [Replay receipt](quality-evidence/held-out/snowmelt/melt-path/receipt.json)

### Soundings

![Soundings, a wooden rowboat pulled partway onto a tidal slip](quality-evidence/held-out/soundings/Soundings.png)

A fresh reader saw only the brief and the actual block-in at revision 188. The boat read, while the slip and water met so gradually that it looked fully ashore. The author let the water pass behind the hull and emerge beside the stern, then protected that relationship while refining the plank turns and the slack rope. A different blind reader preferred revision 250 over 188 for that contact and could still see it in the finished revision 767. The final reads as a coherent loose study. The bow has a soft sense of weight, and similar short marks at the waterline and rail weaken the material differences at native scale. [Early A/B](quality-evidence/held-out/soundings/block-in.png) · [Feedback received](quality-evidence/held-out/soundings/first-reader.json) · [Native hull](quality-evidence/held-out/soundings/Soundings-hull-native.png) · [Native mooring](quality-evidence/held-out/soundings/Soundings-mooring-native.png)

Set `canvas.paper` to `#778581` on the same 640 × 800 blank and add the [saved actions](quality-evidence/held-out/soundings/actions.jsonl). The exported study reproduced the entire selected PNG byte for byte. All captured final crops register with the corresponding full view. [Replay verification](quality-evidence/held-out/soundings/verification.json)

### Quiet painted fields

![The same blue-gray brush field over light and toned ground, with a separate trial of four wet joins](quality-evidence/quiet-fields/quiet-fields.png)

The same five loaded brush pulls over two ground colors reproduce useful texture at a much lower contrast when the support is close to the blue-gray paint. The native height plane matches exactly between the first two panels. Average cross-track steps in display value in an inset crop fell from 2.57 to 0.17 RGB levels. Raking light still shows the underlying weave and tracks. Four wiped-brush passes after the toned version changed height at 22,311 sites and increased the measured steps to 0.26 levels. Inspect a join in-place before repeating it across a quiet field. This swatch tests the ground color and local contact at one paint handling. Test the choice in a whole painting before treating it as an authoring default. [Measurement receipt](quality-evidence/quiet-fields/receipt.json)

```sh
python3 evaluation/authoring/quiet_ground_study.py work/quiet-field
```

![The same rain-boot painting replayed unchanged on three differently tinted grounds](quality-evidence/quiet-fields/boots/whole.png)

Replaying *After the Shower* with only the prepared-ground color changed quieted the regular bright door tracks. The door crop retained identical free-surface values across the three versions. The neutral tint reduced adjacent display-value steps in both directions by about half. The two darker tints also darken visible gaps in the floor, where some reflection and grout marks remain broad. Keep the original for the authoring comparison and retain this experiment as a separate replay. To reproduce it, change only `canvas.paper` in the study before replaying its straight-through original actions. A new held-out subject uses the ground choice from the start. [Native door in albedo and raking light](quality-evidence/quiet-fields/boots/native-door.png) · [Tints and measurements](quality-evidence/quiet-fields/boots/receipt.json)

Across these first seven original attempts, flats of different widths and profiles account for 1,758 of 1,771 retained strokes. The card produced distinctive frost on the ice, a pad helped remove competing reflection dashes, and a sponge left small texture in the clay. Recommend alternatives where a particular contact solves a visible problem in the painting.

## Light across metal, cloth and ceramic

![Two native oil still lifes on the same spoon, cloth and cup brief](quality-evidence/spoon/whole.png)

Two independent artists painted from imagination on the 640 × 800 prepared ground. A, *Rest at the Fold*, used the experimental [light across form guidance](Light-across-form-candidate.md). B, *Before the Water Boils*, used the ordinary guide. Both chose a diagonal spoon in front of a dark cup, with separate designs for the reflection and crop. They set their own ground color, and B added several brush widths and compliant profiles. One pairing can show the range of the finished results and reveal weaknesses. The different artist decisions leave the contribution of the amendment uncertain. [Native bowls](quality-evidence/spoon/bowl.png) · [Native contacts](quality-evidence/spoon/contact.png) · [Native cups](quality-evidence/spoon/cup.png)

The blind reader preferred A for the whole and the metal. The bright curved rim, dark inner band and cool reflected plane work together. B has the more continuous cloth, clearer contact along the handle and quieter cup. Both fall short at native size. A's neck competes with the bright fold. B's reflection has a rectangular interruption at the lower bowl edge. Each artist receives the corresponding observation for one native revision from their own saved journal. [Artist A's first finish comparison](quality-evidence/spoon/author-A-finish.png) · [Artist B's first finish comparison](quality-evidence/spoon/author-B-finish.png)

Build the common blank with `studio_trial.py`. For each arm set `canvas.paper` to its `paper` value and apply its `updated_settings` at the document root. Add the arm's retained action list and render. The standalone replays match the corresponding final PNG byte for byte. [Setup, action lists and replay hashes](quality-evidence/spoon)

### Check the reader's correction

A later blind reader saw each original and its revision at matched scales, with the version order withheld. This time the aim was to see whether the artist's response improved the actual painted passage.

- In *Rest at the Fold*, five strokes localize the shadow under the spoon and soften its far edge. The protected crop on the bright bowl remains exact in native color and height. The reader slightly preferred the original contact at native size and saw nearly a tie in the whole. The boundary where metal touches cloth still looks broad. Keep the original as the stronger version for this comparison, and retain the soft and strong shadow trials. [Native comparison](quality-evidence/spoon/reader-revisions/contact-native.png) · [Whole view](quality-evidence/spoon/reader-revisions/contact-whole.png) · [Rejected stronger shadow](quality-evidence/spoon/reader-revisions/rejected-contact.png)
- In *Before the Water Boils*, a split-charge stroke joins the lower reflection, and a neighboring dark stroke defines the interior plane above it. The reader saw a clearer bowl at both scales and still found that the lower return was soft and the upper highlight stopped abruptly. The cup, upper bowl and fold/handle contact remained exact in RGB. Keep revision 305 for its clearer concavity. [Native comparison](quality-evidence/spoon/reader-revisions/bowl-native.png) · [Whole view](quality-evidence/spoon/reader-revisions/bowl-whole.png) · [Rejected brighter accent](quality-evidence/spoon/reader-revisions/rejected-bright-bowl.png)

Both revisions replay exactly from their portable studies. Append the desired reader action suffix to the original arm's prepared study. The [reader records and receipts](quality-evidence/spoon/reader-revisions) preserve the blind labels and the protected bowl's measured height comparison. The results support inspecting a proposed correction again after feedback, with particular attention to whether it improves the shape of the light in the whole.

### Find where the cap forms

![The same native spoon crop before and after moving the highlight's landing](quality-evidence/spoon/curved-landing/landing-native.png)

The upper reflection in *Before the Water Boils* ends in a bright rounded cap on the left. The saved sequence shows how it formed. The first bright pass, revision 102, enters there over an earlier arc. Intervening strokes cover most of that light. Revision 265 enters at the same corner and restores the cap. Easing either end over 15 native pixels on the existing poses had little effect in the finished color. Easing both lifts changed two native crop pixels by at least eight RGB levels. Easing both landings changed 62. The native relief changed under all those edits. [Original sequence](quality-evidence/spoon/curved-landing/original-sequence.png) · [Native comparison and measurements](quality-evidence/spoon/curved-landing/receipt.json)

In the selected branch, revision 265 begins 10.8 native pixels farther along its curve. The charge, pressure at each recorded time, duration and later actions stay fixed. The shorter motion also changes speed, and the angle follows the original ferrule along the shortened path. In the blind read, this treatment leaves a softer entrance while letting the dimmer underpass describe the turn. A zero-pressure control removes the cap and leaves a gray notch. The four whole views are effectively tied. The selected edit resolves a local problem, with squared transitions in the bowl and a uniformly soft lower reflection still visible at native size. [Blind bowl crop](quality-evidence/spoon/curved-landing/blind-bowl.png) · [Whole views](quality-evidence/spoon/curved-landing/blind-whole.png) · [Raking views](quality-evidence/spoon/curved-landing/blind-corners-raking.png)

The selected change deposited 22.75 native volume units on that pass, down from 29.09, and picked up 7.15, down from 10.65. The public revision tool reopened and exported the edited journal, and its rendered image matched the direct replay. To replay any arm, prepare the original arm B with its reader suffix as above. Apply the chosen [saved action replacements](quality-evidence/spoon/curved-landing/edits.json) by one-based revision number and render through revision 305. The receipt records the decoded RGB digest for each arm and the native paint balance. Use the shorter lead where the underlying paint already describes the curve.

## Fresh trials of bearing weight

Two artists independently painted from imagination using the ordinary guide at `b04a3d7`. Each recorded the actual block-in, selected a repair from the whole and native views, and preserved a rejected branch. A reader judged matched images without the version labels. The paintings were made from different briefs, so use the results to find recurring problems and choose the next test.

### Between Shifts

![Between Shifts, a work glove resting over the edge of a bench near a small steel vise](quality-evidence/held-out/between-shifts/final.png)

The artist joined the fingers across the palm, built the folded cuff, and used shorter, cooler strokes to distinguish the steel from the lit wood. A broad scumble over set paint quieted the tracks but covered useful leather turns and made the vise harder to read. Both the artist and blind reader preferred the version before the scumble. A smaller fork places a short warm plane where the glove turns and a tight shadow against the lit bench edge. The reader could locate the bearing point in revision 674 and still found the seams and isolated finger accents too conspicuous. The selected revision 695 has quieter seams and joins the dark notch into the turn. Some finger accents and the far jaw still read as separate dabs at native size. [Block-in](quality-evidence/held-out/between-shifts/block-in.png) · [Matched scumble](quality-evidence/held-out/between-shifts/broad-scumble-native.png) · [Blind contact pair](quality-evidence/held-out/between-shifts/compared-bench-contact.png) · [Native leather](quality-evidence/held-out/between-shifts/leather-native.png) · [Native steel and wood](quality-evidence/held-out/between-shifts/vise-native.png)

### A Clearing to the East

![A Clearing to the East, a gull perched on a dark harbor rail as light opens over the water](quality-evidence/held-out/clearing-to-east/final.png)

The artist painted the bird against a low opening in the sky and used the diagonal rail to establish the perch. A bounded edit from revision 469 to 603 tapered the bill, seated the eye and improved the weight where the legs meet the rail. The blind reader preferred it at both scales and still saw the toes merge into the shadow. A later attempt to add light and texture to the water introduced broad rounded caps. The artist discarded that pass and forked again from 603. In revision 621 the forward toe crosses the rail highlight. The reader saw that break at native size and found the whole views effectively tied. The shape of the curl still reads ambiguously, and blocky transitions in the wing and water remain visible close up. [Block-in](quality-evidence/held-out/clearing-to-east/block-in.png) · [Blind head and perch comparison](quality-evidence/held-out/clearing-to-east/compared-head-and-perch.png) · [Blind final grip comparison](quality-evidence/held-out/clearing-to-east/compared-grip.png) · [Rejected light pass](quality-evidence/held-out/clearing-to-east/rejected-light-pass.png) · [Native rail and water](quality-evidence/held-out/clearing-to-east/rail-water-native.png)

Both finished images matched standalone native replays byte for byte. For either painting, generate a blank with `studio_trial.py`, set `seed` and `canvas.paper` from the receipt and apply `configuration_overrides`. Merge any saved `canvas` fields into the blank's canvas so the ground map carries through. Attach the saved action list as `actions` and render. To replay a rejected pass, retain the actions through the recorded fork revision and append that branch's actions. [Glove setup and actions](quality-evidence/held-out/between-shifts) · [Gull setup and actions](quality-evidence/held-out/clearing-to-east)

The common improvement was a more specific point of support. A broad repair could quiet a field while weakening the shape that carries the painting. Neither final crop sustains a high finish. The load pattern also converged. In the glove study 317 of 374 strokes were the first with that brush after a load command, and the gull artist loaded before all 295 strokes. Some of those commands charged a narrow range. The next comparison can test whether fresh artists establish the critical overlap while building the large masses, then carry a material transition through several connected strokes where a single load can do useful work.

## Compare loads in a painted passage

Export your journal and choose a few load commands to omit. Use the source revision numbers that `paint.py context` reports. The comparison uses Pillow for its sheets and replays the same native poses, timings, ground and later actions. Its receipt records deposited, picked up and retained paint for the affected tools, keyed by source revision. The carried version is a standalone native study. Use `--through` to see the immediate passage or omit that flag to see what survives later overpainting.

```sh
python3 evaluation/authoring/compare_charge.py between-shifts.json work/compare-glove-load \
  --omit 411 413 415 --through 422 --crop 180 380 166 123 --raking 245 24 .53
```

In *Between Shifts*, revisions 411, 413 and 415 repeated the same amber load along the glove fold. With those loads omitted, the three following pulls deposited 67.00 native volume units and picked up 65.99. The original deposited 80.95 and picked up 60.49. The brush still held about 767 units after the last pull in the carried paint arm. The carried paint slightly quieted the right end but left the isolated bright accents and the shape of the fold largely as before. The native surface differed by up to 45.5 µm even though the color difference was subtle in the finished view. [Immediate crop](quality-evidence/charge-replay/glove-immediate.png) · [Finished crop](quality-evidence/charge-replay/glove-finish.png) · [Native receipt](quality-evidence/charge-replay/glove-finish-receipt.json)

The music-box artist carried one charge through three interlocking pulls on a worn wood lip. To check the effect of reloading, the comparison inserts two copies of the artist's initial charge before the second and third pulls, then omits those copies to reproduce the actual painting. With the extra loads, the second and third pulls build a brighter, more even stripe. The single charge lets the last part of the turn taper into shadow. The last pull deposited 11.80 native units from the single charge and 15.95 after reloading. Both marks follow the same contact and movement. Choose whether the passage wants a softer turn or a stronger uninterrupted accent. [Native views](quality-evidence/charge-replay/wood.png) · [Transfer receipt](quality-evidence/charge-replay/wood-receipt.json)

## Matched music-box trial

![Two original music-box paintings from the same brief and blank](quality-evidence/music-box/final-pair.png)

Two fresh artists received the same brief, engine, 640 × 800 blank and authoring window. One used the ordinary guide. The other also checked where the lip disappears in the block-in and painted a material transition from one charge. Both chose three-quarter views. In the blind block-in read, the ordinary guide painting already had the clearer lid, lip and base. The exact ribbon catch was ambiguous in both. [Assignment and exact conditions](quality-evidence/music-box/assignment.json) · [Block-ins](quality-evidence/music-box/block-in-pair.png) · [Block-in contact crops](quality-evidence/music-box/block-in-contact.png)

The blind reader of the finished works preferred *Unwound at First Light*, the ordinary guide painting, for clear lid planes, a tight base shadow and wood that reads in the whole. *A Tune at First Light* had colder light and a more expressive ribbon tail. Both had rounded, glossy ribbon marks at native size, and neither sustained a high finish through the secondary forms. The larger background strokes in *A Tune* drew attention to the surrounding room. The regular arcs in *Unwound* also remained visible. This is one artist per condition, with two ideas tried together. [Native catches](quality-evidence/music-box/final-contact.png) · [Native supports](quality-evidence/music-box/final-support.png) · [Blind judgment](quality-evidence/music-box/final-review.json)

Within *A Tune*, a same-start cloth edit added weight to the hanging end and kept the support's RGB and native material fields. The blind reader found the tail more convincing at whole size and still saw the rear catch as ambiguous. The deliberate single-charge wood run also held up. In the finished painting, the last part of the turn reads quieter in the standard view. Its different relief is still visible under raking light. Across the selected actions, 238 of 296 pulls in *A Tune* were the first from that brush after a load, compared with 240 of 265 in *Unwound*. In *Unwound*, a matte cloth fork reduced the shine and left rectangular interruptions. The artist kept the earlier folded shape. [Cloth comparison](quality-evidence/music-box/contact/cloth-finish.png) · [One charge at the final head](quality-evidence/music-box/contact/one-charge-at-finish.png) · [Rejected matte-cloth edit](quality-evidence/music-box/baseline/matte-fork.png)

Both selected PNGs matched their portable replays byte for byte. To recreate the blank, use `studio_trial.py` and apply the settings in the assignment. Merge its canvas, brush and brush profile fields into the prepared blank. Attach one of the preserved action lists and render. The native receipts record the selected heads, material changes and loaded pulls. [Unwound actions and receipt](quality-evidence/music-box/baseline) · [A Tune actions and receipt](quality-evidence/music-box/contact)

### Make the lid visibly cover the ribbon

In a separate fork from *A Tune* revision 536, the artist carries the lid's lower edge over the existing red end, lets the edge run past the overlap, and paints a darker strip where the cloth emerges underneath. The blind reader preferred revision 544 for a clear local overlap. The pale bevel calls a little more attention to the catch, and the long pink reflection still makes the falling fold look rounded. The corrected image replays byte for byte. The protected tail and board retained identical RGB, paint amount and surface height. [Native catch comparison](quality-evidence/music-box/contact/rear-catch.png) · [Replayable correction](quality-evidence/music-box/contact/rear-catch-actions.jsonl)

The artist of *Unwound* made a similar structural edit from revision 514. A flatter red fold runs under a short pale bevel and small dark seam in revision 546. The reader gave the new catch a slight edge at native size and found the whole paintings effectively tied. The pale edge can look like a chip in the wood, and the rounded cloth in the foreground remains. Peak surface change in the target was about 404 µm compared with 62 µm in the *A Tune* catch. The protected front board kept identical RGB, paint amount and surface height. Append either correction's action suffix to its matched-trial original to replay the respective corrected image byte for byte. [Native catch comparison](quality-evidence/music-box/baseline/rear-catch.png) · [Replayable correction](quality-evidence/music-box/baseline/rear-catch-actions.jsonl) · [Native verification](quality-evidence/music-box/baseline/rear-catch-receipt.json)

Both successful local repairs put the lid edge visibly over the cloth. Earlier changes to sheen and edge detail left the contact ambiguous. Both artists still need better control of the wider cloth plane and of the repeated streaks in quiet wood and backgrounds. A useful next trial would keep the spatial relationships readable from the start and compare distinct native contact choices for a folded or turning surface before the artist repeats the marks.

## Hold the turn while reducing the gloss

![Matched native contacts across one ribbon fold](quality-evidence/fold-contact/same-load-contacts.png)

Each pass starts from the same painted ribbon in *A Tune at First Light* at revision 544. A new tool receives 65 native volume units of the same muted rose. The moves share the same centerline, pressure timing and nominal width. Most tools follow the turn and one soft-brush arm holds a fixed ferrule angle. The actual footprints and transfer differ. The card and flexible edge added less than two units of fresh paint each and produced pitting on this worked surface. The full soft following pass deposited 28.58 units and picked up 178.04. It thinned the finish and softened the small crease. The blind reader preferred the original crease in this first comparison. [Matched native fields](quality-evidence/fold-contact/contact-measurements.json) · [Blind descriptions](quality-evidence/fold-contact/blind-review.json)

![Shorter contact and other soft-brush controls in ordinary and raking light](quality-evidence/fold-contact/soft-pressure-and-charge.png)

The next comparison holds the soft brush configuration fixed. Lowering commanded pressure to 65% reduces pickup and cuts deposition by more, so the net removal grows slightly. Tripling the charge adds more body and the rounded arm still reads softly through the bend. Bringing pressure to zero earlier nearly halves the mean surface change in the crop, from −10.71 to −5.95 µm, and retains more of the crease. The blind reader preferred that balance by a modest margin. Raking light still shows rounded relief and longitudinal grooves. [Exact test poses, charges and color edits](quality-evidence/fold-contact/replay-cases.json) · [Portable replay](fold_contact_replay.py)

An independent artist tried the blade and two broader painted planes from the same journal. The blade again behaved mostly as a scraper. The chosen brush fork reads more matte and preserves the rear catch and main board exactly in RGB, paint amount and free-surface height. The blind reader preferred the original for the turn and weight on the tabletop. In the matte fork the lower arm widens into a blunt paddle and the corner is softer. [First native treatments](quality-evidence/fold-contact/ribbon/first-treatments.png) · [Author's fork against the original](quality-evidence/fold-contact/ribbon/native-comparison.png) · [Whole paintings and verification](quality-evidence/fold-contact/ribbon)

The best balance in a further blind comparison came from a selective change to six earlier highlight loads. The shorter pale run leaves the width, crease and contact shadow intact and looks slightly less glossy up close. All paint amounts and height cells match the original across the full canvas. The first color version changed a seventh load that also painted part of the catch. The retained version keeps the catch and board exact in RGB. The whole views are effectively tied and the underlying relief still looks rounded. [Matched color and raking views](quality-evidence/fold-contact/muted-loads.png) · [Comparison with the matte repaint](quality-evidence/fold-contact/color-review.png)

## The North Room

![The North Room, a cold curtain billowing through an open window](quality-evidence/fold-contact/window/selected-tip.png)

A fresh artist painted a winter-white curtain, a quiet old latch and a warm sill at 840 × 650. At the painted block-in the artist compared one broad turn using a split charge with two overlapping strokes. The single split charge made light, middle value and lavender underside turn together in a wider band. The overlapping strokes left a brighter narrow rail. The finished edit joins the light through the main sweep and holds the older metal and wood. The blind reader preferred the new crest at whole and native size. The gust reads at the intended looseness, and the cut near the right jamb remains conspicuous under close inspection. [Block-in](quality-evidence/fold-contact/window/block-in.png) · [Matched stroke choices](quality-evidence/fold-contact/window/two-handlings.png) · [Finish comparison](quality-evidence/fold-contact/window/finish-comparison.png) · [Native latch](quality-evidence/fold-contact/window/latch-native.png)

Two forks from revision 222 test the free tip at the jamb. One adds a conspicuous hook. The other gives the whole a more legible taper and leaves an angular dark join in the native crop. An additional pass from that second fork moved the dark cut inward and left a pale ledge. Both the artist and blind reader chose revision 226 for the way the long sweep turns back from the jamb. The local dark notch and a narrow ridge remain visible up close. The saved r226 export rendered byte for byte. [Native comparison](quality-evidence/fold-contact/window/final-tip-comparison.png) · [Whole comparison](quality-evidence/fold-contact/window/final-tip-whole.png) · [Replay and blind judgment](quality-evidence/fold-contact/window/selected-tip-receipt.json)

Rebuild either study from its saved ground and native gestures. The regular `paint.py render` command accepts the replay script's output.

```sh
python3 evaluation/authoring/fold_contact_replay.py soft-early work/ribbon-early-lift.json
python3 paint.py render work/ribbon-early-lift.json work/ribbon-early-lift.png
python3 evaluation/authoring/fold_contact_replay.py window-glaze work/the-north-room.json
python3 paint.py render work/the-north-room.json work/the-north-room.png
```

## A wet turn and two fresh paintings

The artists started from the same authoring guide and independently chose their marks. First Water studies a horse meeting the water in a stone trough. Last Car in the Snow studies warm glazing through moving snow. Each built a visible block-in, made a local comparison on the live paint and saved the alternate. A fresh reader saw the whole and native crops with anonymous labels.

| Study | What held up | What still needs work |
| --- | --- | --- |
| [First Water](quality-evidence/edge-turn/water/selected.png) | The artist kept the earlier forehead release and the quieter trough side. The reader narrowly preferred the selected finish for the way it holds the stone together, and found the earlier finish's small reflected accent clearer at the muzzle. | At native size the forehead still turns through too few planes. The muzzle needs a more coherent break in the water, and the rim and inner wall need to describe the trough thickness. [Comparison](quality-evidence/edge-turn/water/blind.png) · [Earlier release and carried contact](quality-evidence/edge-turn/water/load-turn.png) |
| [Last Car in the Snow](quality-evidence/edge-turn/rail/selected.png) | The canopy and curving rails make a strong entrance into the warm train. A narrower jamb softens the meeting with the glazing locally. The blind reader tied the two versions. | Glass, bumper and rear housing have similar edge softness. The bench feet and adjoining bank need a clearer meeting with the snow. The broad rectangular color patches persist when shading is disabled. [Comparison](quality-evidence/edge-turn/rail/blind.png) · [Native detail](quality-evidence/edge-turn/rail/native.png) |

Neither painting met the reader's finish bar at native size. Both selected journals rendered byte for byte through a separate CLI process. Live previews of the selected and rejected horse contacts matched the committed native images, and the protected stone crop held in color, amount and relief. The selected train preview matched the committed crop, and the distant bench and rail held under both lights. [Horse replay](quality-evidence/edge-turn/water/replay-receipt.json) · [Train replay](quality-evidence/edge-turn/rail/replay-receipt.json)

### Locate the step in The North Room

The dark cut in the curtain first appears in the broad wet finishing stroke at revision 220. From revision 219, the live preview reproduced the original and compared an earlier lift, held angle, half-pixel shift and shorter turn against the same paint. They left the latch unchanged in color, paint amount and free-surface height. The previews returned in 1.8–2.0 seconds on this host at 840 × 650. Playing the last six actions after the earlier lifts and a zero-contact control showed the tradeoff. The original and moderate lift held the sweep best and retained the notch. The stronger alternatives interrupted the light passage. The selected curtain remains revision 226. [Stroke-by-stroke crop](quality-evidence/edge-turn/window/trace.png) · [Live previews](quality-evidence/edge-turn/window/live-previews.png) · [Finished comparison](quality-evidence/edge-turn/window/blind.png)

The step persists in albedo. In a fixed 43 × 53 crop at `[662,231,43,53]`, 766 sites darkened by more than 24 sRGB levels on average across the channels while their free surface rose by a mean 0.061 µm. Instrumenting a private copy of the kernel reproduced the decoded crop exactly. At 457 of those sites, the layer regrouping itself darkened the point by more than 24 levels before any transfer, with unchanged paint depth to floating-point precision. A zero-time kernel probe reproduces the mechanism with three wet strata: contact folds the middle coat into the older buried reservoir and changes the composite RGB while keeping total paint and donor. This gives a bounded test for a future ordered-coat fix. [Measured sites](quality-evidence/edge-turn/window/contact-trace.csv) · [Kernel probe](quality-evidence/edge-turn/window/merge_probe.cpp)

Between revisions 408 and 409 in the train, a short move of the 8 px liner changes a 39 × 37 region in intrinsic color. Height changes above 2 µm occupy 9 × 7 pixels. The same contact trace reproduced the albedo before and after the dab. Of 581 sites more than 8 px from the dab with a color change of at least four levels and a height change no larger than 0.25 µm, 577 also changed by at least four levels during regrouping alone. Color changes before and after regrouping contributed to the final patch. This gives the ordered-coat work a second real use case and a reason to check the spatial reach of the operations around the dab. [Before, after and amplified delta](quality-evidence/edge-turn/rail/sky-microstroke.png) · [Measured patches](quality-evidence/edge-turn/rail/sky-receipt.json) · [Contact trace](quality-evidence/edge-turn/rail/contact-trace.csv)

Use the regular CLI to rebuild the selected paintings or pass `--variant` to repeat the control. A recipe records the support, settings and exact native actions.

```sh
python3 evaluation/authoring/edge_turn_replay.py water work/first-water.json
python3 paint.py render work/first-water.json work/first-water.png
python3 evaluation/authoring/edge_turn_replay.py rail work/train-snow-dab.json --variant sky-409
python3 paint.py render work/train-snow-dab.json work/train-snow-dab.png
python3 evaluation/authoring/edge_turn_replay.py window work/curtain-earlier-lift.json --variant earlier_lift
python3 paint.py render work/curtain-earlier-lift.json work/curtain-earlier-lift.png
```

### Keep the color of wet coats in order

The experimental `wet_rework.buried_optics: "ordered"` removes the visible color jump when the wet coats are regrouped. Older fixed and wet colors retain their depth order in each cell. Pickup and pressure still use their existing aggregate buried supply. Within that supply, removal and aging reduce the wet slices proportionally. Fixed material stays in its own optical position. The eight-coat limit folds the two oldest records together when a deeper stack builds up. This can still mix older colors. A study must omit `leveling` because resting flow still routes aggregate color.

![Matched native curtains and a snow dab with the current engine and ordered wet coats](quality-evidence/ordered-coats/native-comparison.png)

| Replay | Measured appearance change | Blind reading |
| --- | --- | --- |
| The North Room, finishing stroke 220 and whole at 226 | In the 43 × 53 region around the notch, the number of sites darkened by more than 24 mean sRGB levels dropped from 766 to 4. | A held the rounded turn in the whole and in raking light. D had an angular bite and additional dark steps in the left field. Both retain broad feathering and fairly uniform grain. [Matched sheet](quality-evidence/ordered-coats/window-blind.png) · [Measurements](quality-evidence/ordered-coats/window-receipt.json) |
| Last Car in the Snow, dab 409 and whole at 734 | More than 8 px from the dab, among sites with at most 0.25 µm of height change, sites changing by at least four RGB levels dropped from 581 to zero. | G preserved the snow field and canopy transitions. L had more abrupt edges, including the rectangular halo. Both remain loose and use similar marks across several depths of snow. [Matched sheet](quality-evidence/ordered-coats/rail-blind.png) · [Measurements](quality-evidence/ordered-coats/rail-receipt.json) |

The saved gestures, support, lighting, and material sampling are identical within each comparison. At all six inspected revisions, global material statistics and the crop's amount, free and firm surface, tracer, bound, buried and mobile planes matched exactly. Whole-picture albedo also changes at sites that regrouped during earlier overpainting. The shallow, deep, set, wiped and absent pickup controls produced exactly the same tagged pigment on two clean prints with both settings. An older journal opened with its historical revision ID and the strict reference regression preserved all three archived pixel fixtures. [Two-print measurements](quality-evidence/ordered-coats/receiver-prints.json) · [Guarded checkpoint and native replay test](../../tests/test_ordered_buried.py)

Recreate the two changed passages with `--ordered-buried`. Use `--at 220` for the curtain immediately after the stroke. Repeat either command without the option for the historical appearance.

```sh
python3 evaluation/authoring/edge_turn_replay.py window work/ordered-curtain.json --ordered-buried
python3 paint.py render work/ordered-curtain.json work/ordered-curtain.png --at 220
python3 evaluation/authoring/edge_turn_replay.py rail work/ordered-snow-dab.json --variant sky-409 --ordered-buried
python3 paint.py render work/ordered-snow-dab.json work/ordered-snow-dab.png
```

### Fresh painting after the wet-coat change

*Mending Light* was independently painted on the pinned earlier engine, then replayed with ordered wet-coat optics and the same gestures. The reader preferred the continuous wrist transitions and more coherent spool in the ordered view, both at block-in and after the finish. The focal pinch and seam read at presentation size. The needle and thread compete at native size, and the spool is still slightly blurred. The artist kept a muted thread pass over a brighter alternative and replayed the selected earlier-engine journal with every RGB channel matching. Both optics kept the same material fields in the native crop and the same global statistics. The 864 × 648 full replays took 171 s and 180 s under other local work. Treat that as a single timing comparison. Peak memory and larger painting sizes still need measurement. [Block-in comparison](quality-evidence/ordered-coats/quilt/block-blind.png) · [Finished engine comparison](quality-evidence/ordered-coats/quilt/finish-blind.png) · [Artist's thread comparison](quality-evidence/ordered-coats/quilt/thread-trials.png) · [Replay verification](quality-evidence/ordered-coats/quilt/replay-receipt.json) · [Material and timing receipt](quality-evidence/ordered-coats/quilt/finish-receipt.json)

*After the Second Song* was independently painted from imagination using ordered coats from the start. Replaying the same 372 actions with aggregate optics reintroduced angular steps at the head, brass and background. The native paint planes and global statistics matched. In the artist's own finish tests, a guarded eyelid revision improved the gaze locally and kept the cup exactly unchanged. The blind reader tied the two wholes and slightly preferred the narrower lid. [Matched optics](quality-evidence/ordered-coats/stage/engine-comparison.png) · [Material receipt](quality-evidence/ordered-coats/stage/engine-receipt.json) · [Eyelid comparison](quality-evidence/ordered-coats/stage/eyelid-blind.png)

The reader asked for a more continuous bell rim turning into the bore. The brighter preview lightened the recess and reached the near-lip glint. The artist kept a shorter, darker pass from the same head. The reader preferred the quieter arc and more open bore at native size. The cup and near-lip glint stayed exact in RGB, amount and free-surface height. The old and revised finishes each replayed byte for byte. The bluish edge of the glint still reads abruptly, and the interior needs more depth. Neither new subject reached the reader's high finish bar at native size. [Bell comparison](quality-evidence/ordered-coats/stage/bell-blind.png) · [Native cup in raking light](quality-evidence/ordered-coats/stage/cup-raking.png) · [Replay and guard receipt](quality-evidence/ordered-coats/stage/replay-receipt.json)

Recreate the actual artist selections with `quilt` and `stage`. Add `--ordered-buried` to switch the quilt replay, or `--aggregate-buried` to compare the stage painting with the earlier optics. For the archived artistic variants use `--variant bright-thread`, `--variant before-eyelid` or `--variant before-bell`.

### Check the supporting edge before detail

Two fresh artists received the same rain-barrel brief, paint engine, blank and guide. One also tried a specific early comparison of a focal overlap or supporting junction before adding detail. Both independently diagnosed a floating bird in their first painted block-in. Their finished pictures use different poses and light. The masked reader narrowly preferred *Before the Eaves Drip* for its quieter bail, large light masses and opening. *Morning Water* had the clearer leg silhouette. Both still lost believable toe grip, wood and metal definition at native scale. The two runs differed in choices and effort, so their final preference does not isolate the effect of the instruction. [Blind finish plate](quality-evidence/early-form/fresh-blind.png) · [Morning Water](quality-evidence/early-form/morning-water/selected.png) · [Before the Eaves Drip](quality-evidence/early-form/eaves/selected.png)

Within *Before the Eaves Drip*, the original block-in ended at revision 116. The correction made the far rim disappear under both feet and reappear past them. The bail crop was exact. The reader preferred that connection early and preferred it again at revision 328 when both pictures received exactly the same finishing actions. In the control, only the eight early contact strokes ran at zero pressure, with the same travel, modeled time and loads. The control preserved the focal crop's amount, free surface and tracer during that interval. The corrected strip remains too evenly bright at native size and emphasizes the rounded toe dabs. This supports making the contact readable early and checking its final shape as a separate decision. [Early fork](quality-evidence/early-form/eaves/perch-comparison.png) · [Same-finish control](quality-evidence/early-form/eaves/same-finish.png) · [Control receipt](quality-evidence/early-form/eaves/early-air-receipt.json)

Both author selections verified with byte-identical independent CLI replays. The two retained branches and the rejected late *Morning Water* branch can be reconstructed with the public renderer.

```sh
python3 evaluation/authoring/edge_turn_replay.py morning-water work/morning-water.json
python3 evaluation/authoring/edge_turn_replay.py eaves work/eaves.json
python3 evaluation/authoring/edge_turn_replay.py eaves work/eaves-control.json --variant early-air
python3 paint.py render work/eaves-control.json work/eaves-control.png
```

### Keep the fine mark within the edge

On the finished trombone, a polyline, a cubic with the same endpoints and a lighter cubic all disturbed the glint when pressure moved the wet paint. A higher, edge-turned cubic brought the mark in closer. With precisely that stroke and its load held fixed, turning off pressure-driven displacement shrank the changed color footprint from 1,183 pixels to 260. Color, paint amount and height stayed exact in the 11 × 12 glint crop. The blind reader slightly preferred the quieter edge into the bore. The original was close and the large highlight still reads softly. [Matched native detail](quality-evidence/early-form/bell-pressure.png) · [Pressure and glint receipt](quality-evidence/early-form/bell-pressure.json)

The public brush action can save `"pressure_displacement": false` for a single mark. Brush contact, pickup and deposition continue. Omission or `true` uses the configured redistribution, and the following brush stroke can use it normally. Preview before changing a visible wet rim. This is useful near a small protected edge, and the pressure-driven ridge remains part of the ordinary brush. For a smooth path, `cubic_centerline` supplies a sampled centerline to `timed_path`. The new shape helper still leaves the choice of flow, charge, width and edge treatment with the artist.

In a follow-up on *Before the Eaves Drip*, the artist compared the same claw stroke both ways. Skipping pressure-driven movement reduced the changed crop from 1,316 RGB sites to 566. Both previews held the eye and light. The artist kept the tighter mark and the blind reader preferred it at native size because the darker toe interrupts the highlight and hooks over the rim. The quiet bail matched in both lights. The new hook is still blunt and the second foot needs clearer construction. [Matched grip revision](quality-evidence/early-form/eaves/grip-blind.png) · [Replay and guard receipt](quality-evidence/early-form/eaves/grip-replay-receipt.json)

Use `--variant grip` with `eaves` or `--variant contact-only` with `stage` to replay the two fine marks from their saved settings and movements. The independent render matched the committed paint in each. [Bell replay receipt](quality-evidence/early-form/bell-replay-receipt.json)

### Measure ordered coats on a larger passage

The matched *Counterweight* replay ran all 487 recorded actions on the same 1440 × 1440 prepared crop at native pitch. It used the fast pressure solver and local contact. Across both optics settings, the seven complete material planes and global material statistics matched exactly. This was a larger accumulated passage on a cropped support. [Viewing size and native comparison](quality-evidence/early-form/counterweight.png) · [Receipt](quality-evidence/early-form/counterweight.json)

| Setting | Native action CPU time | Peak RSS during painting |
| --- | ---: | ---: |
| Aggregate wet coats | 494 s | 1,031 MiB |
| Ordered wet coats | 579 s | 1,518 MiB |

The original ordered representation added 17% CPU time and 47% peak memory in this pair. Use the original [Counterweight gesture archive](../../outputs/paint-physics/evidence/counterweight/README.md) with the [paired benchmark](../../bench/ordered_coats.py) in an environment with NumPy and Pillow.

The compact representation stores three color channels per optical operator and keeps the drying clock on the aggregate working coat. A buried record shrank from 120 to 96 bytes on the reference host. Repeating all 487 actions on the same crop reduced ordered-coat CPU time from 579 to 524 s and peak RSS from 1,518 to 1,414 MiB. The two ordered runs have exact decoded whole and native images, seven complete material planes and global statistics. The earlier aggregate run used 1,031 MiB. The subsequent street and heron commissions made an unbrushed color jump reproducible and led the standard oil studio to adopt ordered coats. [Commission evidence](../../paintings/studio-commissions/README.md) [Compact replay receipt](quality-evidence/terminal-shape/compact-benchmark.json)

### Carry a moving taper through the edge

The rounded claw on *Before the Eaves Drip* remained with pressure-driven displacement off. Its traced deposits in the native crop totaled 15.44 units, including 4.88 after 149 ms of the 221 ms gesture. Tip delivery supplied 10.29 units and flank delivery 4.75. An earlier pressure fall reduced the latter part to 4.00 units and left the end shape nearly the same. Holding the ferrule angle and narrowing the charge separately also kept the round cap. [Matched release and charge plate](quality-evidence/terminal-shape/claw-trace.png) · [Transfer measurements](quality-evidence/terminal-shape/claw-trace.json)

The stronger shape came from continuing the turn onto the face of the barrel while lifting, with a narrow part of the brush carrying paint. The same moving taper with the original charge was broader. A small receiving-plane overlap also left the heavy toe largely intact. The blind reader preferred the narrower taper at native scale and tied the whole views. The eye's RGB, amount and height and the bail's raking view matched exactly through the edit. A fresh CLI process rendered the chosen branch byte for byte. [Matched shapes](quality-evidence/terminal-shape/claw-finish.png) · [Guard and replay receipt](quality-evidence/terminal-shape/claw-replay-receipt.json)

### Two new finishes in stone and snow

In *The Bent Rail*, the artist seated the near post, then carried a narrow glint around the upper bend. The leaf-litter crop stayed exact through both changes. The blind reader favored the added continuity at native size and the earlier glint's recession at whole size. The stone catches still repeat and the quiet leaves need a more legible underside and contact. Both upper rail choices remain replayable. [Painting](quality-evidence/terminal-shape/stairs/selected.png) · [Upper rail comparison](quality-evidence/terminal-shape/stairs/blind.png) · [Near socket comparison](quality-evidence/terminal-shape/stairs/contact.png)

In *The Edge of the Clearing*, a darker painted eye brought attention back to the fox's face. The reader preferred that change and found the earlier spruce underside more coherent at native size. Pale snow and bark marks still repeat as rounded ovals. The chosen author journals of both paintings replayed byte for byte. The two subjects had independent briefs and brush choices, and both still fell short of the high native finish bar. [Painting](quality-evidence/terminal-shape/fox/selected.png) · [Masked finish comparison](quality-evidence/terminal-shape/fox/blind.png)

A combined replay kept the eye actions, saved loads and timing, and set the intervening spruce contacts to zero pressure. The darker eye matched the author's revised eye exactly. The spruce matched the earlier finish exactly in both standard and raking light. A standalone replay reproduced the combined PNG byte for byte. [Matched combined finish](quality-evidence/terminal-shape/fox/eye-only-comparison.png) · [Replay and crop receipt](quality-evidence/terminal-shape/fox/eye-only-receipt.json)

Ordered coats removed much of the pale edging around the fox and at the spruce in the exact same gestures. In the early matched pair, all seven material fields and global statistics matched exactly. The finished replay retained the author's global paint statistics. The repeating pale bark dabs and some brush-leaving caps remained visible. [Block-in optics pair](quality-evidence/terminal-shape/fox/early-optics.png) · [Finished optics pair](quality-evidence/terminal-shape/fox/finished-optics.png)

Rebuild with `stairs` and `fox`. Pass `--variant grounded-post` for the earlier rail, `--variant eye-only` for the recombined fox finish, or `--ordered-buried` for the optics comparison. For the claw, use `eaves --variant tapered-grip` with the same replay helper.

### Test what the accent contributes

On the spruce, remove the three final cream contacts and let the pale underpainting carry the snow. On the stair, remove two bright contacts that read as detached dashes. Each omission retains the original stroke duration, path and loads with pressure set to zero. In a third version, use related middle values and follow the actual tread lip or turn of the snow. All later actions replay from each changed native state. [Snow comparison](quality-evidence/terminal-shape/fox/accents-comparison.png) · [Stone comparison](quality-evidence/terminal-shape/stairs/accents-comparison.png)

The blind reader put the form-following snow first at both scales. Its broken diagonal receded behind the fox and gave the cap more direction than removal alone. For the stair, removal and the form-following version tied at whole size. The thin lip read best at native size, with the longest section close to a ruled line. All variants still have unresolved secondary forms, including rounded snow clumps and weak separation between some stone risers. [Blind snow plate](quality-evidence/terminal-shape/fox/accents-blind.png) · [Blind stone plate](quality-evidence/terminal-shape/stairs/accents-blind.png)

These are saved alternatives. The replacements changed 5,087 snow-crop pixels and 3,811 stone-crop pixels. In the omission control, the near paw changed in four finished RGB pixels, and the stair socket kept its RGB while changing in small amounts of paint. At the first affected landing in each guard, the previous replacement load had reset the measured brush stores to the same amounts across the two versions. The landing then left slightly different amounts in the stores. Check the finished guard even when the revised area seems isolated and the later load is unchanged. Replay `fox` or `stairs` with `--variant quiet-accents` or `--variant plane-accents`. The latter rebuilt through the public CLI with the same decoded pixels as the comparison. [Snow native receipt](quality-evidence/terminal-shape/fox/accents-receipt.json) · [Stone native receipt](quality-evidence/terminal-shape/stairs/accents-receipt.json)

### Two original paintings from the pool brief

Two fresh artists used the same engine and brief. Both painted from imagination using the public tools. Each chose the composition, canvas, brushes and working process. One used the published guide. The other also got the following direction.

> When short repeated accents dominate a quiet secondary form, see it first as a connected light or shadow plane; let selected accents appear where material actually turns, overlaps or catches light. Quiet endpoints where texture needs to recede. Purposeful repetition is welcome when it describes the subject.

Their brief was “A high window, just beyond reach, throws winter light onto the interior of an empty indoor public swimming pool. A sagging lane rope crosses the shallow end of the drained basin. Let the building feel inhabited by whatever has just left it.” *After the Whistle* used 406 strokes on 800 × 552. *After the Last Length*, the guided work, used 367 on 1152 × 864. Both final PNGs reproduced byte for byte after export, and the archived recipes rebuild the exported studies exactly. [After the Whistle](quality-evidence/quiet-accents/whistle/selected.png) · [After the Last Length](quality-evidence/quiet-accents/last-length/selected.png)

A fresh reader preferred the guided painting in the whole and in both native details. Its recessed window and connected rope fitting read more clearly, and the exposed walls, corner, ladder and drain establish an empty basin. *After the Whistle* gave the light more prominence. Its floor stripes can look like reflections in water. The close-ups show form at each study's own native size under matched lighting. Differences in artist, brush kit and canvas size limit what this pair can establish about the instruction. [Whole](quality-evidence/quiet-accents/whole-blind.png) · [Window](quality-evidence/quiet-accents/window-blind.png) · [Anchorage](quality-evidence/quiet-accents/anchor-blind.png)

The guided artist rejected a floor pass that joined the tile strokes and covered part of the rope. The selected fork leaves the rope continuous, cools the wall and reworks the attachment. Both paintings still show similar rounded brush landings across different materials, and the guided painting needs a clearer change in the shape of the winter light at each plane. The next comparison should use light and shadow across the wall, coping and dry floor to test whether a quiet passage can explain the space. [Native floor decision](quality-evidence/quiet-accents/last-length/floor-comparison.png)

To rebuild the studies, run the commands below from the repository root. Use `--variant block-in` or `--variant before-finish` to see the earlier states. The `last-length` recipe also has `--variant rejected-floor`.

```sh
python3 evaluation/authoring/edge_turn_replay.py whistle work/whistle.json
python3 evaluation/authoring/edge_turn_replay.py last-length work/last-length.json
python3 paint.py render work/whistle.json work/whistle.png
python3 paint.py render work/last-length.json work/last-length.png
```

[Whistle replay receipt](quality-evidence/quiet-accents/whistle/replay-receipt.json) · [Last Length replay receipt](quality-evidence/quiet-accents/last-length/replay-receipt.json)

### Separate light from the receiving surface

Two late edits on *After the Last Length* used the same brush, color, load amount, pressure envelope and duration for each corresponding stroke. One followed a continuous diagonal. The other changed direction at the coping, wall face and floor. A third late edit added short ladder and rope shadows to the second branch. The blind reader ranked the saved painting first at both scales. The stepped treatment kept the planes clearer than the continuous diagonal, but its floor light still read as one large dab. In the shadow branch a dark stroke cut into the visible rope. The native rope guard showed up to 112 µm of height change. The door, window and anchor guards kept their RGB, amount and free height. [Whole plate](quality-evidence/cast-light/late-whole-blind.png) · [Native plate](quality-evidence/cast-light/late-native-blind.png) · [Measurements and rankings](quality-evidence/cast-light/late-receipt.json)

An earlier edit brought the color of the old highlight strokes closer to the base planes. Its control waited for the same duration as the comparison's inserted gestures. The comparison painted a narrow cap, a turn down the tile wall and a longer floor passage before the later rope and tile work. In the blind comparison, the saved finish still ranked first. The muted control was quiet and left weak evidence of cast light, while the more continuous bright patch read as a painted lane or a reflection. The rope stayed visibly continuous across it. The public CLI reproduced the brighter version's decoded pixels exactly. [Whole plate](quality-evidence/cast-light/earlier-whole-blind.png) · [Native plate](quality-evidence/cast-light/earlier-native-blind.png) · [Measurements and rankings](quality-evidence/cast-light/earlier-receipt.json)

Replay `last-length` with `--variant cast-soft`, `cast-stepped`, `cast-stepped-shadow`, `cast-muted` or `cast-shape`. All five preserve the original as the selected version. The lighting tests suggest that a stronger ray alone does little for a floor whose meeting with the wall is hard to read.

A follow-up kept the floor light and reworked the seam where the tile face meets the floor. The blind reader preferred the version with the quiet continuous seam and several turned grout accents. Adding another light patch weakened the boundary. The grout still read as repeated hooks at native size. A final cutback kept the seam and one faint oblique mark. The reader preferred it to both the fuller revision and the original at whole and native size. In both seam versions, the saved window, center floats, door and right rope fitting kept exactly the same RGB, paint amount and free-surface height within their guard crops. The broader pool still has loose floor detail. [Whole comparison](quality-evidence/cast-light/junction-cutback-whole.png) · [Native comparison](quality-evidence/cast-light/junction-cutback-native.png) · [Guard and review receipt](quality-evidence/cast-light/junction-receipt.json)

Use `--variant cast-joint`, `cast-joint-light` or `cast-cutback` to replay the native revisions. Keep the protected crop separate from the area you want to change.

### Two new briefs with light crossing materials

Two fresh artists painted from imagination with the same native engine. They chose their own compositions, tools and values. Their extra guidance was to decide where the light lands, how the boundary changes when a surface turns, and where something interrupts it. The briefs placed low sun in a ferry cabin and harsh sun at a kitchen threshold.

In *The Last Reach*, a warm band narrows and changes direction on the wall, bends across canvas and continues in flatter marks along the wood. The blind reader slightly preferred the selected light version to a wider wall veil in the whole. The native light details tied. The reader initially mistook the compact garment for a bag. The artist forked the painting and extended a sleeve over the front of the bench, folded a shorter cuff on its far side, and broke up the collar. A second blind comparison preferred the new silhouette at both scales. A pocketed body and tubular cuff still weaken the cloth. The window, headland, clear seat and light across the chest kept exact native RGB in the measured crops. The 464-stroke fork replayed byte for byte. [Selected ferry painting](quality-evidence/cast-light/last-reach/coat-silhouette.png) · [Light comparison](quality-evidence/cast-light/last-reach/light-comparison.png) · [Coat comparison](quality-evidence/cast-light/last-reach/coat-comparison.png) · [Replay receipt](quality-evidence/cast-light/last-reach/coat-replay-receipt.json)

In *Four O’Clock at the Sill*, the initial floor tracks suggested wood under a bright door. The artist quieted the tracks, turned the light at the raised board and joined the knife and fruit into clearer masses. The blind reader preferred the revised whole and close-up for the quieter setting and more cohesive orange. The earlier knife has a clearer distinction between handle and blade to that reader. The selected version still gives the cut fruit insufficient radial structure and the cast edge is too diffuse at the floor and bevel to convey harsh sun. A final paint correction to the blade preserved the checked cast-edge crop exactly in RGB. The 490-stroke export reproduced the final PNG byte for byte. [Selected kitchen painting](quality-evidence/cast-light/four-oclock/selected.png) · [Blind comparison](quality-evidence/cast-light/four-oclock/light-comparison.png) · [Replay receipt](quality-evidence/cast-light/four-oclock/replay-receipt.json)

The independent trials show that a visible change in light can help explain a turn. Both works still need better material and shape definition. Their different briefs, tools and artists leave the contribution of the extra guidance unisolated. Rebuild `last-reach --variant coat-silhouette` and `four-oclock` with the same helper. Use `--variant block-in` for each early head or `--variant before-finish` for the point before the last corrections. The `last-reach` branch also retains `--variant overstated-light`.

### Keep the cast edge on the receiving plane

The finished kitchen still had a diffuse change of light near the board. Painting a narrow bright line along it increased the maximum median luminance step on the upper floor from 2.92 to 8.85 code values per sampled pixel. The line also rose 24.72 code values above the brighter flank. The blind reader found more direct sun at whole size and a distracting raised-looking rail at native size. A wide patch of shadow on the other side of the boundary lost the shape of the turn. The saved finish led the first native comparison. [Whole plate](quality-evidence/hard-edge/large-whole-blind.png) · [Native plate](quality-evidence/hard-edge/large-native-blind.png) · [Image profiles](quality-evidence/hard-edge/edge-luminance.json)

The next comparison confined the revision to the board corner. A short interruption at the rim, differentiated bevel and small value changes made the thickness read more clearly. The blind reader tied the brush-only and knife-plus-brush options at both scales and preferred them to the saved version. Extending the shadow onto the floor introduced a capped lavender patch. The long bright cap below the board still reads much like a brushstroke. In a separate footprint probe, the knife's deposit fell off sharply at the outside of its contact. The brush and knife versions were close visually on the actual corner. Use the opened native preview to choose between them. [Matched crops](quality-evidence/hard-edge/corner-comparison.png) · [Raking crops](quality-evidence/hard-edge/corner-raking-blind.png) · [Footprint measurements](quality-evidence/hard-edge/footprints.json)

A third comparison changed only the charge on one early sun stroke. The middle-value control used one tint. The split charge retained the warm paint on the lit side and used a subdued color on the shadow side. The original path and all later gestures replayed. Paint amount matched cell for cell immediately and in the finish, and total supplied and deposited amounts matched. The split clearly shifted the early color edge within the existing stroke, and later layers softened it. In the finished threshold 21,385 RGB pixels changed, and the fruit guard also changed in 395 pixels by up to three RGB levels. Compare the finished guard when changing the color of an earlier stroke. [Matched early and final views](quality-evidence/hard-edge/split-charge-stage.png) · [Replay receipt](quality-evidence/hard-edge/split-charge-receipt.json)

The public journal fork used the knife-plus-brush option. The board-corner crop gained about 515 native volume units, compared with about 866 for the tied brush-only trial. An isolated knife preview kept the fruit guard's RGB, amount and relief equal. At the finished revision, the fruit, painted knife and courtyard guard PNGs, summed paint amounts and peak heights matched. The exported study reproduced the journal PNG byte for byte. [Verified correction](quality-evidence/hard-edge/kitchen-verified.png) · [Journal receipt](quality-evidence/hard-edge/corner-replay-receipt.json)

Replay the first comparisons with `four-oclock --variant edge-bright-line`, `edge-brush-side` or `edge-knife-side`. Use `edge-corner-only` or `edge-corner-knife` for the smaller repairs and `edge-joined-shadow` for the wider corner treatment. The early charge controls are `edge-shared-tint` and `edge-split-charge`.

### A fresh workshop painting

In *Before the Door Goes Up*, a fresh artist painted a bicycle repair bench from imagination. The brief asked for morning light across a painted vise, gray bench, folded rag and steel wrench. The artist chose the kit and composition. The extra guidance was to establish where the light firms, changes direction or disappears as it crosses different materials. [Early painting](quality-evidence/hard-edge/workshop/block-in.png) · [Selected painting](quality-evidence/hard-edge/workshop/selected.png)

The artist previewed an isolated pass through the seam at the modeled head. It changed 3,343 RGB pixels and kept the protected linen's RGB, amount and height exact. The preview looked like an opaque stripe and the artist rejected it. In the wider revision the bench light carried more clearly through the wrench. The blind reader preferred the first finish at whole size and along the bench edge, and the earlier modeled version for its separate cloth folds. The first finish also glazed over part of the vise. The artist took the steel and cloth changes forward on another fork and kept more of the foot and handle. [Blind edge views](quality-evidence/hard-edge/workshop/first-finish-edge.png) · [Blind cloth views](quality-evidence/hard-edge/workshop/first-finish-cloth.png) · [Rejected preview](quality-evidence/hard-edge/workshop/rejected-preview-after.png) · [Preview receipt](quality-evidence/hard-edge/workshop/rejected-preview.json)

The next fork traced a firmer shadow around the wrench and down the bench front. It gave the front a stronger turn, and the added dark pass covered part of the steel edge. The artist and blind reader preferred the earlier fork at both scales. The workshop still shows a distinct light wedge on the wall that loses continuity in the brushwork below the vise. The cloth and bench come close in value where they meet. [Matched front-lip versions](quality-evidence/hard-edge/workshop/front-lip-comparison.png)

The 243-stroke selection and the rejected front-lip fork each reproduced their PNGs byte for byte. Rebuild `workshop` for the selected revision, `--variant block-in` or `modeled` for an earlier view, `--variant bench-overlap` for the first finish, or `--variant front-lip` for the last rejected pass. [Edge in raking light](quality-evidence/hard-edge/workshop/edge-raking.png) · [Cloth in raking light](quality-evidence/hard-edge/workshop/cloth-raking.png) · [Native material measurements](quality-evidence/hard-edge/workshop/material-views.json) · [Replay receipt](quality-evidence/hard-edge/workshop/replay-receipt.json)

### Give the fabric a free corner

In the workshop finish, the rag and bench sit near one another in value. Strengthening the dark contact or adding a curved inner fold made the cloth look rolled. The reader preferred the saved finish to the alternatives at both scales. Two pad lifts reduced the cloth crop's paint by 124 native volume units and lowered the surface by up to 26.3 µm. The visible difference was small. Recutting the crease over the lift still made a strong roll. [Contact and fold comparison](quality-evidence/linen-contact/late-blind.png) · [Pad comparison](quality-evidence/linen-contact/pad-blind.png) · [Pad measurements](quality-evidence/linen-contact/pad-receipt.json)

A separate replay kept five broad later contacts off the linen while retaining their timing. It preserved more of the earlier folds, but the dark inset became conspicuous. It also changed paint in the steel and vise guard crops. The stronger alternative kept the saved finish and painted an asymmetric corner where the upper flap extends over a quieter underside. It led the blind whole and native fold comparisons. The vise and wrench still lead the whole, and RGB, amount and free height matched in the steel, vise and window guards. The nearly unbroken seam under the flap still looks stiff in raking light. [Matched whole and details](quality-evidence/linen-contact/workshop-comparison.png) · [Guard measurements](quality-evidence/linen-contact/corner-receipt.json)

The public journal fork at revision 478 reproduced the selected corner byte for byte. Reducing three underside charges kept the same paths and reduced added paint in the cloth crop by 202 native volume units. The reader saw a slightly softer join, with a tie in the whole and little improvement in the ledge under raking light. [Verified workshop image](quality-evidence/linen-contact/workshop-verified.png) · [Public replay receipt](quality-evidence/linen-contact/workshop-replay-receipt.json) · [Lighter underside comparison](quality-evidence/linen-contact/lighter-contact-blind.png)

Replay `workshop --variant rag-loose-corner` for the selected cloth experiment or `rag-light-underside` for the reduced charges. Compare `rag-contact`, `rag-turn` and `rag-combined` for the original tests, `rag-lift`, `rag-cutback` and `rag-lift-cutback` for the pad series, or `rag-restore-folds` and `rag-restore-and-drape` for the earlier contacts.

### A fresh scarf and stone study

The artist of *Left at the Canal* worked from imagination with a brief about a red scarf dropped on a square parapet at dusk. The additional guidance was to find the dominant direction in the loose fabric, where it bears its weight, and a visible path from the raised fold to the resting or hanging part. The artist chose a close foreground and let the far bank recede into the cool water. [Early painting](quality-evidence/linen-contact/left-at-canal/block-in.png) · [Selected painting](quality-evidence/linen-contact/left-at-canal/selected.png)

A long coral accent made the red strip easy to follow and gave it a tubular edge. A later finish built the fringe and stone but put a string of round light marks beside the fabric. The selected fork uses shorter lights, irregular red planes and quieter flat changes in the stone. A new blind comparison ranked it first in the whole, native crop and raking view. The scarf and stone still show similar raised tracks, and the turn at the parapet has little visible flattening where the weight should bear. The 216-stroke selected head replayed byte for byte. [Blind comparison](quality-evidence/linen-contact/left-at-canal/blind.png) · [Early and finished contact](quality-evidence/linen-contact/left-at-canal/early-and-finish.png) · [Replay receipt](quality-evidence/linen-contact/left-at-canal/replay-receipt.json)

A guarded fork widened the bearing patch. The blind reader preferred that shape at both scales and still saw a cuff in the straight dark band below it. The artist kept the earlier finish for its more natural fall. The wiped preview thinned the target slightly. After the new contacts, the central crop's peak paint thickness rose from 171.31 to 191.79 µm, adding relief where the shape should feel compressed. The fringe, upper fold and canal crop PNGs matched in standard and raking light, and the fork replayed byte for byte. Check the shape of a bearing turn and the height of the paint used to show it. [Blind bearing comparison](quality-evidence/linen-contact/left-at-canal/bearing-blind.png) · [Raking comparison](quality-evidence/linen-contact/left-at-canal/bearing-comparison-rake.png) · [Guard and replay receipt](quality-evidence/linen-contact/left-at-canal/bearing-receipt.json)

Rebuild `left-at-canal` with `edge_turn_replay.py`. Use `--variant block-in` or `before-finish` for early heads, `--variant long-highlight` for the tubular accent, `--variant round-stone` for the first finish, and `--variant bearing-patch` for the last fork.

A separate cloud exploration started from `014b807` and reported five variants of this bearing patch. Three used 20%, 45% and 70% of the original loads. Two tested a closer red on the underside and then turned that stroke downhill. At 20% load the bearing-point peak fell while a nearby ridge grew. A closer red softened the cuff in standard light, and the raised edge persisted in raking light. The cloud chat records these five variants, which are absent from the archive on `main`. These are one artist's observations on one painting. [Cloud scarf exploration](codex://threads/6b043524-3958-83ea-b5d9-951a72e750fa?hostId=durable)

### Test the bearing fold before finishing

Eight early scarf strokes were revised together. Each version kept the loads, stroke durations and all later actions. The first comparison separated redirected paths from a local pressure reduction. Redirection clarified where the scarf rested and turned downward in the modeled view. With the same later strokes, the finished turn looked pinched and the reviewer preferred the saved finish or the pressure-only version. The lower pressure left more paint in the measured bearing crop. Redirecting the paths left less paint there. Those results describe this stroke sequence and its wet paint. [Labeled comparison](quality-evidence/early-bearing/scarf-comparison.png) · [Blind plate](quality-evidence/early-bearing/scarf-blind.png) · [Measurements and judgments](quality-evidence/early-bearing/scarf-receipt.json)

A second comparison used half of the path change at the original pressure. The blind reader preferred the slight improvement in weight at finished native size and saw little change in the whole. The dark band and pale fleck at the turn remain visible, and the lower fold still looks shiny. Later brush contacts propagated changes to all three guard crops. Keep the saved painting as the baseline and inspect what else changed when revising an early passage. [Matched follow-up](quality-evidence/early-bearing/scarf-milder-blind.png) · [Follow-up receipt](quality-evidence/early-bearing/scarf-milder-receipt.json)

`revise-strokes` replayed the eight path changes through the 432-action painting. An independent render of the exported fork reproduced the new PNG byte for byte. Rebuild `left-at-canal` with `--variant early-geometry`, `early-pressure`, `early-geometry-pressure` or `early-milder`. [Public edit plan](quality-evidence/early-bearing/scarf-geometry-edits.json) · [Public replay and guard receipt](quality-evidence/early-bearing/scarf-group-replay-receipt.json)

Lifting earlier on six of the later scarf strokes left less paint at the turn. The blind reader saw a stronger transverse ledge in the new version, especially under raking light. The canal guard stayed exact and the fringe and upper fold guards changed. Keep the smaller early edit for this comparison. Before shortening the contact, look for edges that a later coat might otherwise cover. Replay the trial with `--variant early-milder-late-lift`. [Matched finishing lifts](quality-evidence/early-bearing/scarf-late-lift-blind.png) · [Measurement and replay receipt](quality-evidence/early-bearing/scarf-late-lift-receipt.json)

### Paint an apron resting on a table

A fresh artist painted *After the Rain* from a greenhouse brief. They chose a muted garden behind glass, a diagonal wooden bench, a tipped pot and a hanging apron. In the first block-in, near-parallel highlights began just below the table. The next fork carried two tapering folds across the edge and into the cloth. It made the turn read earlier, with broad bands and a rounded hem still visible. [Block-in, early turn and chosen finish](quality-evidence/early-bearing/greenhouse/contact-comparison.png)

The artist and blind reader both preferred the quieter finish to the first full pass. Fewer pale condensation dabs and wood glints let the pot and apron lead. The pot's mouth reads more clearly, and the apron groups into a single mass at native size. Its stiff fold transitions and rounded highlight still recall a pouch. A local repaint made the bearing plane clearer to the blind reader. The artist kept the previous head because the replacement left an oval mark visible under raking light. Both judged the apron short of convincing cloth up close. Pot and glass crops matched in both lights in the local test. [Chosen painting](quality-evidence/early-bearing/greenhouse/selected.png) · [Blind finishes](quality-evidence/early-bearing/greenhouse/finish-blind.png) · [Blind apron repaint](quality-evidence/early-bearing/greenhouse/local-blind.png)

Rebuild `greenhouse` with `edge_turn_replay.py`. Use `--variant block-in`, `before-finish`, `bright-finish` or `local-apron` for the alternatives. The 272-stroke selection and the local repaint each reproduced their PNG byte for byte. [Selected replay](quality-evidence/early-bearing/greenhouse/replay-receipt.json) · [Local repaint replay and guard measures](quality-evidence/early-bearing/greenhouse/local-apron-replay.json)
