# Native finish trial and stopping report

**Keep the merged early junction check and the existing finish workflow.** In this trial, both blinded model readers preferred the ordinary finish at native size on both subjects. Neither arm in either painting reached convincing finished-oil quality in the supporting detail. A second local review step sharpened the artists’ diagnosis, but the resulting edits traded one visible defect for another. [Frozen protocol](Protocol.md)

| Painting | Shared head | Ordinary finish | Native-focused finish | Blind judgment |
| --- | ---: | --- | --- | --- |
| *The Bent Lip* | 468 | 482, 7 strokes, 6 views, first | 486, 9 strokes, 6 views, second | Both chose ordinary in the whole, narrowly, and at 1:1. |
| *The Last Catch* | 470 | 482, 6 strokes, 6 views, second | 488, 9 strokes, 6 views, first | Both chose ordinary at 1:1. One chose ordinary in the whole by a small margin and one tied. |

## What improved and what remains

In *The Bent Lip*, the native-focused pass shortened the purple lobe beneath the plum and carried the board grain forward. Both readers preferred the rounder ordinary plum with its cooler, broken shoulder light. The ordinary shadow still trails into a blunt dark smear. The targeted fruit has stacked patches, and raking light shows similar tracks on the fruit and wood. The colander crop held exactly in RGB, paint amount and free-surface height. The targeted pass also spread below the comparison crop into the board. [Whole and native views](colander/comparison.png) · [Blind plate](colander/blind.png) · [Native receipt](colander/receipt.json)

In *The Last Catch*, the targeted pass made the free paper edge slimmer, and a raised seam remained. The ordinary pass clarified the dark opening under the fold and the place where it catches on the wall, which both readers found more convincing. The paper still looks too thick and its relief resembles the stone beside it. Both passes stayed in the paper crop in the whole RGB image, and the guarded stones were exact in RGB, paint amount and free-surface height. [Whole and native views](orchard/comparison.png) · [Blind plate](orchard/blind.png) · [Native receipt](orchard/receipt.json)

Both authors used the current junction check at block-in. The colander used three strokes at revisions 144–150 and the orchard used four at 172–180. In each trial, both arms retained the identical near-finish action prefix, setup and light. All six images, including the common starting points, reproduced byte for byte by independent CLI render on the study machine. The coordinator rebuilt the native images separately and matched both author views. The readers saw only labeled A/B views and the briefs. They were models. There was one artist per subject, equal limits, fewer actual paint strokes in both ordinary branches and no human acceptance rating.

## Why stop here

The candle repair gave us a concrete standard for a supporting form that has to hold up beside a stronger passage. The wider program produced useful guide improvements, native swatches, practical journal forks and comparisons, and independently made originals. The early junction check earned its place in the guide with three wins in four blinded pairs. The current trial held that guidance fixed and tested the additional native-focused finishing step. More local polishing improved selected cues, and neither new painting reached the finish standard at native size. Prior scarf and apron revisions showed the same pattern of clearer construction followed by stiff edges or a raised finish.

The current line of guidance and local repaints is yielding diminishing returns. The repeated high finish required by the broader goal remains unproven. These two pairs do not isolate whether the remaining ceiling comes from local mark choices, paint delivery, or both.

## Rebuild the studies

Run from the repository root. Omit the variant for the shared near-finish. Use `--variant targeted` for the rejected finish.

```sh
mkdir -p work/native-finish-replay
python3 evaluation/authoring/edge_turn_replay.py colander work/native-finish-replay/colander.json --variant ordinary
python3 paint.py render work/native-finish-replay/colander.json work/native-finish-replay/colander.png
python3 evaluation/authoring/edge_turn_replay.py orchard work/native-finish-replay/orchard.json --variant ordinary
python3 paint.py render work/native-finish-replay/orchard.json work/native-finish-replay/orchard.png
```
