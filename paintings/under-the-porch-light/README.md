# Under the Porch Light

A luna moth is holding on to a plum-colored porch screen. The nearer forewing catches citron light. A red-brown foot hooks onto a wire, and the two long tails turn away from the light at different angles.

[Watch the cinematic relief replay](relief.mp4) · [Open the full-size painting](painting.png) · [Download the editable journal and film project](studio.zip)

<a href="painting.png"><img src="painting.png" width="414" alt="A pale green luna moth on a dark screen, its near antenna feathered and its two slender tails curving into shadow."></a>

## Look at the paint

Follow the near forewing from its reddish leading edge toward the crescent-shaped spot. The warm, broken deposits beside the vein came from a porous sponge. On the dark side, the wing loses contrast against the screen. The tiny teeth on the antenna give the eye one crisp edge to return to. Donald W. Hall’s account of the luna moth informed the four wing spots and colored margins. [UF/IFAS species account](https://ask.ifas.ufl.edu/publication/IN737.pdf)

| Journal revision | What to look for |
| --- | --- |
| 194 | The four wing masses and the gap between the tails establish the pose. Part of the screen remains visible under the right tail. |
| 526 | Reflected green joins the overlapping wings. The changing light on the left tail makes it read as a ribbon turning in space. |
| 531–534 | A clean sponge picks up wet citron from the near forewing. Three separate touches print that charge back onto nearby wing cells. |
| 1317 | Short ivory marks turn the thorax toward the light. Fine combs are visible on the antennae. |
| 1602 | The warm eyespot crescents enclose cool windows. A worn latch and a few interrupted wires place the moth against the door. |

The crops below show identical areas under the gallery light and under a low sidelight. On the forewing, the low light picks out the pigment left between long bristle tracks. Follow the tail to where that raised film thins back into the ground.

![Paired native crops of the forewing, antenna and tail under gallery and raking light](surface-detail.jpg)

## Reopen the study

The native painting measures 1064 × 1160. Its journal holds all 802 brush and sponge strokes. From the repository root, run the following commands.

```sh
python3 -m zipfile -e paintings/under-the-porch-light/studio.zip work/under-the-porch-light
python3 paint.py serve work/under-the-porch-light/Under-the-Porch-Light.sqlite
```

Send the following request for the gallery view. The full revision identity and pigment pickup readings are in `painting.json` inside the project.

```jsonl
{"op":"observe","light":{"azimuth_deg":219,"elevation_deg":43,"ambient":0.8}}
```

## Watch the light move

The 62-second film opens on the finished forewing and pulls back to reveal the moth. At about 0:26 the camera returns to the sponge work as it happens. At 0:46 the antenna is drawn. The last pass skims the twisted tail before holding the whole painting.

The project includes all 1,911 paired pigment and surface-height samples, the camera and lighting edit, and the original stereo porch ambience. Its `README.txt` gives the commands to rebuild the 1320 × 1440 film at 24 frames per second. The saved capture also opens in the standard renderer for a different camera or light. [Relief replay guide](../../integrations/fframes/README.md)
