# Fresh painting guidance trial

The trial tests how an artist discovers tools, learns from real oils and decides that a painting is ready. It uses the same native engine and authoring kit for each pair. The treatment combines [capability discovery](../../Tool-capabilities.md), the [museum oil reference atlas](../../Oil-reference-atlas.md) and the [visual finish workflow](../../Finish-a-painting.md). The two matched briefs test the combined route. Individual features would need their own repetitions and controls.

## Frozen assignments

[The trial manifest](craft-trials.json) pins a night street with a laundromat and an afternoon still life with an opened orange and a pewter cup. The street is 480 × 300 and the still life is 300 × 480. Both use 50 µm material pitch and the oil-fast transfer setup. The trial uses a cropped region of the stock ground raster, rotated for the portrait. Each artist has the same five named flats, three blade contacts, pad and sponge on its brief. Each artist chooses the composition, palette, marks, tools and any stopping point suited to the picture.

The previous guide was pinned at `639aeed`, which adds the frozen assignments without changing the guide at `0d3edd8`. The integrated guide was pinned at `86c1ece`. Each author started independently from the same short brief, with the local guidance available on its assigned checkout. The practical allowance was 25 minutes of authoring and 900 committed edits, with publication separate. The authors chose how much of that allowance each picture needed. Artists were instructed to use native paint operations and never saw preceding works or feedback from the other sessions. The same cloud dispatch defaults were used. Model samples and exact author-time instrumentation can vary.

## Verify and compare

The author exports an action list from a saved journal and records the final identity and native replay. The compact list can be reattached to the frozen setup without duplicating the ground raster. The coordinator replays each action list, checks its digest, and generates registered native color, height and raking images. `craft_review.py` uses the shared [visual packet and ballot](../VISUAL.md) with randomized sides and pair order. It verifies that raster size, physical pitch, datum, initial blank and native engine match within each brief.

