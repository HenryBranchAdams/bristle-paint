# Where the dry flat leaves bare ground

Four straight pulls from one red load reveal two ways a dry track can become pale. A bristle can leave a thin continuous film, or it can skip the surface. In the quarter-load trial the simulated tips skipped 7.3% of a crop on the fourth pull. Lateral displacement filled every one of those gaps. The renderer still showed 88.2% of the crop as faint. This is a causal result inside the engine. The oil photographs available here cannot establish how many of their pale pixels contain a thin film.

![Fourth pull with brush displacement switched off and on, showing visible color and exposed ground](evidence/depletion-tracks/Fourth-pull.png)

## One load across fresh ground

The 3 mm flat made four 27.1 mm pulls on clean lanes of the same repeated 50 µm cotton-derived relief. The starter red charge was 0.86, with 15% directed to the outside of the tuft and the internal load biased toward the tips. The body pressure was 0.58, body speed about 25 mm/s, with an explicit touchdown and lift at either end. The forked gestures kept the first pull identical. The quarter-load sequence changed only the initial charge. The baseline isolated transfer by switching off ridge leveling. With leveling restored, faint interior coverage on pull four was 12.9%, compared with 13.1% in the baseline.

| Gesture | Gross paint deposited, native volume | Interior with strong color | Interior with faint color |
| --- | ---: | ---: | ---: |
| First pull | 600.4 | 91.3% | 0.02% |
| Second pull | 309.9 | 65.9% | 0.4% |
| Third pull | 210.0 | 40.9% | 4.0% |
| Fourth pull | 153.9 | 24.6% | 13.1% |
| Second pull at pressure 0.20 | 51.9 | 7.0% | 47.5% |
| Next pull back at 0.58, after the light second | 293.5 | 61.8% | 0.7% |
| Fourth pull from a quarter load | 18.6 | 0.14% | 87.5% |

The interior covers 445 × 36 native cells through the steady part of the gesture. Faint and strong mean below 15% and above 65% of the maximum channel difference between the prescribed red and the local bare backing. These are image diagnostics. The material mask separately counts a numerical gap at depth ≤ 1e−8. Paint and tagged pigment were balanced after each stroke. By the fourth stock pull the tuft still held 1,050 native volume units, including 926 in the belly. A pale mark alone is a poor reason to reload this brush.

![Four-pull controls with full strokes and the same native crop enlarged twice](evidence/depletion-tracks/Depletion-tracks.png)

## Why the stripes run straight

Turning the ferrule 180° on the second landing changed where the bands landed. The depth patterns correlated 0.20 at the original lateral positions and 0.53 after reflecting across the stroke. Mirroring the receiving relief while keeping the tuft orientation fixed gave 0.62 in the original coordinates and 0.12 after reflection. Both the tuft and ground contribute. The crop covers the central 60% of the nominal flat, and each transverse section had its mean removed before correlating.

The engine already checks geometric contact with the measured surface. It then uses a second factor depending on load, contact and local tooth to meter tip release. Bypassing that factor on just the second pull raised delivery from 310 to 337 and raised strong coverage from 65.9% to 74.9%. The depth pattern became more persistent along the stroke. Transverse profiles separated by a quarter brush width correlated 0.75, up from 0.57. The next two pulls also deposited less. The recommended configuration keeps the existing transfer law.

## What fills the gaps

A separate 160 × 36 native crop followed every depositing hair during the fourth pull. A split-pose replay gave the same final RGB hash as the original movement. All direct delivery in that crop came through the tip route, with a median of two contributing hairs at the original load and one at the quarter load. The route includes material delivered at the tip from its outside coat. Switching off pressure-driven displacement just before the fourth landing preserved the incoming wet brush and the first three marks. With displacement off, summed incoming tracer volumes reproduced the per-cell depth within numerical tolerance.

| Fourth-pull crop | Faint with displacement off → on | Bare with displacement off → on |
| --- | ---: | ---: |
| Original load | 31.6% → 18.0% | 0.54% → 0% |
| Quarter load | 87.6% → 88.2% | 7.31% → 0% |

On the quarter load, even the aggregate fraction of faint pixels barely registers the loss of exposed ground. The next experiment should limit how far a nearly dry contact pushes a very thin film across relief. Check recovery of these unpainted pockets alongside the forward and side piles in a loaded wet crossing and the pigment left on its next two prints.

## Comparison with photographed oil

In Werner and colleagues’ Figure 12a the upper straight oil mark has a broad, nearly uniform passage. The lower mark alternates between a broken weave pattern and long coherent bands. At a lag of one quarter of the early painted width, visible track correlations over 20–40%, 40–60% and 60–80% of the lower mark were 0.22, 0.84 and 0.92. The upper mark gave 0.17, 0.14 and 0.02, with much less measurable contrast. The stock second digital pull gave 0.55, 0.37 and 0.39. Bypassing the gate raised all three, although the physical examples show both extremes within this small sample. There is no single target correlation here. The calculation used native samples from each photograph along its fitted centerline and the commanded line for the simulation. These are previously inspected marks on linen with undocumented per-stroke force and load. The independent physical test remains a registered bare-ground and wet-relief capture paired with the same brush's successive weighed pulls. [Werner et al., Figure 12a](https://doi.org/10.2478/ama-2025-0050) · [Photograph registration and material evidence](../flat-oil-ground/README.md)

## Replay

Run the benchmark from the project root with NumPy, Pillow and a C++17 compiler. Supply the original JPEG extracted from page six of Werner’s PDF to include the physical track metrics. The benchmark verifies its SHA-256 before analysis. The isolated transfer change exists only in the benchmark's temporary native library.

```sh
python3 bench/depletion_tracks.py --photo /path/to/image-003.jpg
python3 bench/depletion_tracks.py --write-study /tmp/four-pulls.json
python3 paint.py render /tmp/four-pulls.json /tmp/four-pulls.png
```

[Per-pull inventories, deposit traces, native field hashes and correlations](evidence/depletion-tracks/results.json) · [Benchmark source](../../bench/depletion_tracks.py) · [Recommended oil flat](../../studies/oil-flat.json)
