# Where the second pull gets its paint

On a 20% charge, the recommended flat released 94.06 native volume units on its first 12 mm pull and 16.91 on its second. During the first pull, internal exchange moved 239.72 units from the tips into the belly. The tips began with 357.54 units and ended with 65.03. At the second touchdown the belly still held 341.53. Four successive pulls reproduced the earlier brush inventories and visible scores. The trace measures an internal mechanism in the engine. The actual partition in a working oil brush remains unmeasured. [Per-pose inventories and transfer routes](evidence/second-pull/history.json) · [Individual bristle records](evidence/second-pull/brush-history.npz)

## Can fewer hairs make a convincing depleted track?

The experiment starts from the same first stroke, donor field and per-hair stores. It changes only which tips can deliver directly during the second pull, then returns to ordinary delivery on pulls three and four. Paint must be present in the selected tips. Four alternative allocations matched the second pull’s gross deposit within 0.0005 native units. Their firm-contact classifications matched at every sampled pose and shared tip positions differed by less than 0.01 pixel RMS. Concentration can shift the deposit along the stroke even when its total matches. One of the one-in-eight patterns delivered only 13.45 units at the maximum tested gain. [Live comparisons including all four pulls](evidence/second-pull/matched-pulls.json)

![Unaltered second pull at top left and five changes to which tips can deliver, at native material sampling](evidence/second-pull/Matched-pulls.png)

The more selective cases produced blank lanes but the remaining tracks stayed pale. Strong blue occupied at most one of 2,772 sampled sites in the matched runs. A separate offline redistribution fixed the available volume at every pose, horizontal position and inside/outside the scoring band. Even this idealization gave at most 0.36% strong blue with one tip in eight. Its largest allocations far exceeded a real individual hair’s available stock. [Fixed-volume rendering](evidence/second-pull/Fixed-volume.png) · [Thickness and allocation results](evidence/second-pull/fixed-volume.json)

The actual second pull averaged 0.70 µm across the window. Under the same lighting and pigment settings, uniform drawdowns first reached the strong-blue threshold at 10.30–10.55 µm and the intermediate threshold at 1.15 µm, sampled in 0.05 µm steps. For scale, allocating the entire 0.70 µm average to patches at 10.25 µm would cover only 6.8% of the window. This estimate assumes the uniform finishing geometry. Ridge shading and the actual optical properties of an oil change the relation. The photographed absorbent-ground mark showed 14.1% strong blue together with 52.9% ground-like color. Its load, gesture and wet thickness are unknown. Use the coexistence of light ground and substantial streaks to assess appearance. [Native drawdowns](evidence/second-pull/drawdowns.json) · [Physical photograph and studio conditions](https://assets.ctfassets.net/f1fikihmjtrp/4p4xA85bIBALdQeJVTwRdZ/523a72a8bc2461d3f19048604ab5f686/SC_Managing_absorbent_grounds.pdf)

## Pressure on a previously painted tail

A separate test put a loaded red flat across, then in a separate replay alongside, the tail of the same light blue flick. The initial stroke used a 25 µm pressure step on the 50 µm prepared proxy, with post-stroke leveling disabled. In a 36 × 20 site window, 160 sites had positive mobile film no thicker than 0.001 µm, 398 no thicker than 0.01 µm and 619 no thicker than 0.1 µm. These are nested sets. The test preserved their heights and pigments. It disabled pressure relay only outside the compressed footprint and only while those specific sites had no more mobile paint than at the first lift. Receiving new paint could reopen each route. The comparison also applied the general exterior-film rule to the entire returning stroke. Both returns and all variants shared an identical initial rendered image and material field. [All 54 return and control runs](evidence/trace-return/results.json)

| Returning through the tail, 25 µm step | Exterior sites affected | Maximum channel change on the full mark, out of 255 | Tagged blue picked up | Blue on first / second clean print |
| --- | --- | ---: | ---: | ---: |
| All positive films can relay | None | 0 | 1.091916 | 0.512360 / 0.214473 |
| Block original traces up to 0.1 µm until replenished | 619 eligible sites | 1 | 1.091914 | 0.512359 / 0.214473 |
| Apply 0.1 µm minimum throughout the return | All exterior films | 31 | 1.091893 | 0.512358 / 0.214466 |

Across both paths, three thickness cutoffs and 12.5, 25 and 50 µm movement steps, the existing traces relayed at most 0.00090 native volume units in summed transfers across cell faces before replenishment. Selectively closing them changed either subsequent print by less than 0.000002 units. The largest local channel change was 6 at the coarsest movement step. Applying the rule to all exterior films changed up to 5,002 pixels, with a maximum channel difference of 45. This broader intervention also affects paint arriving during the return. Paint and donor accounting closed within 0.0003 native units across the comparisons. A stationary thin-film bridge can transmit a parcel in the earlier strip test. In these moving returns, pre-existing traces had little leverage over visible color or later mechanical carry. [First arrival, material pitch, overlapping-bristle piles and strip control](First-wetting.md)

**Decision.** Keep the swept pressure and finite-film settings experimental. The finer pressure steps improve movement sampling, and limiting exterior relay prevents numerical first wetting ahead of the tail while still allowing loaded ridges. Loaded grooves remain too weak, and neither pressure variant resolves the downstream color shortfall on development crossings. Keep the historic endpoint release available as the recommended configuration while investigating delivery. Its extra groove contrast varies with sampling. Individual bend variants need a stable transport comparison with matched tip paths. [Sampling evidence](Swept-pressure.md) · [Filmed groove and bend comparisons](Pair-motion.md)

## Recommended journal

The public oil starter ran four blue strokes from one charge, a timed wait, a wipe, then nine strokes from one red charge with wet overlaps, two clean prints and another wait. The stored study embeds the complete recommended flat, preparation, optics and action history. The support occupies 30 × 15 mm with 600 × 300 material samples at 50 µm. Each stroke returned a 150 × 75 preview. Two observations inspected 96 × 72 native crops. The full export has 600 × 300 pixels. [Replayable handling sequence](evidence/handling-workload/handling.json) · [Native final image](evidence/handling-workload/Final.png)

The first red crossing picked up 89.46 tagged blue units. The next two clean contacts printed 28.69 and 10.39 blue units without picking up any more blue. Reopening the journal recovered its final revision and ledger. Rendering its exported actions reproduced the native PNG byte for byte. Forking at the crossing and repeating the first clean print reproduced the original revision and preview. These are integration and reproducibility checks. The benchmark uses native volume units because this starter has no measured wet-density calibration. [Per-stroke results and process measurements](evidence/handling-workload/timings.json)

One warm-build run on arm64 macOS took **30.0 s and 126.8 MiB peak resident memory** for the live journal, including previews, native crops and a final material measurement. Reopening took 29.2 s, exporting the action journal took 0.075 s, and replaying it to a native PNG took 30.1 s and 112.5 MiB. Creating the fork took 0.10 s. Opening that fork and painting its next stroke took 6.67 s. Each phase ran in a separate process. Startup and reconstruction of prior strokes are included in the reopen timings. These figures describe this 30 × 15 mm panel. Integrated final paint and tagged-blue balances closed within 0.0002 native units.

## Reproduction

From the repository root, the research scripts use Python, NumPy and Pillow. The public replay uses the engine's standard CLI.

```sh
python3 bench/second_pull.py
python3 bench/second_pull.py --matched
python3 bench/trace_return.py
python3 bench/persistent_workload.py
python3 paint.py render outputs/paint-physics/evidence/handling-workload/handling.json handling.png
```
