# Matched visual review

The v1 runner replays eight repository studies and captures 17 committed states. Each packet adds one independent repeat and one flat-height substitution. Open the common comparison's `report.md` to reach the anonymous packet, blank ballot, control images, reveal, and results. Give reviewers only the `review/` directory. It works offline.

## Capture and compare

For an oil replay, judge the encoded default Studio movie first. Freeze color, combined height, prepared ground, scale and timing. Inspect the same thin and loaded passages under moving raking light, then use the native-grid unlit view to check pigment registration. [Matched movie and capture recipe](../outputs/paint-physics/Fresh-oil-replay.md)

From the topic checkout, install Python 3.10+, NumPy, Pillow and jsonschema 4.18+, the C++17 engine prerequisites, Node 20.19+ or 22.12+, and Chromium with WebGL2. Set `BRISTLE_CHROMIUM` to the browser executable, or install the browser expected by the viewer's pinned playwright-core. Use a fresh output directory for each run, comparison and tally.

```sh
npm ci --prefix integrations/web-viewer
export BRISTLE_CHROMIUM="$(command -v chromium)"
python3 evaluation/evaluate.py run work/native visual-corpus
python3 -m unittest discover -s evaluation
```

**Fixed actions.** Install the same corpus and capture harness into a separate historical checkout. Source hashes and revision lists fix the study and checkpoints. One viewer checkout renders both engines. The receipt identifies the native library used on each side. Use a single ID such as `visual-tools` in both runs for a quick comparison.

```sh
topic=$(git rev-parse HEAD)
git worktree add --detach ../visual-engine-old cc4fbcce264d2bfc87afc2e54a347244f6382614
git -C ../visual-engine-old checkout "$topic" -- evaluation
git -C ../visual-engine-old commit -m "Apply visual harness to historical engine"
python3 ../visual-engine-old/evaluation/evaluate.py run work/historical visual-corpus
python3 evaluation/visual_cases.py packet work/historical work/native work/engine-packet
```

**Fixed native.** Supply the same native receipt twice and select each viewer checkout. Both receive identical recorded pigment and free-surface height, camera, viewport, DPR and light settings. A viewer with BRSL v2 support also receives the registered ground from the paired measurement. Historical viewers use the original v1 snapshot. Each viewer uses its own dependencies. The driver uses the public viewer API, the locked Three.js renderer and Chromium's ANGLE SwiftShader backend. Version, source digests and measured WebGL backend are in the reveal. To exercise the built-in flat diagnostic across the corpus, use `--flat` with a single receipt on both sides.

```sh
git worktree add --detach ../visual-viewer-old bdd714e421a2b7ee10f3a6cc83323779fe2ff8e2
npm ci --prefix ../visual-viewer-old/integrations/web-viewer
python3 evaluation/visual_cases.py packet work/native work/native work/renderer-packet \
  --viewer ../visual-viewer-old/integrations/web-viewer --candidate-viewer integrations/web-viewer
```

## Studio lighting on a fixed native run

Run `python3 evaluation/studio_lighting.py work/native work/studio` on a visual run containing `visual-cutbank` and `visual-tools`. It uses the exact same native snapshot in the browser and FFrames, retains the named profiles and hashes, checks neutral and flat controls, and shows a short light and camera sweep. `--browser-only` omits FFrames and video verification. [Profile comparison and findings](../outputs/paint-physics/Studio-lighting.md)

Run `python3 evaluation/finish_transition.py work/finish-transition` to compare the current Fresh Oil thickness transition with a diagnostic alternative on the frozen *Lemon in Blue* painting, its bare primer and the revision 106 asphalt control. The run captures both FFrames CPU and WebGL. [Physical comparison limits and replay](../outputs/paint-physics/Fresh-oil-transition.md)

## Corpus and native evidence

| Case | Source and intent | Split |
| --- | --- | --- |
| visual-vessel | Original ochre vessel on the mapped viewer ground. Block-in, lit rim, turned wall and cast shadow. | Development |
| visual-cutbank | *Cutbank at Dusk*. Broken bank and quieter sky. | Development |
| visual-tools | Existing shared wire study. Brush, knife and pad boundaries at revisions 2, 3 and 4. | Development |
| visual-cross | Legacy calibrated joined crossing. Depletion and broken coverage. | Development |
| visual-sponge | Frozen public porous sponge panel. Pressure, rotation, drag, wet pickup and receiver print. | Development |
| visual-profile | Frozen firm-sparse brush panel. Pressure ramp, fresh and set crossings, repeated prints. | Development |
| visual-return | Frozen firm-sparse reversal with sustained contact, followed by prints. | Holdout |
| visual-sound | *The Last Light on the Sound*. Layered water and shoreline. | Holdout |