For each blinded pair, assess composition and intent, local form and selective edges, repeated mark artifacts, visible material handling, and whether the picture feels ready to deliver. Inspect whole views and the registered native detail. State where a defect appears and what consequence it has. Ties and unjudgeable dimensions are valid. Read the private reveal only after recording the observations. Treat model reviews as evidence specific to the trial. The general human review gate under [#15](https://github.com/HenryBranchAdams/bristle-paint/issues/15) and the controlled [#18 pilot](README.md) remain separate.

To generate an original blank or render a matched packet from the retained actions:

```sh
python3 evaluation/authoring/craft_trials.py laundromat work/trial-blank
E=evaluation/authoring/craft-evidence
python3 evaluation/authoring/craft_review.py work/craft-packet \
  --pair laundromat "$E/lark" "$E/reed" \
  --pair orange "$E/alder" "$E/sedge"
```

See the [browser evaluation prerequisites](../VISUAL.md) for Chromium and the viewer dependencies. The packet includes the rebuilt `painting.json`, allowing a public `paint.py render` or `paint.py serve --study` check. Reviewers receive only the public `review/` area. Keep the reveal and author receipts with the evaluation record.

## Results from the two original briefs

![Original paintings under the previous and integrated guides](craft-evidence/paired-overviews.png)

| Brief | Previous guide | Integrated guide | Blinded observations |
| --- | --- | --- | --- |
| Laundromat | *First Load*, 497 edits | *First Cycle*, 852 edits | Both reviewers preferred the integrated painting on all five dimensions. They pointed to the readable washer door, the reflection's broken spacing and the quieter roofline and distant storefront. The left-to-right flow of the street and the value contrast inside the window carried the scene at reduced size. |
| Orange and pewter | *The Last Wedge of Light*, 479 edits | *The Light Left on the Table*, 858 edits | The coordinator favored the integrated painting's quieter cloth and several creases or joins. The independent reviewer preferred the earlier painting's more distinct fruit and fabric marks, rind and crumbs, and cup edge. The reviewer preferred the integrated painting's pewter relief and found a distracting stair-step along its lower-right silhouette. |

[Fixed native details](craft-evidence/paired-native-details.png) · [Per-dimension model reviews](craft-evidence/model-results.json) · [Replay and source receipt](craft-evidence/receipt.json)

The guided artists checked and revised specific passages before delivery. The street artist made the dark drum read, softened competing highlights and restrained the sign. The still-life artist reduced repetitive ridges in the upper cloth and kept a rim correction after a matched crop check. The retained actions replay their earlier views at revisions 826 and 772, respectively. All four authors chose flats and brush profiles for these briefs. The trial leaves tool switching untested in a free-choice painting. Guided sessions used more edits under the common cap. The paintings reflect differences in plan, effort, execution and stopping decisions. Two briefs and one original per condition give limited evidence about general painting quality.

All four published action lists reproduced their original journal digests on the Mac. Each originating cloud reported byte-exact local replay. Three Mac PNG hashes differ from the published Linux hashes. The reviewer images were generated together on the Mac with identical native sampling and render settings. The independent reviewer received only the unlabeled whole paintings, paired native detail and raking views. Both recorded judgments are model reviews.

## Why the artists reached for flats

The journals already contained alternatives, and both guided authors opened the tool map. All 1,441 strokes used flats. Of those strokes, 984 used the 8 px fine flat and 1,211 were the first stroke on that brush after a replacement load. The five alternative contacts had nominal widths from 30 to 45 px. Two authors even wrote dispatch helpers for named tools. The action histories show how far a brush-first paint-loading routine got them on these small, detail-heavy pictures. They leave open where a different tool would have helped.

At revision 202 of *The Light Left on the Table*, long ridges draw the eye across the upper cloth. From the same saved head, a short soft-flat pass laid a veil that obscured several ridges and left a visible diagonal band. It added 2.40 µm of mean thickness in the crop. A clean pad following the same poses lowered the surface by 0.23 µm and left most of the ridges visible.

The same firmer pad pass picked up 7.0 native volume units from the older cloth and 88.5 immediately after the new veil was laid. The fresh pass lifted much of the veil and brought back some of the underlying ridges. This comparison includes a change in both paint age and the amount available at the surface. The protected cup region matched in color and native height on every branch. For this passage, a broader painted value adjustment was more useful for hiding old ridges. The pad gave a controlled way to take back newly applied paint.

![A flat adding a veil and a pad lifting older and newly applied paint](craft-evidence/contact-choice/cloth-tool-choice.png)

Generate the orange blank with `craft_trials.py` to repeat the comparison. Keep the first 202 [original actions](craft-evidence/sedge/actions.json) and append the chosen state's `actions_after_parent` from the [contact comparison receipt](craft-evidence/contact-choice/receipt.json). The receipt records the crop, light and replay digests. This is a diagnostic on one existing passage. The guide now brings the decision about adding, moving or lifting paint ahead of stroke planning.

## Test whether handling follows the brief

Treat the uniform brush-first approach as a weakness of the original trial, alongside its gains in finish. For a follow-up, [prepare the two floodgate briefs](handling_trials.py) with the same blank, seed, native sampling, tool kit and edit budget. Small knife and pad contacts are available alongside the original kit. Give each author their own brief. The briefs share a motif and ask for different spatial and material effects. The choices of composition, mark and tool belong to each author.

Compare views at thumbnail size for the arrangement of masses and the first read. In matched-scale native crops, look for different uses of edge, direction, coverage and paint body that support the two briefs. Examine the actions for a concrete link between a passage and its handling. Several pulls from one charge, a wet join, a lift or a local impasto accent matter when their consequences are visible. Success means the pictures call for recognizably different decisions and those decisions survive native replay. Tool-use counts describe the process.

![The fog and sun interpretations of a floodgate on the same native setup](handling-evidence/paired-handling.png)

*On the Turn of the Tide* puts a small gate and rust-colored latch in a wide light field. The rail and its reflection lose contrast into the mist. The author uses short horizontal interruptions to join the water and uses the small knife for a few local accents. *Slack Water at the Sluice* makes the structure much larger and drives the eye toward warm masonry with a diagonal cast shadow. The small knife reinforces the illuminated arris. The quiet areas still show banding, especially above the rail in the sun study.

Two returning authors worked independently from their assigned brief on the same 480 × 300 blank, native build and contact kit. The newer guide, brief and available tool sizes changed together. The choices diverged visibly in layout, edges and local paint body. In the journals, 344 of 359 strokes were the first pull on that tool after a load. The remaining habit is to reset the load for each mark, even on runs that share a color and job.

Both final journal digests matched after native replay on the coordinator's Mac. Each author verified byte-exact replay on their cloud host. The Mac PNG hashes differ from the originals. The comparison uses one host, matching scales and light, and equal-size native crops centered on each author's detail. Repeat by generating the appropriate blank with `handling_trials.py`, setting its `actions` to the published array, and running `paint.py render`. [Fog actions and receipt](handling-evidence/fog) · [Sun actions and receipt](handling-evidence/sun) · [Matched replay receipt](handling-evidence/comparison.json)

### Preview during authoring

The six completed authoring runs used standard PNG previews for their whole views and working crops. One still-life artist also inspected an unlit rim crop. On these trials' saved setups, the default preview uses subtle shading from deposited paint amount. The raking images for comparison were made after authoring, using actual ground-inclusive free-surface height. Viewing native relief during authoring is an open variable in the choice of tools and settings. The [swatch sheet](../../Swatch-sheet.md) gives artists matched views before they choose a mark and a live request for checking the same light on their own passage.

### Eight water marks from one charge

Eight water strokes in *Slack Water at the Sluice* used the same fine flat and green mixture. We replayed the passage from revision 300 with the exact same gestures, first with each original load and then with the initial charge only. The brush deposited paint on every pull. With one charge, the thinner later notes sit more quietly in the water. Total deposited volume was 82% of the original, and the brush still held paint after the eighth pull. The original is an option when the later accents need similar weight. The same-load version is an option when they should subside. [Matched native crops](handling-evidence/one-charge-water.png) · [Exact action edit and material receipt](handling-evidence/one-charge-water.json)

## Follow-up on the cup contour

After the reveal, the still-life author forked revision 858 to address the lower-right cup edge. The author rejected a longer stroke that introduced a bright hook and kept a short, tapered fine-flat pull. At native size it connects the lower turn and softens the isolated end of the earlier highlight. At full view the cup still merges into its shadow. Separate dabs remain visible higher on the cup.

[Before, after and native detail](craft-evidence/sedge-finish/cup-finish.png) · [Author receipt](craft-evidence/sedge-finish/receipt.json) · [Independent replay receipt](craft-evidence/sedge-finish/coordinator-replay.json)

To replay the edit, append the [two saved actions](craft-evidence/sedge-finish/actions.json) to the [858 original actions](craft-evidence/sedge/actions.json) in the orange study. A separate public journal fork reproduced revision 860 and its published digest. All 2,301 changed RGB sites and 3,141 changed height sites were inside the registered target. The fruit and foreground were unchanged. This correction is outside the blinded scores.
