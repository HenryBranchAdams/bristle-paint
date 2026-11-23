# Standard preview and native relief during painting

Two fresh artists receive the same still-life brief, native blank, engine, supported contacts and [swatch sheet](../../Swatch-sheet.md). Each artist chooses the composition, palette and gestures. The 480 × 300 material grid is sampled at 50 µm. Both artists have the same limit of 420 saved edits and a target of about 12 minutes. The complete brief and input hashes are in the receipt.

The trial runner sends the standard image to one artist and a raking image derived from actual paint and ground height to the other. The raking lamp is the one on the swatch sheet at 245° azimuth, 24° elevation and 0.53 ambient fill. The assigned view is used for thumbnails, working crops and the final image the artist sees. The same lamp applies to every native-relief observation. Both artists can inspect any part of their painting and use the same material operations and numerical observations.

The runner records every saved edit, observation revision, crop, resolution and image digest. Each artist inspects their block-in, documents a consequential working decision on a matched crop, and opens the complete final picture. The review replays the actions independently and checks that every received preview matches the assigned view at its recorded head. Both finished paintings are judged in the same presentation and under the same raking light.

## What the comparison asks

- Does the key, linen and thread read clearly as a quiet still life under side light?
- Do the dominant shapes, overlaps and edges guide the eye before small detail takes over?
- Does visible paint body serve material and form? Look for useful variation in the direction, continuity and ends of marks. Check the quieter area for repeated tracks or seams.
- Can a particular edit be traced to something the artist saw in a working preview? Compare its crop in both lights. The journal records how the artist produced it.

Counts of contacts and loads help explain the handling. The two artists can make equally good decisions with different marks. The comparison between views also changes directional shading and apparent brightness. One original per view can show a mechanism on a particular passage and give a reason to test it again.

## What happened

![Both finished paintings in the standard presentation and under the same native raking light](preview-evidence/matched-paintings.png)

| | Standard preview during painting | Native relief during painting |
| --- | --- | --- |
| Painting | A · *Left Within Reach* | B · *Back at Dusk* |
| Saved edits and stroke count | 406 edits, 202 strokes | 324 edits, 160 strokes |
| Working previews | 14 | 29 |
| First stroke after a fresh load | 197 of 202 | 144 of 160 |
| Thread cleanup | Three pad lifts, then the linen and thread were repainted | Six pad lifts and six shallow knife scrapes, then the linen and thread were repainted |

Both artists reduced the blue thread after it competed with the key. The standard-preview artist saw a nearly solid blue band. The relief-preview artist reported a raised ribbon, especially at the turn, and used a clean knife there as part of the cleanup. Before repainting, the standard artist's three pad contacts removed a net 10.6 native volume units. The relief artist's longer cleanup removed 30.6 units, with most of that pickup on the pad. These totals describe separate marks and crop sizes. The finished edits replaced part of the linen and added paint around each thread. [Matched working crops in both views](preview-evidence/working-decisions.png) · [Initial cleanup receipts](preview-evidence/cleanup.json)

My first visual reading with assignments hidden favored A. Its diagonal light, brass key and contact shadow guide the eye through the painting together. B gives the folded linen a stronger silhouette and more negative space. The table in B still shows long parallel bands, especially under raking light. Relief gave its artist a useful local cue here. Both artists still favored fresh loads for most marks, and this single pair gives limited evidence about compositional or stylistic change. [Native details](preview-evidence/native-details.png) · [First visual reading](preview-evidence/blind-reading.md)

Both exports reproduced their saved journal digests. All 43 logged previews reproduced byte for byte in the assigned viewing mode on the trial host. The authors chose different palettes, compositions, and numbers of edits and observations within the shared limits. The reported reasons for the edit and the replayed crop establish what each artist saw and did in this trial. [Inputs and replay receipt](preview-evidence/receipt.json)

## Replay and review

The trial helper starts both assignments from the same saved blank. Refer to the released [artist guide](../../Agent-guide.md) for gesture and tool units. Use the assigned session for all images through the sealed final observation.

```sh
python3 evaluation/authoring/preview_trial.py prepare work/preview-trial
python3 evaluation/authoring/preview_trial.py serve work/preview-trial/alder
python3 evaluation/authoring/preview_review.py work/preview-trial work/preview-review
```

The review expects the request logs and finish records alongside each study export or its exact `actions.json` array. To replay the retained trial, copy the contents of [the standard artist directory](preview-evidence/alder) and [the relief artist directory](preview-evidence/willow) into their respective prepared directories before running the review. Open the images inside `blind/` and record the visual judgment before opening the receipt with the assignment key. The working crops show the exact decision geometry in both lamps.
