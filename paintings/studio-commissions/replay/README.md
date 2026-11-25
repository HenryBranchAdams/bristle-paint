# Four oils under moving light

[Watch the 18-second reel](four-surfaces.mp4). Each chapter opens with one committed stroke, then moves the camera and studio light across the finished painting. The gold knife mark on wet asphalt, the glint on a loose pomegranate seed, the ring beneath the heron’s foot and the red thread entering the needle all come from the artists’ journals.

| Complete painting replay | Strokes | Native samples | Film at 24 fps |
| --- | ---: | ---: | ---: |
| [The Light over the Sink](rain.mp4) | 84 | 347 | 15.83 s |
| [Vespers in Celadon](fruit.mp4) | 91 | 333 | 15.04 s |
| [The Shallow Hour](marsh.mp4) | 110 | 801 | 34.33 s |
| [Between Stitches](needle.mp4) | 35 | 155 | 7.83 s |

I replayed the accepted journals from blank on the FFrames software renderer. All four finished albedo and free-surface height fields matched the artists’ archived fields byte for byte. The complete films use a 100 ms capture interval, 5× speed, the ordinary replay light and a one-second final hold. The reel uses finer native sampling for the individual marks and the corrected studio panels for the finished close-ups. [Original art and journals](../README.md) · [Settings, field hashes and decoded-film measurements](measurements.json)

## Why the water and cloth looked embossed

![Matched views of all four paintings under the artist’s light, the default replay light, the previous studio light and the corrected studio light. A uniform gray control appears below.](lighting.jpg)

In the previous studio view, pale bands ran through the water beside the heron’s leg and across the cloth behind the needle. I tested a neutral gray surface with eight slopes. Each rose just 0.001 µm per 50 µm of run, with the direction turning by 45° per patch. The old studio lit the centers from gray 111 to 124. All eight should receive essentially the same illumination.

FFrames sampled its coarsest panorama level for diffuse light. At the top of that map, a nearly vertical surface normal can change longitude abruptly. The replay now evaluates the two studio panels analytically, using their catalog directions and radiance and matching the integrated light of each lobe with a square softbox. The eight patches now all render gray 114. The colored ridges around the fruit and the interruption in the street reflection are still visible. The panel fix applies to studio exports from existing captures.

I kept the ordinary light for whole-painting playback. The corrected studio view came closest to the artist’s finished pomegranate. The ordinary light came closer on the other three when measured against their chosen views. The needle’s red loop still looks unusually even under both lights. The next realism test I would trust is a real loaded mark, a thin drag and bare primed cloth under the same moving lamp. Their highlight widths would give us a reference for how differently exposed paint and ground should reflect light. This run used the CPU renderer.

## Color and timing in the exported movies

The renderer writes sRGB pixels. Previous MP4s marked those values with a BT.709 transfer curve, darkening midtones in color-managed playback. The encoder now signals sRGB transfer in both H.264 and the MP4 container. The color matrix and primaries are BT.709. On native-size final-frame holds, mean absolute error against the identically lit PNG went from 9.26 to 1.15 RGB levels on the street, 9.76 to 1.19 on the fruit, 4.15 to 1.27 on the heron and 7.76 to 1.33 on the needle. These are 8-bit per-channel differences after a color-managed decode.

The needle journal includes two 14-minute drying waits. Each contained only its endpoint. Both left the pigment color identical and changed surface height by less than 0.00002 µm. The original 5× export took 8,240 frames. The default painting timeline takes 188, including all 155 native samples. It caps a wait without interior samples at a quarter second of screen time and preserves recorded movement during leveling. With `--timing native`, all 8,240 decoded YUV frames matched the original export.

## Return to one brushmark

From the repository root, unpack the journals once and capture the needle. The same capture can supply a full movie, a passage or a still at a journal revision.

```sh
unzip -q paintings/studio-commissions/painting-records.zip -d work/commission-records
python3 paint.py relief-replay capture work/commission-records/needle/Needle.sqlite work/needle-sequence --journal
python3 paint.py relief-replay render work/needle-sequence work/thread-through-eye.mp4 \
  --after 35 --at 36 --crop 86 115 176 110 --long-edge 640 --fps 24 --speed .45 --cpu
python3 paint.py relief-replay still work/needle-sequence work/needle-eye.png \
  --at 74 --crop 104 115 110 79 --long-edge 460 --profile studio-v2 --cpu
```

The 18 ms pomegranate glint had three overview states including the opening. Capturing that single revision at 3 ms yielded eight states. All four fine captures ended on the same color and height as their corresponding overview revisions. The full record lists each fine interval, revision, crop and playback speed. [Measurements](measurements.json) · [Renderer setup and CLI](../../../integrations/fframes/README.md)
