# Fresh oil in exported replays

The first target is a film of freshly laid, unvarnished oil from contact through brush lift. Under a soft studio light, a loaded ridge should catch a traveling highlight while thin passages stay quiet. The same paint can be inspected under a low, hard light. The exported movie is the first place to judge the result.

The standard export of *Lemon in Blue* shows all 74 strokes in 671 frames. Its file hash matches the approved fresh-oil film. On *Cutbank at Dusk*, the restored revision 51 retains all 180,000 pigment samples and the largest measured thickness difference is 0.00000763 µm. The known ground spike at (87, 119) drops from 580.14 to 4.46 µm of local prominence. [Watch the default movie](evidence/fresh-oil-replay/lemon-in-blue.mp4) · [Default export and historical controls](evidence/fresh-oil-replay/default-checks.json) · [Filmed brush-lift experiment](Filmed-tuft-contact.md)

![The lemon rind and nearby cloth under the same studio light with the profile and fresh-oil finishes](evidence/fresh-oil-replay/lemon-studio.jpg)

## What the finish changes

`fresh-oil-v1` uses the existing FFrames dielectric material with a single reflecting interface. A registered bare-ground height allows the film to distinguish paint thickness from a high spot in the canvas. At each native site the model interpolates slope roughness between primed cloth and oil using a smooth transition over 0–80 µm of deposited paint. The perceptual roughness endpoints are 0.85 for cloth and approximately 0.32 for continuous oil. The oil endpoint comes from the archived Burnt Sienna board fit with slope parameter 0.1033. The ground endpoint, transition and uniform fallback of 0.55 are visual estimates. Fresh paint age, pigment-dependent gloss and local binder concentration were unmeasured. [Board fit and physical limitations](Surface-light.md#the-same-oil-on-a-board-and-on-canvas)

New tiled captures carry one optional compressed float32 ground plane in the same registration as their free-surface height. The ground has its own digest and stays fixed across the sequence. Existing texture replay bundles can supply this plane on import. For historical material the original pigment, brushwork and revision remain the artwork. [Restored replay decision](../../docs/adr/0001-preserve-brushwork-in-restored-replays.md)

## What the movies show

The knife in *The Light over the Sink* leaves a broken gold mark at revision 106. On the surrounding asphalt, the profile finish produced about 250 isolated bright pixels per frame in a selected crop. The fresh-oil finish produced zero by the same threshold across 81 frames. Both exports used the same studio lights, gesture, camera and saved fields. The broader reflection along the painted ridge remains visible. This count measures the reported fleck artifact in that crop. [Pixel rule and matched measurements](evidence/fresh-oil-replay/measurements.json) · [Source painting and journal](../../paintings/studio-commissions/README.md)

In *Lemon in Blue*, the measured rind and cloth passages hold median paint depths of 146 and 34 µm. Reversing the studio key changed their luminance by 13.2 and 3.7 codes RMS with the fresh-oil finish, compared with 12.7 and 3.6 under the profile finish. The larger visual difference is where the brightest reflections fall along the painted ridges. The unlit views match across all 180,000 sites. [Measured passages and original painting](../../paintings/lemon-in-blue/README.md)

The two brush lifts were reconstructed from Nic Thurman’s oil demonstration. The captured pigment and height agree with the original replay in all 58 samples. The first physical stroke breaks into long, sparse bristle tracks. The second retains a much fuller lip. The two rendered endings still resemble each other. The footage supplies projected movement and color. Its lamp geometry and brush loads are unknown. A registered film of bare primed cloth, a thin drag and a loaded ridge under one moving lamp would let us judge local gloss directly. [Physical footage and registration](Flick-registration.md) · [Why a uniform coat was previously retained](Surface-finish.md)

## Replay the painting

Use the saved journal for *Lemon in Blue*, or recreate it from the published gestures. Then run the capture and film export from the repository root.

```sh
python3 paint.py relief-replay capture work/lemon.sqlite work/lemon-capture --journal --every-ms 100
python3 paint.py relief-replay render work/lemon-capture work/lemon-fresh-oil.mp4 \
  --finish fresh-oil-v1 --long-edge 1080 --fps 30 --speed 4 --hold 2.5 \
  --light 225 50 --light-to 287 55 --move-last 2.25 --cpu
```

The default movie and relief still use the fresh-oil finish and Studio lighting. Reproduce the former default with `--finish profile --profile current-v1`. [Journal reconstruction](../../paintings/lemon-in-blue/README.md#replay-and-relight) · [Export options](../../integrations/fframes/README.md)