Use development IDs for iteration and reserve the two holdouts for validation. The three small compressed study documents freeze the outputs of `bench/porous_sponge.py:panel()`, `bench/brush_profiles.py:panel("firm-sparse-v1")`, and `bench/brush_profiles.py:reversal("firm-sparse-v1", False)`. The registry pins the actual source bytes, crop and revisions for each case. Each complete study contains its ground, tool definitions, seed or public seed default, material settings and actions. The vessel uses original gestures and the repository's synthetic ground. The corpus uses no external reference images.

Each checkpoint retains a full browser BRSL snapshot with native unlit sRGB and float32 free-surface height, plus a public measurement ZIP with ground, paint amount, mobile inventory and available material fields. The full overview and 1:1 detail use wire RGB. The viewer displaces the surface and computes normals from measured heights at physical pitch for the 640 × 360 rake. The native crop uses full-canvas top-left coordinates. Ground-inclusive height is relative to the specimen datum. Subtract the colocated ground to get paint thickness in µm. The reveal records the location and value of the highest free-surface site and the ground there. The measurements preserve the complete planes for further inspection.

## Ballots and promotion

Open `review/index.html` and fill a copy of `review/ballot.json`. Each row takes left, right, tie or unable and a localized reason. Composition applies to paintings. Complete the reviewer ID and keep the packet and rubric versions. The coordinator can tally all submissions into a fresh results file and attach it to the same common report.

```sh
python3 evaluation/visual_cases.py tally work/engine-packet work/engine-packet/round-1.json reviewer-1.json reviewer-2.json
```

Tally verifies the image hashes and preserves each judgment, reviewer, case, revision, dimension, count and uncertainty. Left/right preferences become candidate-relative wins or losses after reveal. The initial zero-reviewer result records the absence of ballots. Pixel changes and native height deltas locate differences. Human reviewers decide their artistic significance.

To promote a reviewed candidate, retain its v1 run directory, comparison directory, ballots and results together. Record the selected run path and commit in the review decision. Pass that saved run as the baseline in the next packet. Existing directories and results retain their identities. The optional FFrames CPU pipeline remains available through the shared relief case. These packets use the browser profile.

## Retained milestone run

The 23 MB evidence archive on the reviewed topic commit contains both complete native runs, public measurement ZIPs, BRSL snapshots, and both comparison directories. Unpack it into a fresh directory and open `engine-packet/review/index.html` or `renderer-packet/review/index.html`. The adjacent `report.md` and `reveal.json` are for the coordinator. [Download milestone evidence](https://github.com/HenryBranchAdams/bristle-paint/raw/06d380b4df4907294cf0ca29f694d88925a894f2/evaluation/visual_evidence/milestone-1.tar.xz)

The archive SHA-256 is `3eef8406b864db96b7117b5bca502a1d65c70f0d14f2ccb28d4ef886735051dc`. Main retains the pinned inputs and packet generator.

```sh
mkdir -p work/retained-1
tar -xJf /path/to/milestone-1.tar.xz -C work/retained-1
```

| Actual run | Observation |
| --- | --- |
| Fixed actions | Historical kernel `e93051ff085ad0e7` and current `b5829fc333f6fc1a` each passed 8/8 captures. Across 17 checkpoints, unlit RGB, physical height and paired images matched. |
| Fixed native | Viewer `bdd714e` and the viewer at the issue base consumed the same 17 current snapshots. The 17 ordinary raking pairs matched. |
| Controls | Both packets retained the brush/knife/pad revision 4 control at 100 µm native pitch. The flat substitution changed 47,330 of 230,400 raking pixels. Both overview and detail had zero changed pixels. The independent repeat had zero changed pixels in all three views. |
| Provenance example | The highest site on that tool panel was (43, 65). Free surface was 85.803 µm above datum and local ground was 13.000 µm above datum. |
| Review | Each packet has 19 pairs and 82 dimension rows. No human ballots were collected during implementation. |
| Backends | Chromium 156.0.8078.79, SwiftShader WebGL2, Three.js 0.182.0. Both builds used the dielectric MeshPhysicalMaterial with metalness 0, roughness 0.73 and clearcoat 0.10. The Cloud shell had neither Cargo nor fframes-cargo. FFrames and hardware GPU captures were unexecuted. |

The captures used the clean harness at `d1c968dbc78cd1be9a66209da46696b087e88a42` and its overlay on `cc4fbcce264d2bfc87afc2e54a347244f6382614`. The packet generator digest is recorded in each reveal. Native field and rendered-pixel equality characterize these builds on this corpus. A completed independent human review remains pending.
