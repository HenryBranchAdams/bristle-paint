# Finish a painting

Use the brief to say what the viewer should see or feel first and which relationship carries it. A light crossing a dark field, a turn into space or a rhythm of color can do this. Open the actual block-in before adding detail. Check whether the large value masses already carry that read and name a passage you want to preserve. [Working from imagination](Agent-guide.md#paint-from-imagination)

For a replay critique, watch the exported Studio movie through the brush lift. Inspect a thin drag and a loaded ridge under a moving raking light when judging the surface. [Movie and inspection commands](integrations/fframes/README.md)

## Look at three scales

Use the live journal. Open the PNG at the `image` path in each response. Use the thumbnail for the first read, fit the full image to your viewer for the composition, and inspect the chosen native crop at 100%. Set the divisor to suit the canvas and replace the example rectangle with coordinates from your painting.

```jsonl
{"op":"observe","view_divisor":6}
{"op":"observe"}
{"op":"observe","crop":[200,161,52,23],"paint_summary":true}
```

- **Thumbnail** — Which mass or contrast claims attention first? Do the big values, focal hierarchy and depth read as intended?
- **Full view** — Follow the light across the picture. Find where an overlap, plane change, join with the background or competing accent weakens that read. Locate the passage and the neighboring shape worth keeping.
- **Native crop** — Choose a detail that could explain the problem or confirm an intentional effect. Look at the edge, direction and endings of marks, exposed ground, continuity of film and relief. Pair with a protected crop when changing a passage nearby.

When paint body or texture affects the decision, inspect the same native crop under the [raking light used in the swatch sheet](Swatch-sheet.md#try-one-in-the-engine). The standard view shows how the mark reads in the painting. The raking view reveals height variation from the paint and its ground.

## Choose the highest-value correction

Say where the problem is, what is visible and how a correction would help the brief. Choose one change whose effect you can judge. Use the scale at which the problem first appears to decide whether to rebuild a mass or adjust a local passage.

| What you see | Choices to try |
| --- | --- |
| The thumbnail breaks into competing lights or disconnected darks. | Join neighboring values into a broad mass, or lower the contrast of a competing patch and reserve the clearest light–dark meeting for the focal area. Revisit the block-in if several masses need to move together. |
| Foreground and distance sit on one plane, or the subject floats. | Clarify an overlap or place a cast or contact shadow that follows the receiving plane. Alternatively, quiet the distant background with closer values, softer joins or less prominent marks. |
| A form looks cut out or flat in the full view. | Correct the light and shadow planes where the surface turns. Or let a similar background value take over part of the silhouette while keeping a firm edge at a contact, overlap or sharp turn. |
| Cast light looks like a stripe painted onto the picture. | Follow the surface receiving it before brightening the light. Check that the floor, wall or object reads at the transition. Try a quiet join or a change along a short bevel where the surface turns. Compare the whole and the native crop before repainting a long part of the boundary. [Pool revisions](evaluation/authoring/Quality-trials.md#separate-light-from-the-receiving-surface) · [Kitchen edge comparison](evaluation/authoring/Quality-trials.md#keep-the-cast-edge-on-the-receiving-plane) |
| Evenly spaced tracks, endings or dabs call attention away from the passage. | Check how much form the underlying light or shadow already carries. Try letting that plane show, then add an accent where the surface actually turns or catches light. Retain repetition that describes water, cloth or another deliberate rhythm. Check whether a longer replacement becomes a stripe. [Stone and snow comparisons](evaluation/authoring/Quality-trials.md#test-what-the-accent-contributes) |
| Thin paint looks patchy, or thick paint dominates a quiet area. | Check whether the pale gaps expose ground or hold a thin film with `paint_summary` or `measure`. Try a continuous thin lay-in for color continuity or a light broken scumble for visible ground and relief. For a distracting ridge, thin a bounded wet area or revise the charge and overlap from an earlier head. Give thicker deposits a job such as turning a lit plane or setting a focal accent. |
| A stripe, halo or ridge appears chiefly in a lit or reduced output. | Compare the same head in native color (use `"light":{"azimuth_deg":240,"elevation_deg":45,"ambient":1}` on mapped support), at native sampling, and with the intended presentation light. If the effect follows lighting or reduction, adjust presentation or sampling and compare again. If it persists in native color or measured height, work on the paint or the underlying plan. |

Follow the primary contour at full view and native size. Keep purposeful lost edges or angular planes. When repeated landings break a curve in distracting steps, try one form-following path or a different contact on a small fork. Compare the cue that makes the object read and the neighboring shape you meant to preserve.

If a bright rounded cap obscures an edge, open the saved crop just before and after the suspected stroke to see whether the cap is a landing, a lift or a buildup across passes. Try moving the bright contact along the curve so the softer edge beneath can carry the turn. Inspect the final replay for later strokes that reintroduce the cap. [Spoon landing comparison](evaluation/authoring/Quality-trials.md#find-where-the-cap-forms)

When a small mark should wrap over a material edge, try continuing the path onto the turning plane as the brush lifts. Preview the same move with a smaller part of the ferrule charged and keep the contact only if the edge still reads in the whole. [Traced claw and moving taper](evaluation/authoring/Quality-trials.md#carry-a-moving-taper-through-the-edge)

In a quiet form, check the turn, overlap or contact that makes it recognizable in the whole. If a metal rim, shadow and puddle all start to look like the same rounded stroke, choose the cue that distinguishes each material in this light. Test the painted width on the actual underlying coat before repeating a fine accent. For a continuous bend, the optional [timed path helper](evaluation/authoring/Quality-trials.md#author-one-continuous-path) converts your centerline and pressure decisions to native poses.

When an object appears to float, follow the receiving edge into the contact and show where it disappears behind the object and where it emerges again. A small turn in the resting form and a tight shadow can help the contact read. Compare them at full size before deepening the whole shadow. [Two fresh studies of contact](evaluation/authoring/Quality-trials.md#fresh-trials-of-bearing-weight)

When a folded form seems to stop against an edge it should pass under, try carrying the visible foreground plane across the fold so the eye can follow the overlap. Let the wider form reappear below. Check the native crop for the shape of that edge and inspect the whole before keeping an extra highlight. [Two music-box catch revisions](evaluation/authoring/Quality-trials.md#make-the-lid-visibly-cover-the-ribbon)

If a long highlight makes cloth look tubular, find the free edge and where the cloth bears its weight. Try changing the outline where a loose flap leaves the surface. For a harsh crease, try a selective color revision or end a soft pass farther up the fold. Check the native shadow and raking view for a raised seam that makes the fabric look stiff. [Ribbon treatments](evaluation/authoring/Quality-trials.md#hold-the-turn-while-reducing-the-gloss) · [Matched workshop folds](evaluation/authoring/Quality-trials.md#give-the-fabric-a-free-corner)

When bright dabs break up a rim, find where the same edge turns into the darker receiving plane. Try carrying just that segment in a middle value while protecting the strongest glint. At full size, check whether the opening still reads. At native size, check whether the rim and the interior belong to the same form. [A guarded bell-rim revision](evaluation/authoring/Quality-trials.md#fresh-painting-after-the-wet-coat-change)

When a wet adjustment misses, check elapsed time, contact footprint and retained load with `inventory` before changing the composition. Use [the wet recipes](evaluation/wet-recipes/README.md) for comparable moves. Repeated passes can carry paint into neighboring shapes.

If a wet pass leaves a sharp color step, compare the native color and height immediately before and after the first stroke that produces it. A visible step with little change in height can come from the order of the wet coats. Try a guarded [live preview](Agent-guide.md#preview-a-stroke-on-the-current-paint) before adding another coat to hide it. [Curtain and snow-dab comparisons](evaluation/authoring/Quality-trials.md#a-wet-turn-and-two-fresh-paintings)

## Compare and decide

Read the exact head with `context`. Use a [live preview](Agent-guide.md#preview-a-stroke-on-the-current-paint) to compare a single landing, lift or crossing on the current paint. Preserve the journal and fork it for a correction involving a sequence of marks.

```sh
python3 paint.py context painting.sqlite
python3 paint.py fork painting.sqlite REVISION candidate.sqlite
python3 paint.py serve candidate.sqlite --context
```

Replace `REVISION` with the saved revision number and check that the fork opened at the expected digest. Use a request ID and guard edits with `if_revision` and `if_revision_id`. For an earlier gesture, use [`revise-stroke`](Agent-guide.md#revise-a-gesture-from-feedback) to replay later actions and open its immediate and finished comparisons. Use bounded replay when timing or carry matters.

Open the actual before and after images at matching scale, crop, lighting and sampling. Put the two full paintings next to each other and see which delivers the brief. Use the native crops to explain a change in edge, paint body or texture and to check the protected passage. Keep the candidate when that tradeoff improves the whole. Return to the saved head when the original reads better. Look again after any later marks that cross the edit.

When an early edit changes wet paint or the brush's charge, inspect later landings as well. A brush can encounter the changed paint again, and a top-up or a partial reload can carry that change forward. Check a crop you mean to preserve at the finished head. For related edits to several earlier marks, use [`revise-strokes`](Agent-guide.md#revise-several-strokes-as-one-passage) to see how they work together through the finish.

If a reader's observation leads to a close call, let a fresh reader judge the same before and after without the version labels. Ask which visible edge, shadow or turn makes the form easier to understand at both scales. In the spoon studies, two strokes clarified the bowl's reflection in one painting, and the original shadow read better in the other after a new contact was tried. [Matched reader revisions](evaluation/authoring/Quality-trials.md#check-the-readers-correction)

A recognizable block-in gives you enough to judge where the painting needs work. Deliver when the painting reads as intended at thumbnail and full view and the selected native detail supports that read. A spare dusk can finish with broad close values, a few lost edges and one small light. A strongly worked foreground can finish with dense directional marks and raised accents when they describe form and leave the distance quiet. If inspection reveals a consequential defect, work on that defect. If there is no worthwhile correction, record why the current head is ready and deliver it.

### Finish record

- **Intent and head** — Brief, intended read, journal revision and digest.
- **Visual decision** — Link the whole and native views that decided the next mark or justified keeping this head. Name the shape, edge or value relationship visible in them.
- **Highest-value correction** — What you saw, where, what you tried and what you protected. If ready as-is, give the visual reason.
- **Comparison and decision** — Matched before and after paths, what changed, what held up, and keep or reject. Name the head you would deliver or continue from.

### Worked evidence from Cutbank at Dusk

At revision 51 the cool tide note ends abruptly in the broad dark water. The highest-value local change for this passage was to carry the lighter veil farther right while keeping the original lift entrance. Open the [finished before](evaluation/wet-recipes/evidence/finished-guard/before.png) and [finished after](evaluation/wet-recipes/evidence/finished-guard/after.png). The extension is subtle in the whole picture and visible just right of the earlier tip. Inspect the native target `[200,161,52,23]` and the protected entrance `[75,160,66,30]`.

From the repository root, build and run the existing guarded example into a fresh directory. Run the observation requests above on both generated journals, adding the protected crop to each session.

```sh
python3 paint.py build
python3 evaluation/wet-recipes/finished_guard.py work/finish-example
python3 paint.py serve work/finish-example/original.sqlite --context
# After inspecting and quitting the original session:
python3 paint.py serve work/finish-example/revised.sqlite --context
```

For this intent, keep revision 52. The extension reads as part of the same passage and the entrance survives. The saved receipt corroborates the visual check: 945 target RGB cells changed, the target surface fell 9.07 µm on average, and the protected crop matched in all measured planes. The [receipt](evaluation/wet-recipes/evidence/finished-guard/receipt.json) identifies both heads. The [recipe and replay commands](evaluation/wet-recipes/README.md#lift-after-the-original-finishing-strokes) show how to reproduce the guarded edit and compare the native replay. This is a documented comparison of an existing painting.
