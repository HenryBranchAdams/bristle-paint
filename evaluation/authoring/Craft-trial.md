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

## Follow-up on the cup contour

After the reveal, the still-life author forked revision 858 to address the lower-right cup edge. The author rejected a longer stroke that introduced a bright hook and kept a short, tapered fine-flat pull. At native size it connects the lower turn and softens the isolated end of the earlier highlight. At full view the cup still merges into its shadow. Separate dabs remain visible higher on the cup.

[Before, after and native detail](craft-evidence/sedge-finish/cup-finish.png) · [Author receipt](craft-evidence/sedge-finish/receipt.json) · [Independent replay receipt](craft-evidence/sedge-finish/coordinator-replay.json)

To replay the edit, append the [two saved actions](craft-evidence/sedge-finish/actions.json) to the [858 original actions](craft-evidence/sedge/actions.json) in the orange study. A separate public journal fork reproduced revision 860 and its published digest. All 2,301 changed RGB sites and 3,141 changed height sites were inside the registered target. The fruit and foreground were unchanged. This correction is outside the blinded scores.
