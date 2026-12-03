# Stroke palette

Each swatch isolates one way to use the flat. Read across each row. Choose a mark for the passage you are painting, then adapt its path, pressure and paint charge to your canvas.

![Six native swatches arranged in three rows. The top row shows a broad curve and a tapered lift. The middle row shows three pulls from one load and a split charge. The bottom row shows a scumble and a wet crossing with a second stroke carrying blue.](strokes.png)

| Row | Left | Right |
| --- | --- | --- |
| Top | **Broad curve.** A charged flat follows a bowed path with pressure held through the middle. `curve-*` | **Moving lift.** Keep traveling as pressure falls and the ferrule turns. `lift-*` |
| Middle | **One load, three pulls.** Repeat the gesture with the same brush and watch coverage break up as the charge runs down. `deplete-*` | **Split charge.** Load blue on the flat, then replace one side with ochre using a ferrule range. `split-*` |
| Bottom | **Scumble.** Skim a lightly charged flat over a set dark stripe so it shows through. `scumble-*` | **Wet pickup.** Pull red across fresh blue, then land again in a clean lane with the same brush. `carry-*` |

## Replay the sheet

From the repository root, use a fresh journal path. The `observe` response returns the PNG path in `image`.

```sh
mkdir -p work
python3 paint.py serve work/stroke-palette.sqlite --context --setup examples/kit.json < examples/strokes.jsonl
```

The [setup](kit.json) uses a 42 px oil flat. The [requests](strokes.jsonl) use native pixels and milliseconds. To try a mark on your own panel, adapt the requests in its ID group or ask your journal for `{"op":"capabilities","operation":"preview-stroke"}` and start with that card's example.
