# Bristle Paint

Bristle Paint is a headless oil-paint simulator. Brushes and other implements hold, transfer, and pick up paint on a canvas. A SQLite journal records the accepted actions.

Requires Python 3.10+ and a C++17 compiler. The native kernel builds on first use.

## Start a painting

Use the brief to decide what should read at the intended viewing size and where tool marks or paint relief should be visible. Choose the canvas, ground color, and implement sizes for those effects.

```sh
python3 paint.py capabilities --configuration setup
```

The setup reply lists the available fields and a runnable syntax example. Put your choices in `KIT.json` or pass a JSON object to `--setup`.

```sh
mkdir -p work
python3 paint.py serve work/painting.sqlite --setup KIT.json --context
```

The stock blank panel and flat brush are the fallback when creating a journal with the bare `serve` command.

To resume a saved painting, run `python3 paint.py serve JOURNAL --context`. Send one JSON object per line. The opening reply includes a `discover` request for the journal’s tools, operation schemas, and request examples. Close the journal with `{"op":"quit"}`.

## Check a passage

Try a representative mark or short passage before repeating its handling across the painting. `observe` returns a PNG path in `image`. Check the whole image at viewing size and use a native-pixel crop to see the edge, coverage, or texture of the mark.

```sh
python3 paint.py capabilities work/painting.sqlite --operation observe
```

Send the returned `example` and `color_example` to view the same crop under the journal’s light and with shading and cast shadows suppressed. If a band or ridge draws attention away from the intended form, compare the views to decide whether to adjust the paint, gesture, or light. Use `preview-stroke` to compare candidate marks on the same paint, and commit the chosen one with its returned `keep` request.

`python3 paint.py --help` lists the offline commands. Add `--help` to a command for its arguments.

## Paint a continuous stroke

Send `{"op":"capabilities","operation":"stroke"}` and adapt its `path_example`. Place `path.smooth` waypoints along the form from landing to lift. Use pressure knots to build and release contact through the pull. Optional `timing` knots allocate elapsed time along the same path. Both profiles use fractions from 0 to 1. Use a polyline for a deliberate corner.

For a soft join, have the brush pass through both wet colors at a shallow angle. Compare a retained charge and a wiped brush with `preview-stroke`. Inspect the crop for carried color at the edge, then send the chosen trial’s `keep` request.

Use the [FFrames adapter](integrations/fframes/README.md) for a relief still or movie.
