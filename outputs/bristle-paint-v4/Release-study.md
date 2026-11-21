# Where the oil collects

Corey D’Augustine’s flat leaves two different marks within four seconds. He turns and slows at the end of the first crossing, leaving a dark blue lip around the paler film. He moves quickly through the second and the blue fades. Bristle Paint 4 reproduces the change in direction of that contrast. Its slow edge extends more evenly across the brush than the filmed edge. [Four-way moving comparison, 15.75 seconds](Release-edge-replay.mp4) · [MoMA, first crossing](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s) · [Second crossing](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=539s)

![Before, after, Bizarro’s brush and filmed oil at both releases](Release-edge-comparison.png)

## Darkness at release

Each number is the median difference in darkness between the outer lip and the film a short distance behind it. A positive difference means the lip is darker. The same horizontal sections enter each native-versus-film comparison.

| Gesture | Sections compared | Bristle Paint 3 | Bristle Paint 4 | MoMA oil |
| --- | ---: | ---: | ---: | ---: |
| Slow turning lift | 29 of 29 | −3.80 pp | +21.60 pp | +20.55 pp |
| Quick pass | 24 of 29 | −24.71 pp | −17.17 pp | −12.11 pp |

On the slow lift, the native brush leaves a rim at least ten percentage points darker on all 29 sections. The filmed brush clears that threshold on 18. In the soft film immediately preceding the turn, the mean change between adjacent transverse samples stays at 2.15 percentage points in both engine versions, compared with 1.95 in the footage. The painted sweep still looks more violet, and some narrow tracks carry more yellow into the lip. On the quick gesture, the native edge fades about five points too far. [Every edge profile](edge-measurements.json) · [Film color, texture and coverage](lift-measurements.json)

## What changed in the brush

When a wet hair peels away, a small liquid connection can stay pinned at its last contact. Its charge depends on time over that spot, available paint and motion over the surface. As the hair retreats, that connection stretches, slips and breaks. Nearby connected hairs contribute pigment from their own finite stores. This produces a short deposit in the color actually on the brush. Wet film already on the canvas influences how much stays behind. Research on separating wetted surfaces motivated the treatment of pinning and transfer. The brush parameters are empirical. [Chen, Tang and Amirfazli, *Liquid transfer mechanism between two surfaces and the role of contact angles*](https://doi.org/10.1039/C4SM00075G) · [Native kernel](src/bristle.cpp)

On the turning gesture, the final stroke deposits 23,035 model volume units. Of these, 2,267 form the thin lifting film and 281 collect at release. Compressing only the last 240 ms to 40.8 ms drops the release deposit to 98. Adding a 250 ms hold at 57% pressure raises it to 319. A near-dry brush on clean canvas leaves 0.038 in the ridge. An entirely off-canvas release leaves zero. Swapping indigo for terracotta changes the ridge from cool to warm. [Timing, pigment, pickup and conservation controls](checks.json)

At 57% scripted pressure the middle 80% of contacting tips still span 62.1 px on the 65 px flat. At 26% pressure, spring-back narrows that span to 48.3 px, down from 58.9 in version 3. At zero pressure no tip is touching. These are solver measurements. The footage supplies the visible mark and the hand motion. Hand force, viscosity, responsive bristle stiffness and wet-film thickness were not measured. Both filmed examples informed this iteration. [Before contact trace](evidence/tips-before.json) · [After contact trace](evidence/tips-after.json)

## Inputs and measurement

For each gesture the two native builds use identical paths, pigment loads, seed, pressure and ferrule rotations. The first input is the original crossing. The second approximates the faster filmed hand path. Luis Bizarro’s published WebGPU brush received corresponding positions, pressure, colors, nominal widths and seed on its 60 Hz clock. Its brush follows travel direction and has its own support and paint capacity. At these settings, pigment reaches the release measurement region on zero of 29 sections in the slow turn and five in the quick pass. That gives too little coverage for a comparable median. [Turning input](studies/wet-crossing-canvas.json) · [Quick input](studies/quick-crossing-canvas.json) · [Bizarro’s brush](https://brushes.bizar.ro/) · [Turning WebGPU receipt](evidence/bizarro-receipt.json) · [Quick WebGPU receipt](evidence/quick-bizarro-receipt.json)

Each replay segment uses a common clock across its four views. The two alignments use the first visibly separated filmed frame, about 8:56.745 and 9:00.081 respectively, with uncertainty of approximately one camera frame. The camera runs at 24000/1001 fps. The second view of the slow release plays at one-eighth speed so the edge is visible after the bristles clear it. [Source times, crops, registration and input hashes](evidence/sources.json)

Darkness is one minus the ratio of painted to unpainted Rec. 709 weighted RGB code values. Each projected brush width spans 64 samples. On each of 29 rows, three consecutive samples at least 15% darker than their original ground identify pigment. The last eligible run supplies the edge position. The lip reading takes seven samples roughly 0.05–0.14 brush widths inside that edge. The interior takes ten samples roughly 0.30–0.44 widths inside. The table summarizes the paired within-row differences. The underlying camera frames were registered on stationary features, with residuals of 0.91 source pixels across 21 features in the first passage and 1.24 across 47 in the second. Lighting, projected brush width and edge threshold affect these readings. The evidence includes 12% and 20% threshold checks. [Measurement code](analysis/measure_edge.py) · [Registered crop metadata](evidence/sources.json)
