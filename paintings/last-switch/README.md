# Last Switch

A red signal holds a rain-dark rail yard. The last warm light falls on a lamp-room window, breaks into the water beneath it and runs toward the viewer along the inner rail.

[Watch the one-minute relief film](relief.mp4) · [Open the full-size painting](painting.png) · [Download the editable painting and film project](studio.zip)

<a href="painting.png"><img src="painting.png" width="680" alt="Four wet rails cross beneath a dark blue storm. A red signal and its broken reflection stand on the left. On the right a lamp-room window glows against the clearing sky."></a>

## Look at the paint

The earlier version had a narrow pink horizon and four evenly bright rails. In the repaint the cloud bank gathers behind the signal. The lamp room cuts into the light on the far side of the yard. In the water below it, long horizontal contacts break up at the muddy bank. The red reflection sits lower and darker than the glass that casts it. Both versions were photographed at the same size and gallery light. [Compare the two finishes](comparison.jpg)

The near rails have a shadowed web and a narrower running surface. On the inner crown, a warm band was allowed to set, then covered with a thin layer of cooler oil. One pass with a wiped blade lifted up to **155.5 µm** at a point. Within the marked crop, 48 cells lost more than 0.1 µm. The source project records both surface measurements and the paint picked up on the blade.

![Matched details of the fresh knife cut, with the finished glass, water and crossing under gallery and raking light](surface-detail.jpg)

Two painters' process films informed the work. In Gwak Minji’s *Blueprints*, successive lights open either side of an unbroken blue shape. Oleksandr Nazarchuk returns from his palette to a crosspiece on a small red structure while the adjacent sky stays untouched. The first informed the dark between the rails, the second the final return to the signal and window. A generated lighting study guided color and stroke placement in the sky, water and rails. All published pigment, brushwork and surface height come from the Bristle journal. [Gwak, 0:05–0:12](https://raw.githubusercontent.com/st4rain/meenj04/ec69ee72d277375d842325a770cfffee941571e9/public/img/works/fine-art/blueprint-studies-2024/process.mp4#t=5,12) · [Nazarchuk, 0:09–0:14](https://www.nazarchukart.com/images/fineart/Paintings/sashko-courtyard-web.m4v#t=9,14)

| Journal revision | Passage |
| --- | --- |
| 2236 | The earlier finished panel. Fork here to try a different light over the same yard. |
| 2700 | The storm darkens over the signal. A warm opening cuts across the right horizon. |
| 7800 | The flooded banks reflect the sky and the roadbed falls into shadow. |
| 12946 | Horizontal ripples interrupt the reflections and the distant poles reappear through the weather. |
| 13990 | The sleeper faces, rail webs and tapered heads establish the crossing. |
| 14108 → 14109 | A wiped knife opens the wet skin over the warm inner rail. |
| 15082 | The signal hood, window panes and broken glints settle the lights in the yard. |
| 17783 | Stone faces cluster beside the sleepers. A continuous narrow edge picks the steel out from the wet wood. |
| 19709 | Parts of an older siding show through the wet grass. Two narrow running edges find their way through the distant turn. |

## Five painted pitches

| Study | What the cut describes |
| --- | --- |
| **Last Switch** | A reflection changes from a broad face in the foreground to a hairline in the distance. |
| **One Long Shaving** | A curled strip of pale wood and the steel edge of the plane that made it. |
| **Needle Down** | The stylus meets the circular grooves of a record. |
| **Broken Crown** | Pale pith separates tight clusters of dark red pomegranate seeds. |
| **Wind on the Line** | A few diagonal creases change the apparent pull of a windblown sheet. |

At thumbnail size the crossing read before the signal. It also gave the knife a reason to change width across the picture. The larger panel develops that sketch with a connected turnout, sleeper plates, standing water and a small lamp room. [See the five sketches together](pitches.png) · [Reopen any of the five pitch journals](pitches.zip)

## Reopen the panel

The 1200 × 784 journal contains all **8,188** brush and knife contacts. To open just the painting, extract its journal from the project. From the repository root, run

```sh
unzip paintings/last-switch/studio.zip Last-Switch.sqlite -d work/last-switch
python3 paint.py serve work/last-switch/Last-Switch.sqlite
```

To see the native gallery light, send

```jsonl
{"op":"observe","light":{"azimuth_deg":222,"elevation_deg":39,"ambient":0.76}}
```

To try another incision in the same wet steel, fork the journal just before the blade landed.

```sh
python3 paint.py fork work/last-switch/Last-Switch.sqlite 14108 work/last-switch/wet-crown.sqlite
```

## Watch the repaint

The 60-second film opens on the finished signal. At 0:03 it returns to the first yard. The storm arrives at 0:06. The camera follows the inner rail into the knife cut at 0:39, then visits the finished lamp room and both reflections from 0:46. The final three seconds hold on the whole panel.

The edit chooses from all **9,760** registered pigment and height samples. Extract the whole project to reopen the complete capture, camera edit and lossless stereo yard sound. Allow about 2.7 GiB for the extracted files. Its `README.txt` gives the commands for rebuilding the 1800 × 1176 film at 30 fps. [Native relief replay guide](../../integrations/fframes/README.md)
