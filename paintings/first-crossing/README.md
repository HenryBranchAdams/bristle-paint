# First Crossing

A red ferry opens a dark channel through pale harbor ice. Cover the boat with a thumb and its direction is still clear. The channel widens astern, and a single hairline crack leads into the ice ahead.

[Watch the relief film](relief.mp4) · [Open the full-size painting](painting.png) · [Download the native study and film project](studio.zip)

<a href="painting.png"><img src="painting.png" width="320" alt="A red ferry seen from above, with an amber bridge window and a long blue-green channel through the ice."></a>

## Read the brushwork

The pale ground supplies most of the ice. The first broad pulls establish the water. Later strokes of pale paint cut back into the dark passage to shape the banks and the bow.

| Journal revision | What to look for |
| --- | --- |
| 32 | The water and rough hull already give the panel its direction. The pale ground ahead is untouched. |
| 139 | Pale paint cuts into the rubbed-in banks. A knife lays the faces of loose ice plates over their darker submerged edges. |
| 231 | A dark band across the wheelhouse and one amber pane give the ferry scale. |
| 283 | Two streams of wash merge behind the squared stern. A thin fracture meets the point of the bow. |
| 315 | Short marks crossing the gray bands beside the bow break their parallel edges. Broader overlapping pulls give the foreground floe a flat upper face. |

The left column shows revision 283 and the right shows 315 under the same light. In the top row, follow the edge of the red hull into the ice. Below, look at how much of the floe's top surface carries the light once the thin bright ridge is filled in.

![Matched details of the bow and foreground floe before and after the finishing strokes](finish-comparison.jpg)

## Reopen the study

Run from the repository root. Extract the journal to open the 864 × 1536 painting at revision 315 with all 158 brushstrokes.

```sh
mkdir -p work/first-crossing
unzip -n paintings/first-crossing/studio.zip First-Crossing.sqlite -d work/first-crossing
python3 paint.py serve work/first-crossing/First-Crossing.sqlite --context
```

Send these requests to see the painting under the light used for the published still and close the session.

```jsonl
{"op":"observe","light":{"azimuth_deg":229,"elevation_deg":42,"ambient":0.78}}
{"op":"quit"}
```

To try a different finish, fork the journal just before the last changes to the bow and foreground plate.

```sh
python3 paint.py fork work/first-crossing/First-Crossing.sqlite 283 work/first-crossing/before-finish.sqlite
python3 paint.py serve work/first-crossing/before-finish.sqlite
```

For a portable study JSON, run `python3 paint.py export work/first-crossing/First-Crossing.sqlite work/first-crossing/study.json`.

## Study the camera move

The 40-second portrait film opens on the finished bow, then returns to the bare panel. Around 0:19 the camera moves in as the bridge windows are painted. At 0:32 it skims the foreground ice plate under a low light, then pulls back far enough to see the whole channel again.

The project includes all 710 recorded pigment and surface-height samples, the camera and lighting edit, and the original stereo harbor sound. To rebuild the 1080 × 1920 film at 24 fps, extract the full project into a fresh working directory and follow its `README.txt`.

```sh
python3 -m zipfile -e paintings/first-crossing/studio.zip work/first-crossing-film
```

To frame or relight a passage of your own, open the extracted `native-relief/` directory with Bristle's renderer. [Relief replay guide](../../integrations/fframes/README.md)
