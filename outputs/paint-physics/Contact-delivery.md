# Where stronger bristle contact leaves paint

On a partly wiped flat, steering more of the same dose through the most firmly pressed hairs made a few stronger tracks. On the very light pull, whose midstroke bristles still held paint, it made almost no difference. The recommended brush retains its current transfer rule. [Previous brush inventory and release timing](Wipe-delivery.md)

## Match the volume and follow the next two pulls

The trial weights a site's direct paint demand by the bristle's estimated normal approach. The overlap area, pickup rule and supply limits still apply. The trial did not move the handle or inject paint. Each pair began with identical stock, ground and gesture. A single gain for each ground and load matched the recommended brush's gross first deposit within 0.1%. The same gain then stayed in place for the two later pulls and the run with finer movement steps.

| Prepared ground, 50 µm | First pull strong blue, original → trial | Third pull strong blue, original → trial | Third pull height-profile correlation, original → trial |
| --- | ---: | ---: | ---: |
| Even wipe, 0.20 pressure | 0% → 0% | 0% → 0% | 0.777 → 0.786 |
| Left-edge wipe, 0.58 pressure | 3.54% → 5.16% | 0% → 0.07% | 0.735 → 0.698 |
| Loaded, 0.58 pressure | 77.31% → 79.08% | 32.83% → 33.51% | 0.902 → 0.896 |

The scores use the central body window. Height-profile correlation compares transverse sections one millimeter apart. A high score means the pattern persists along the stroke. On the edge wipe, the experimental third pull deposited 22.46 units against 22.31 in the recommended brush. The small drop in correlation survives halving the movement and tip-stamp steps, from 0.789 to 0.764 for the finer pair. At that step, neither third pull had any strong-blue sites. The smooth control also remained pale by the third wiped pull. The experiment changes placement at a fixed dose, but the visible gain is too small to earn a change to the brush. [First-deposit match and three pulls](evidence/contact-delivery/contact.json) · [Finer movement with frozen gains](evidence/contact-delivery/fine.json) · [Smooth comparison](evidence/contact-delivery/Smooth.png)

![Recommended and approach-weighted transfer on prepared ground. Each row has a whole stroke and a native crop enlarged twice.](evidence/contact-delivery/Prepared.png)

## Compare an independent oil sheet

Two straight marks on Emily Harman's photographed flat-shader oil swatch provide an independent appearance check. The test names a Princeton Velvetouch Flat Shader #10 and uses a primed cotton pad. The adjacent close-up identifies Quinacridone Magenta oil. The photograph gives no force, load, timing, wet height or proof that the marks share a charge. The mark widths measure 41 and 47 native image pixels through their bodies. [Artist's test and materials](https://www.jacksonsart.com/blog/2023/06/07/princeton-brushes-for-oil-acrylic-and-watercolour/) · [Original oil swatch sheet](https://www.jacksonsart.com/blog/wp-content/uploads/2023/06/Princeton_Brush_Review_Blog_Image-75.jpg)

The photographed body profiles had color-pattern correlations of 0.56 and 0.22 at sections one third of a brush width apart. The late sections scored 0.40 and 0.42. Late in both real marks, areas near the ground color sit beside substantial color. The nine recommended replays scored 0.70–0.97 in their bodies and 0.79–0.94 late. The weighted replays scored 0.74–0.96 and 0.76–0.93. The calculation accounts for bare-ground color and image sampling relative to mark width. These are comparisons of color patterns, with height and transparency unresolved on the photograph. [Registration, normalization and native measurements](evidence/contact-delivery/oil-sheet-reference.json)

The photos show travel of about 11–13 visible body widths. Extending the virtual pull from four to twelve widths at the same steady speed and pressure left the central gap. On the long edge-wipe pull, the late profile correlation was 0.878 with the recommended brush and 0.868 with the frozen trial gain. About 3.3% of that region had strong color in either arm. The photo's two late windows had 44% and 33% strong color relative to their own loaded body. Pressure reweighting changed how much paint some tracks received. It did little to interrupt them at the longer length. [Twelve-width pulls](evidence/contact-delivery/Long-pulls.png) · [Length comparison](evidence/contact-delivery/long-pulls.json)

```sh
python3 bench/contact_delivery.py
python3 bench/contact_delivery.py --fine
python3 bench/contact_delivery.py --long
python3 bench/oil_sheet_reference.py /path/to/Princeton_Brush_Review_Blog_Image-75.jpg
```
