# Last Switch

Four rain-polished rails meet under a red signal at dusk. Follow the warm edge from the lower left to the lamp house, then come back down the colder strip to the point where the two routes cross.

[Watch the relief film](relief.mp4) · [Open the full-size painting](painting.png) · [Download the editable painting and film project](studio.zip)

<a href="painting.png"><img src="painting.png" width="680" alt="Four steel rails converge in a rain-dark yard. A red signal rises on the left and a small lamp house stands against the pink horizon to the right."></a>

## Five painted pitches

| Study | What the cut describes |
| --- | --- |
| **Last Switch** | A reflection changes from a broad face in the foreground to a hairline in the distance. |
| **One Long Shaving** | A curled strip of pale wood and the steel edge of the plane that made it. |
| **Needle Down** | The stylus meets the circular grooves of a record. |
| **Broken Crown** | Pale pith separates tight clusters of dark red pomegranate seeds. |
| **Wind on the Line** | A few diagonal creases change the apparent pull of a windblown sheet. |

At thumbnail size the crossing read before the signal. It also gave the knife a reason to change width across the picture. The larger panel develops that sketch with a connected turnout, sleeper plates, standing water and a small lamp room. [See the five sketches together](pitches.png) · [Reopen any of the five pitch journals](pitches.zip)

## Look at the paint

The sky begins with a blue-gray ground. Muted pink sits in a narrow opening above the yard and returns in the puddles. Most of the ballast stays close in value to the ties. That lets a small patch of exposed warm paint carry a surprisingly long rail.

On the west rail, a warm underlayer was allowed to set before a fresh cool film went over it. One pass with a wiped knife reduced the mean paint thickness in the measured patch from **72.7 to 66.2 µm**. The final narrow edge runs through part of that wider cut. The close-ups show the deposits immediately before and after scraping, then the finished crossing under two lights. The three measurements and their crop coordinates are in the studio project's `painting.json`.

![The same west rail patch before and after a knife cut, with two native views of the finished crossing below](surface-detail.jpg)

Gwak Minji’s *Blueprints* process film informed the spacing of the lights. Around 0:05–0:12, light shapes open on opposite sides of a continuous blue field. In this yard the dark between the rails does the same spatial work. [Watch Gwak’s process film](https://raw.githubusercontent.com/st4rain/meenj04/ec69ee72d277375d842325a770cfffee941571e9/public/img/works/fine-art/blueprint-studies-2024/process.mp4#t=5,12)

| Revision | Passage |
| --- | --- |
| 293 | The ground, opening in the sky, signal and roadbeds establish the composition. |
| 752 | The timbers widen toward the viewer. Shallow water picks up the light between the banks. |
| 925 | Four steel heads follow two routes through a shared crossing. |
| 1324 | Red glass, a ladder, roof planes and windows give the yard scale. |
| 1604 → 1606 | The west rail’s cool skin is cut back with a clean knife. |
| 2236 | The reflection narrows, the red lens gains light, and the near plates sit on the timbers. |

## Reopen the panel

The native journal contains all **1,041 strokes** on a 1200 × 784 panel. From the repository root, run

```sh
python3 -m zipfile -e paintings/last-switch/studio.zip work/last-switch
python3 paint.py serve work/last-switch/Last-Switch.sqlite
```

Send this request to see the gallery lighting.

```jsonl
{"op":"observe","light":{"azimuth_deg":222,"elevation_deg":39,"ambient":0.76}}
```

To try the west rail cut yourself, fork the journal at revision 1604, when the cool paint is still wet.

```sh
python3 paint.py fork work/last-switch/Last-Switch.sqlite 1604 work/last-switch/wet-rail.sqlite
```

## Watch the crossing appear

The 75-second film opens close to the finished crossing, then returns to the bare panel. The rails appear at 0:25. The camera moves to the signal lens at 0:36 and follows the three knife cuts from 0:49. It ends with the entire panel in view.

The project contains all 2,597 paired pigment and surface-height samples, the camera and lighting edit, and the original stereo yard sound. Its `README.txt` includes the commands for rebuilding the 1800 × 1176 film at 24 fps. [Native relief replay guide](../../integrations/fframes/README.md)
