# Salt on the Tide Gate

![Finished paintings and corresponding raking-light details with the cylinder, card and sponge](matched-passage.png)

Paint cool water below a warmer bank, then drag the pale marks that run between the future posts. Let the underlayer set for 55 seconds in the study's clock. Charge the cylinder once with the warm gray `#d2c7b1` and roll straight across the bank at pressure .57, starting and ending off the panel. Paint the dark posts and their warm lit edges afterwards. [Complete painting and gestures](study.json)

With the same warm gray paint supply, the cylinder left a broken veil that continued past the second post. The card concentrated the paint in the left third and the sponge left a heavier patch near entry. The cylinder left some vertical changes in density visible at native scale. The center shows more of the earlier warm marks through the thin veil. [Intermediate relief view](rolling-relief.png) · [2.30-second roll](rolling.mp4)

## Compare the passage

Revision 23 loads each implement with 211.2 native-volume units of tagged oil. Revision 24 follows the same centerline and pressure through the same underpainting. Revision 25 wipes the implement. Measure the crop `[34,126,410,76]` immediately after the pass. The three sections cover 137, 137 and 136 pixels of width.

| Implement | Fresh paint left on canvas | Fresh paint by crop third, left to right |
| --- | ---: | --- |
| Cylinder | 144.541 | 16.356 / 33.863 / 69.172 |
| Card | 211.200 | 126.522 / 58.134 / <0.001 |
| Sponge | 211.074 | 90.867 / 7.282 / 0.977 |

The fresh-oil ledger excludes the set underpainting. The card and sponge picked up and reprinted some of the fresh dose, so their gross deposition can exceed their initial charge. The cylinder used 68.4% of its charge on the canvas, then its wipe sent 66.659 units to disposal. The horizontal no-slip model uses a linear compliance window. Its settings describe this digital mark and carry no physical calibration. [Native field hashes and transfer ledger](evidence.json)

## Replay from the journal

Run these commands from the repository root with fresh output paths. The CPU still and clip show the rolling pass before the posts are painted. The original capture recorded 19 distinct color and height samples at the panel's 100 µm pixel pitch.

```sh
mkdir -p work
python3 paint.py serve work/tide-gate.sqlite --study paintings/salt-on-the-tide-gate/study.json --context </dev/null
python3 paint.py render paintings/salt-on-the-tide-gate/study.json work/tide-gate.png
python3 paint.py relief-replay capture work/tide-gate.sqlite work/tide-gate-capture --journal \
  --after 23 --at 24 --every-ms 90
python3 paint.py relief-replay still work/tide-gate-capture work/tide-gate-relief.png \
  --cpu --long-edge 720 --tilt 8 --light 315 24
python3 paint.py relief-replay render work/tide-gate-capture work/tide-gate-roll.mp4 \
  --cpu --long-edge 720 --fps 30 --speed 1 --hold .7 --tilt 8 --light 315 24 --profile current-v1
```

The study already defines the matching card (`blade`) and sponge. To replay either comparison, change the `tool` at revisions 23–25 to `blade` or `sponge` in a copy of the study. Render the full painting. In the finished journal, request the raking crop with `{"op":"observe","crop":[34,126,410,76],"light":{"azimuth_deg":315,"elevation_deg":24,"ambient":0.35}}`. [Brayer settings and motion](../../Tool-capabilities.md#roll-a-broad-oil-film-with-a-brayer) · [FFrames setup](../../integrations/fframes/README.md)

The original commands, phase coupon, and measurements are recorded in the [standalone brayer experiment](https://github.com/HenryBranchAdams/bristle-paint/blob/f5d4e2af7bbaae7ae5a6882667e4b2c51a0b8269/outputs/paint-physics/Brayer.md).
