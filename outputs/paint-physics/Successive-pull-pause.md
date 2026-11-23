# Let the flat rest before its third pull

Does time off the canvas give the depleted brush useful paint at the tips? Replay the first two marks from one charge, then make an identical third mark after 0, 160 or 640 ms of additional air time. The two nonzero intervals are one and four times the stock feed setting. Hold the gesture, pressure, brush, paint and prior action history fixed within each comparison. Both support proxies use the same 3 mm flat and oil-fast transfer settings. Cross the starting charge (0.20 and 0.86) with the command peak (0.20 and 0.58) on each support.

## The third mark

| Receiving surface and handling | 0 ms | 160 ms | 640 ms | Change at 640 ms |
| --- | ---: | ---: | ---: | ---: |
| Smooth, light charge and gentle pressure | 5.156 | 5.168 | 5.175 | +0.35% |
| Smooth, light charge and firm pressure | 11.439 | 11.539 | 11.597 | +1.38% |
| Smooth, full charge and gentle pressure | 45.076 | 45.270 | 45.377 | +0.67% |
| Smooth, full charge and firm pressure | 179.192 | 183.437 | 186.091 | +3.85% |
| Prepared, light charge and gentle pressure | 4.899 | 4.907 | 4.911 | +0.23% |
| Prepared, light charge and firm pressure | 12.415 | 12.533 | 12.605 | +1.53% |
| Prepared, full charge and gentle pressure | 44.550 | 44.739 | 44.861 | +0.70% |
| Prepared, full charge and firm pressure | 175.701 | 179.860 | 182.470 | +3.85% |
| *Last Tack*, lower sail reflection | 8.218 | 8.179 | 8.100 | −1.44% |

Values are gross deposits in native volume units at 50 µm. The clean tests agree in direction at 25 µm and with half movement steps at 50 µm. Across those samplings the pause changes the light-and-gentle run by less than 0.4%. The full-and-firm run gains 3.8–4.2%. A light charge with firmer pressure gains at most 1.6% from the pause, and a full charge with gentle pressure gains at most 0.8%. At a light charge, pressing firmer throughout the sequence has more effect than the pause. It raises the unpaused prepared third dose from 4.90 to 12.42, leaving the overall mark pale. At gentle pressure, a full starting charge raises that dose to 44.55 and gives a substantially stronger central band with a broken lower edge. The same dose ordering holds on smooth. [Light charge at firm pressure](evidence/successive-pull-pause/prepared-light-firm-1x-detail.png) · [Full charge at gentle pressure](evidence/successive-pull-pause/prepared-loaded-gentle-1x-detail.png)

The prepared light-and-gentle pull remains pale and parallel at both pitches. At 50 µm about 93% of the measured body contains a positive film below 1 µm and 0.02% is bare, at both 0 and 640 ms. About 27.5% of the top thickness quartile lies in runs at least a brush width long in both arms. The full-and-firm body gains about 1.4 percentage points of coverage at 5 µm on the prepared panel. Rows show the three waits in order. [Light mark at 50 µm](evidence/successive-pull-pause/prepared-light-1x-detail.png) · [Light mark at 25 µm](evidence/successive-pull-pause/prepared-light-2x-detail.png) · [Loaded mark](evidence/successive-pull-pause/prepared-loaded-1x-detail.png)

On the prepared panel the long pause raises the loaded tips from 197.01 to 238.32 volume units. The light tips go from 65.91 to 65.62 even with about 387 units in the bellies. Stored paint is conserved during the wait. The fraction of resolved hair samples bearing against the firm bed in the first quarter stays the same within each prepared arm at each sampling. At 50 µm it is about 32% in the light arm and 91% in the loaded arm. The light tips were already close to the model's idle equilibrium. Extra idle time supplies little leverage on its late marks.

## On a painting

Insert the extra wait after the second of the three same-load reflection and sail strokes in the revised *Last Tack* journal, after revision 31. With 640 ms of rest the final mark deposits 1.44% less at ordinary movement sampling and 0.96% less at half steps. The first-quarter bearing fraction decreases from 76% to 69% at the ordinary step, while total tip stock rises by roughly one unit. Brush relaxation and canvas workability can both change during the pause. The experiment measures their combined effect. Before the third stroke, the wait alone changes one canvas pixel by one RGB code, with free-surface differences below 0.00001 µm in the crop. At the end, 99 of 180,000 pixels change by three codes or more in one channel. The change is local near the reflection and hard to see at full-painting size. [Matched native crop](evidence/successive-pull-pause/last-tack-1x-detail.png) · [Original painting and persistent-load sequence](../../paintings/last-tack/revision-30/README.md)

Keep oil-fast. Use the real test to observe which charged groups still bear, the remaining brush mass, and whether the apparent gaps contain thin film. Log the actual pause before each next motion so time spent weighing doesn't obscure the comparison. A deliberately longer matched pause is useful once the normal cadence is measured. The joined scorer now reports the commanded interval and any observed interval side by side. The manufactured test recovered an imposed 5 ms offset, left a missing interval unscored and rejected a negative interval and a reading on the first pull. The native registered height, contact and backing controls also passed. These results characterize the simulator and verify the capture path. [Registered physical comparison](Physical-validation.md#capture-in-order) · [Timing and scoring inputs](Flat-brush-trials.md#three-pulls-from-one-weighed-charge) · [Manufactured timing control](evidence/successive-pull-pause/air-interval-control.json)

## Reproduce

```sh
PYTHONPATH=engine:bench python3 bench/successive_pull_pause.py work/pause
python3 paint.py serve work/pause/tack.sqlite --study work/pause/last-tack-640ms.json --context </dev/null
python3 paint.py export work/pause/tack.sqlite work/pause/tack-export.json
python3 paint.py relief-replay capture work/pause/tack.sqlite work/pause/native --journal \
  --after 31 --at 33 --crop 300 158 105 58 --every-ms 25
python3 paint.py relief-replay capture work/pause/tack-export.json work/pause/study \
  --after 31 --at 33 --crop 300 158 105 58 --every-ms 25
cmp work/pause/native/fields.bin work/pause/study/fields.bin
```

All 27 original-pitch renders matched decoded RGB from the separately built contact audit. The expanded comparison's maximum paint and pigment ledger residuals were each below 0.00212 native volume units. The reopened 640 ms *Last Tack* fork and independently exported study reproduced all five timed color and height samples and identical packed fields. [Machine-readable study report](evidence/successive-pull-pause/report.json.gz) · [Replay verification](evidence/successive-pull-pause/replay.json)
