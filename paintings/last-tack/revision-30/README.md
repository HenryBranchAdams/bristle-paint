# Last Tack, earlier sail release

[Original 600 × 300](../painting.png) · [Revised 600 × 300](full-revised.png) · [Finished native crop, original left](000061-comparison.png) · [Native crop immediately after stroke 30](000030-comparison.png)

The first two poses at y=187 and 160 retain their pressure, position, and angle. On the climb the flat turns toward vertical, with pressure down to 0.32 at y=131 and 0.08 at y=119. It reaches zero at y=112 and keeps zero commanded pressure for the rest of the original clock. The brush still holds paint. The gold footprint pulls inward near the mast. Later mast and sail strokes cover much of the change, so it is easier to see immediately after revision 30 than in the finished boat.

| Rev | Original deposit | Revised deposit | Original tagged release | Revised tagged release |
|---|---:|---:|---:|---:|
| 30 | 72.9456 | 62.0579 | 0.17791 | 0.14075 |
| 31 | 20.9627 | 21.3602 | 0.11495 | 0.11101 |
| 32 | 8.0052 | 8.2184 | 0.17101 | 0.17005 |

All quantities are native volume units. The earlier lift leaves more paint on the tool. The following foot and clew pulls release slightly more bulk and slightly less tagged donor. No load or wipe intervenes. See [the native comparison receipt](comparison.json) for pickup and separate brush stores.

The base export and revision export have identical setup and 61 actions apiece. Only the points of action 30 differ. A cold reopen from the compressed revised journal and an independent render of the exported study match the finished RGB. The journal and study also reproduce the same 600 × 300 albedo and float surface height hashes. [Machine checks and region definitions](verification.json)

Of 180,000 finished pixels, 4,598 differ. The headland and western sky sample and the distant eastern sky sample match exactly. The near-sky strip beside the upper mast changes at 445 of 902 pixels, up to 33 levels in a channel, where the old flare showed. The original mast path is intact. Its center strip changes at 233 of 525 pixels, up to 6 levels. Within the hull band 11 pixels change by one level. Four forewater pixels change by one level. These are finished RGB comparisons.

## Reproduction

From the repository root with fresh output names:

```sh
d=paintings/last-tack/revision-30
gzip -dc paintings/last-tack/original.sqlite.gz > original.sqlite
python3 paint.py revise-stroke original.sqlite compare --at 30 --edit-file "$d/edit.json" --crop 282 66 157 172 --if-revision-id 47c7a918d9ff95a282107b1a84716956a5752901580ee9b304c66a6b5f679fc2 --full --progress
gzip -dc "$d/revised.sqlite.gz" > reopened.sqlite
printf '%s\n' '{"op":"observe","paint_summary":true}' '{"op":"quit"}' | python3 paint.py serve reopened.sqlite --context
gzip -dc "$d/study.json.gz" > revised-study.json
python3 paint.py render revised-study.json replay.png
python3 paint.py relief-replay capture reopened.sqlite passage --journal --after 29 --at 32 --crop 300 100 98 98 --every-ms 85
python3 paint.py relief-replay capture revised-study.json final-study --after 60 --at 61 --every-ms 10000
python3 paint.py relief-replay capture reopened.sqlite final-journal --journal --after 60 --at 61 --every-ms 10000
```

[Paired color and height panel](passage.png) · [Native fields and timing](passage/manifest.json)

The exact-head guard succeeded on the first edit. The public comparison receipt records absolute temporary paths and counts changed pixels only inside the requested crop (4,592 here). Comparing the two full PNGs separately located six additional pixels. The native receipt is retained as emitted; the links above point to the published images. The earlier baseline passage crop began at y=140, so this capture extends to y=100 to include the revised lift.

## Independent native relief check

An Apple Silicon run repeated the guarded edit and reproduced every published revision digest. Journal and exported-study capture matched byte for byte across 18 registered color and height samples for the edited stroke and two later landings. Its original diffuse replay differed from the Cloud painting at three of 180,000 pixels by one color level. [Sail relief replay](sail-relief.mp4)

These commands use the current renderer with the archived sail's original lighting profile and untagged PNG setting. The original film predates the change to sRGB transfer tags in the video encoder. [Archived renderer](https://github.com/HenryBranchAdams/bristle-paint/tree/a4a8e0e/integrations/fframes)

```sh
python3 paint.py relief-replay capture reopened.sqlite passage-25ms --journal \
  --after 29 --at 32 --crop 300 100 98 98 --every-ms 25
python3 paint.py relief-replay render passage-25ms sail-relief.mp4 --cpu --profile current-v1 \
  --long-edge 720 --fps 30 --speed .1 --hold 1.8 --tilt 12 --tilt-to 23 \
  --camera-azimuth 112 --light 232 26 --light-to 218 32 --move-last 1.65
python3 paint.py relief-replay still passage-25ms flat.png --cpu --flat --profile current-v1 --output-profile legacy-v1 \
  --long-edge 720 --tilt 23 --camera-azimuth 112 --light 218 32
```

The 5.07-second video uses the saved 50 µm pitch and contemporaneous physical height at each sample. The camera and light move during the final hold. Matching lit and flat stills verified the appearance change from relief. The video ran through the software renderer on this host.

At revision 32, the highest site in the crop was (332, 124). Its final surface was 481 µm above the datum, including 443 µm of saved ground and 38 µm of paint. Against the median of its eight adjacent cells, the surface rose by 463 µm and the ground alone by 458 µm. This registered comparison places the largest local peak in the prepared-ground geometry on this replay. [Measured native fields at the peak](relief-peaks.json)
