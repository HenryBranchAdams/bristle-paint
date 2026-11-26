# The Buffer Beam

The cast letters АБ 132 catch the light on the red front plate of a steam locomotive. The coupling hangs just below them. Look into the two lamps and you can see a band of pale sky in one and the dark back of the reflector in the other.

[Watch the 57-second relief film](relief.mp4) · [Open the full-size painting](painting.png) · [Download the editable studio](studio.zip)

<a href="painting.png"><img src="painting.png" width="650" alt="The dark round door of a locomotive above a weathered red buffer beam, two lamps, and a line of red spoked wheels."></a>

## From photograph to panel

Sergei Mikhailovich Prokudin-Gorskii photographed this *Kompaund* steam engine on the railway between Perm and Ekaterinburg in 1910. Its three glass-plate exposures were aligned for viewing. Three small Bristle paintings tested a view of the whole engine, the front plate, and the running gear. The middle composition keeps the coupling and its identifying letters together. The finished panel began on a new warm ground. Its color and drawing were laid down by eye. [Library of Congress photograph](https://www.loc.gov/exhibits/empire/transport.html) · [Three painted compositions](compositions.jpg)

In Susan Delgado’s studio film, she brings an earth-brown passage up to a shoulder, a bird, and several leaves. In this study, dark paint placed between the wheel spokes and inside the hanging drawhook defines their shapes after the iron is in place. [Delgado’s filmed demonstration, 0:36–0:55](https://sdelgado.com/img/11d1c921-e778-4edd-a6ff-f7c7304257d9.mp4#t=36,55)

| Revision | Passage |
| --- | --- |
| 88 | A red strip and the dark above it establish the engine’s weight on the warm ground. |
| 3235 | The connecting rod passes across three differently foreshortened wheels. |
| 4495 | A local dark opens the hole in the hanging drawhook. |
| 5188 | Shadow, bronze-colored sides, and pale faces give the five characters their thickness. |
| 7307 | A level band of sky crosses one reflector. An off-center dark wedge cuts into the light in the other. |
| 7724 | The green of the woods comes close to the soot-dark iron. The upper barrel catches an unbroken edge of daylight. |

## Under two lights

Each pair below shows the same native paint under daylight and low sidelight. Follow the thin side of a letter, the turned rim of the lamp and the line where the wheel tire meets the red casting.

![The inscription, reflector and driving wheels under the gallery light and a low sidelight](surface-detail.jpg)

## Reopen the painting

The studio contains the 1040 × 832 panel and all 3,713 brush and knife contacts, the three editable composition journals, and the camera cut. From the repository root, run the following commands.

```sh
python3 -m zipfile -e paintings/the-buffer-beam/studio.zip work/the-buffer-beam
python3 paint.py serve work/the-buffer-beam/The-Buffer-Beam.sqlite
```

Send the following request to reproduce the gallery light.

```jsonl
{"op":"observe","light":{"azimuth_deg":231,"elevation_deg":40,"ambient":0.8}}
```

The 1440 × 1152 film starts at the bare panel and ends with a four-second hold on the painting. The last moving light travels from the right-hand lamp toward the drawhook. Every frame draws pigment and height from the journal. The studio includes all 7,655 captured states, the editable shot list, and an original synthesized studio soundtrack. Its `README.txt` gives the commands to render the film again. [Relief replay guide](../../integrations/fframes/README.md)
