# Consistent quality in original paintings

The first failure case is *The Last Curl*. The smoke leads, as requested. Underneath it, the wax ends in blunt marks, the saucer's rim and bowl merge into one brown patch, and their contact with the table is unclear. Resolve those shapes within the original shadow values. The smoke and the existing focal order give the repair a passage to protect. [Original painting and replay](Prompt-study.md)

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

Send the request to the usual journal with its current revision guard and request ID. Use a brush in that journal. Charge and inspect it as usual. The helper keeps the chosen vertices and places pressure knots by distance. Give it enough vertices to describe the intended turn. Hold the ferrule with `ferrule_deg` if a moving orientation disrupts the mark. For deliberate pauses, continuous reversals or varying speed, author those poses explicitly. The artist still decides the geometry and paint handling.
