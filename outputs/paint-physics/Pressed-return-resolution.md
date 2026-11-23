# Does pressed-return pickup survive a finer material grid?

Test the experimental swept footprint under oil-fast on the same 1 mm pressed reversal at 50 and 25 µm. Repeat each grid with half travel steps and guard radii of 1.5, 2 and 2.5 times the local tip or wet-foot radius. The cell padding and all transfer laws follow the [earlier swept test](Pressed-clearance.md). The pressure solver still runs during contact. The two clean panels receive paint from the same brush after the turn. The oblique lean case uses a smooth support. Treat each gesture and support as its own matched comparison.

## Clean panels

| 1 mm prepared reversal at stock movement steps | Gross trail pickup | Held at release | First clean print | Second clean print |
| --- | ---: | ---: | ---: | ---: |
| 50 µm, oil-fast | 0.00 | 0.00 | 0.00 | 0.00 |
| 50 µm, 1.5 radius factor | 17.38 | 15.52 | 9.57 | 3.52 |
| 50 µm, 2 radius factor | 14.95 | 13.46 | 8.46 | 3.04 |
| 50 µm, 2.5 radius factor | 11.04 | 10.07 | 6.52 | 2.26 |
| 25 µm, oil-fast | 0.00 | 0.00 | 0.00 | 0.00 |
| 25 µm, 1.5 radius factor | 17.99 | 16.03 | 9.78 | 3.66 |
| 25 µm, 2 radius factor | 15.27 | 13.73 | 8.55 | 3.12 |
| 25 µm, 2.5 radius factor | 11.40 | 10.38 | 6.66 | 2.34 |

Quantities are in native volume units. At radius factor 2 the finer material grid raises pickup by 2.1% at ordinary movement steps and 3.8% at half steps. At the ordinary step, changing the factor from 1.5 to 2.5 cuts pickup by about 36% at either pitch and the same direction persists in both later prints. The oblique return goes from 2.06 to 8.52 units at 50 µm and from 2.08 to 8.56 at 25 µm with factor 2. The straight control gives zero tagged recovery at both pitches and movement steps. The full-lift control's pickup changes by less than 0.0021 native units when the guard is enabled. The matched conditions have identical paint, RGB and brush state before the turn. The short reversal with a smaller guard pulls a thicker orange edge farther into the blue and gives a visibly darker stripe on the first print. [Native color and height beside the two prints](evidence/pressed-return-resolution/panel-return.png)

## Turn over the painted sail

Put a 0.95 mm pressed hook inside the revised *Last Tack* sail stroke at revision 30 and keep the next two authored strokes from its charge. The painting, load and bristle state match at the chosen turn. The trial opens previously laid paint only during the hook. Revisions 31 and 32 run over existing paint, so the tracked quantity there is net tagged gain on the canvas rather than clean-receiver output.

| At ordinary movement steps | Trail pickup during the edited stroke | Tag held at release | Net tag on next stroke | Net tag on second later stroke |
| --- | ---: | ---: | ---: | ---: |
| Oil-fast | 0.000 | 0.000 | −10.320 | 0.927 |
| Swept footprint, factor 2 | 0.000 | 0.000 | −10.320 | 0.927 |
| Open the entire current mark at the turn | 0.293 | 0.284 | −10.277 | 0.942 |

The swept rule promoted 1,105 sites at ordinary movement steps and 1,216 at half steps. During the hook, the audit counted 6,617 evaluations of promoted cells with reachable wet paint at the ordinary step. None had a positive direct-tip pickup footprint. Opening the entire current mark at the turn gives a diagnostic upper exposure. In that comparison the tips still pick up only 0.29 native units at either movement step. The swept condition changes the full view by an average of 0.016 RGB levels per channel at ordinary steps. The sail crop's mean absolute height change is below 0.0001 µm. [Full view and native sail crop](evidence/pressed-return-resolution/last-tack-return.png)

Keep oil-fast. This simulated painted gesture supplies a limit on when reopening helps. The panels still show a measurable, visually discernible effect on subsequent clean prints. A physical test should measure how much of the returning tip overlaps the site that cleared and how much original pigment leaves the canvas and reaches the next clean receiver. The radius factor and the direct pickup footprint both need those observations. [Registered contact and film](Registered-capture.md#compare-firm-contact-and-wet-height-at-the-same-sites)

## Reproduce

```sh
PYTHONPATH=engine:bench python3 bench/pressed_clearance_scale.py work/pressed-scale
```

The 48 panel runs and six painting runs are covered by the [receipt](evidence/pressed-return-resolution/report.json.gz). The maximum reported paint or pigment ledger residual was below 0.00033 native units. The original and refactored benchmarks reproduced the same two historical-rule runs on this host. The earlier archived prefix digest differs even though the hold and printed tag agree within 0.000001 native units.

The public CLI forked the published journal at revision 32 and applied the single [guarded edit](evidence/pressed-return-resolution/sail-edit.json) at revision 30. The first 29 events and the two later action payloads matched the published journal. The resulting whole image matched the oil-fast audit exactly. The journal and its exported study produced identical packed native fields for all 21 paired color and height samples. The public replay uses the released brush. [Replay verification](evidence/pressed-return-resolution/replay.json)
