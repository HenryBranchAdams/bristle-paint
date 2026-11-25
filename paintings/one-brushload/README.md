# One brushload, three pulls

![Three blue pulls from one charge, with the wettest at the top](three-pulls.png)

I loaded the 3 mm studio flat once with 2.000 mm³ of cobalt blue and made the same 1.13-second pull three times on fresh lanes of prepared cotton. The brush spent 0.70 seconds in the air between passes. The still shows a 30 × 15 mm surface sampled every 50 µm and rendered at 2400 × 1200. [Six journal actions](gestures.jsonl) · [Third pull under opposite lights](opposite-lights.jpg)

| Pull | Transferred to canvas (mm³) | Left on brush (mm³) | Equivalent transfer (mg) |
| --- | ---: | ---: | ---: |
| First | 0.7034 | 1.2966 | 1.1255 |
| Second | 0.2886 | 1.0080 | 0.4617 |
| Third | 0.1800 | 0.8280 | 0.2880 |

The first two columns come from the native inventory. The last column uses the published wet density of Winton Cobalt Blue Hue, 1.60 g/mL. The starting dose and gesture are studio inputs. Doubling the material sampling to 25 µm changed each transfer by less than 0.001 mm³. A physical three-pull weighing and a synchronized side view are still missing. [Pigment data](../../engine/materials/winton-opaque.json) · [Dichter, Table 1](https://www.aic-publishing.org/ojs/index.php/JAIC/article/view/277)

## What changed at lift

When several tips lift from the same wet spot, each now gets a share of the mobile paint that was there at the start of the lift step. Previously the next tip could count a neighbor's fresh deposit as more receiving film. Unreleased color stays on the brush for the next pull.

I compared the two versions against four filmed oil marks by Nic Thurman. The replay holds the registered path, estimated pressure, brush load, ground and lighting fixed. Across the four strokes, mean absolute contrast error in the body of the lift fell from 0.2700 to 0.2655. The two sparse endings improved. The fuller endings missed by slightly more. The film records an overhead view and gives no starting mass. [Photographs beside both replays](four-lifts.jpg) · [Per-stroke numbers and film source](four-lifts.json)

The blue pulls reveal a larger remaining defect. Halfway through the third mark the cotton shows through almost every groove, then a broad dark patch appears as the pressure falls. Beyond 19.5 mm from the canvas's left edge, 63% of the paint deposited by the third pass came from the film peeling off the brush flank. The patch is visible with the lamp on either side. Making the flank peel more gradually softened the patch in this study, but increased error at all four filmed endings.

## Replay the study

From the repository root, use a fresh journal and capture directory. The inventory request reads the brush at the end of the third pull.

```sh
mkdir -p work
(cat paintings/one-brushload/gestures.jsonl
 echo '{"op":"inventory","brush":"flat"}'
 echo '{"op":"capture-relief","output":"work/cobalt-surface"}') | python3 paint.py serve work/cobalt.sqlite --context
python3 paint.py relief-replay still work/cobalt-surface work/cobalt.png --cpu --long-edge 2400 --light 215 32 --output-profile srgb-still-v1
```

Use `--light 35 32` with a second output filename for the opposite lamp. To reproduce the photographic comparison, run `python3 bench/oil_lift.py work/cobalt-film`.
