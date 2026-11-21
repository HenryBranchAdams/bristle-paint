# The flat brush against oil on canvas

The revised brush leaves strands that bend together and separate as the dark flat pulls through yellow. After five scrap pulls it still makes a visible gray mark, with a softer dark core. The strongest remaining difference shows up at the end of the wet stroke. The real oil spreads into a softer blue passage while the simulation leaves a comb of fine, sharply defined tracks. [The three brushes and real oil](Brush-comparison.png) · [Painted and filmed marks](Oil-footage.png) · [28-second stroke replay](Stroke-replay.mp4)

## The wet crossing

| Track direction within the crossing | Before, paper | After, same paper | After, primed canvas | Filmed oil on canvas |
| --- | ---: | ---: | ---: | ---: |
| Typical deviation from neighboring tracks | 1.97° | 5.11° | 4.48° | 4.53° |
| 75th percentile | 3.99° | 9.17° | 8.60° | 9.03° |
| 90th percentile | 8.38° | 16.12° | 13.40° | 20.87° |

The first two columns replay the identical study. The third changes only the support. The film is Corey D’Augustine’s blue-into-yellow passage at 8:57, on the canvas he sands earlier in the demonstration. Its threads diverge more at the extremes and its yellow-green is brighter. A second crossing at 9:00.5 also feathers into translucent blue. The reference camera angle, exposure, focus, paint formulation and hand loads differ from the digital study. [MoMA, first crossing](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s) · [Second crossing in the film](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=539s) · [Second filmed mark](evidence/film/second-crossing.png)

I used the first filmed mark while adjusting the model. The angle measures describe a projected color pattern in that fitted example. To measure it, take a one-brush-width window centered on the far edge of the yellow stripe. Follow the saved brush centerline in the simulation and the estimated middle of the painted envelope in the film. Scale each to 64 samples per projected brush width and keep the central 39 transverse samples. An oriented-gradient measurement on green minus blue estimates the direction of visible color bands. Subtract the median direction at each longitudinal slice, then pool the absolute differences. This removes most of the large hand turn. Weak and incoherent gradients are excluded. The table uses a one-sample Gaussian smoothing scale. The revised median is closer to the film than the original at all four tested scales. The camera projection, hand-selected centerline and filter scale affect the absolute readings. [Measurement code](measure.py) · [All scales and sample counts](measurements.json)

## The wiped brush

Dieter Becker uses a 2 cm bristle flat with black oil and a little linseed oil on drawing paper. The digital study starts with one charge, makes five strong pulls on separate scrap patches, then makes three light passes on clean ground. For each scanline, compare the median of the three darkest pixels inside the trace with the adjacent paper on both sides. Darkness is one minus that luminance ratio. The table reports the median and the 90th percentile across scanlines. [Becker unloading the flat](https://www.youtube.com/watch?v=QsxPlXGykn8&t=39s) · [Becker on clean paper](https://www.youtube.com/watch?v=QsxPlXGykn8&t=47s)

| Relative darkness | Before, paper | After, same paper | Bizarro | Filmed oil on paper |
| --- | ---: | ---: | ---: | ---: |
| Median | 24.97% | 20.65% | 0.00% | 21.77% |
| 90th percentile | 33.52% | 23.71% | 0.00% | 23.56% |

The revised brush kept 494 visibly changed pixels in the clean target, compared with 502 before, at a 20-level RGB threshold. The largest channel difference from clean ground dropped from 119 to 69 out of 255. The film still has a broader, softer shoulder around the gray core. The camera provides an appearance target specific to paper. [Fresh-load control](evidence/controls/fresh-brush.png)

## What the paint actually did

- **Wet transport.** Switching the donor stripe from yellow to red changed 1,046 downstream pixels by at least 20 RGB levels. Curing the donor gave exactly the same downstream pixels as removing it. The new wet-versus-cured difference covers 5,027 of the 8,625 downstream pixels. That last count includes changes in bristle motion as well as pigment color. [Cured stripe](evidence/controls/wet-crossing-dry.png) · [Red donor](evidence/controls/wet-crossing-red.png)
- **Lift and carry.** After crossing the wet stripe, the brush picked up color and kept some between its hairs. A separate landing changed 4,649 of 12,212 pixels relative to the cured control. The air gap stayed clean. Wiping before the landing returned precisely the blank ground in the landing region. Three additional diagonal studies used different widths, loads and seeds. [Wiped landing](evidence/controls/wiped-landing.png)
- **Running dry on woven ground.** With the same long pull and load, the model initially covered 99.5% of the high points and 99.1% of the low points. Near the tail those readings fell to 25.4% and 0.1%. High and low points come from the upper and lower brightness quartiles in each column of the blank woven support, including ties. Comparing each painted pixel with its own original ground removes the visible weave from the deposit measurement. Yarn pitch, height and the ground’s roughness are illustrative model parameters. [Long pull on the weave](evidence/canvas/dry-pull.png)
- **Turning onto the edge.** The tip measured 31% of the body width on the saved turn and 88% with the face held broad. Renjitha Anoop’s filmed oil leaf measures about 31% at the same edge threshold. Geometry and loading in the gesture were fitted visually. [Filmed turn](https://www.youtube.com/watch?v=EQDH02whCQo&t=257s) · [All five gestures](Five-gestures.png) · [Physical and API checks](checks.json)

## Conditions for the three-way replay

The native pair uses the same byte-identical input documents, named brushes, colors, loads, pressure, rotation, lean, timing, ground and seed. All five reference images in the third column came from Luis Bizarro’s published WebGPU renderer. Its live script and settings matched the two captured SHA-256 identities. The adapter sent the same centerline, pressure samples, nominal width and seed at 60 Hz, using depletion 0.55, spread 0.8 and continued brush load across lifts. The actual seeded hair arrangement and load scales differ between engines. Bizarro’s brush takes its orientation from travel. For the leaf it uses the original base-green load, while the native versions also apply the recorded split load and turn. At these settings Bizarro frays sooner and its wiped clean patch appears white. The artist describes the reference medium as opaque gouache. [Bizarro’s Brushes](https://brushes.bizar.ro/) · [Artist’s technique notes](https://brushes.bizar.ro/llms.txt) · [Translated inputs, frame hashes and capture receipts](comparison-inputs.json)

The movie aligns the input motion within each stroke. It slows the gestures and gives the reference brush time to finish its release. Every image comes from an observed paint state, including the detail views. The capture reproduced the stored reference image at every reference action boundary and the final native images pixel for pixel.

## What still needs physical calibration

The model now couples wet hairs, exchanges a finite amount of film across their contact, and limits how much a depleted brush deposits on raised fibers. The sharp lift, the weaker yellow-green and the missing large-angle strands remain visible. The reduced model uses effective coefficients for bending, adhesion and transfer, three-channel optical mixing and a simple surface-setting clock. Direct measurements of film thickness, brush force, oil viscosity and the actual canvas weave would distinguish those causes. [Wet-hair coalescence experiments by Bico and colleagues](https://www.nature.com/articles/432690a)
