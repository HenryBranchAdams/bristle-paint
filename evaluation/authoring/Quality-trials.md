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

### Shallow curved edge

![Four ways to handle a shallow curved edge in native color and raking light](quality-evidence/shallow-rims.png)

In the first two panels the front arc uses one stroke at the same load, speed, pressure and path. Turning the ferrule produces little visual gain for this shallow arc. In the third panel the brush keeps the same initial charge but lifts twice inside the arc. The internal gaps and rounded ends remain visible under both views and break the shape into three marks. In the fourth panel a dimmer continuous turn carries the geometry and a shorter, lighter pull describes the near edge. That treatment changes paint, path and contact together. Try it in a passage where the edge needs to read in shadow.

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
