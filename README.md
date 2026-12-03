# Bristle Paint

Bristle Paint is a headless oil-paint simulator. Brushes and other implements hold, transfer, and pick up paint on a canvas. A SQLite journal records the accepted actions.

Requires Python 3.10+ and a C++17 compiler. The native kernel builds on first use.

## Start a painting

Choose the canvas and kit for the brief. To inspect canvas settings, brush profiles, and other implements before opening a journal, run:

```sh
python3 paint.py capabilities --configuration setup
```

To open a blank journal with the stock panel and flat brush:

```sh
mkdir -p work
python3 paint.py serve work/painting.sqlite --context
```

For a custom setup, add `--setup KIT.json` when creating the journal. The setup reply describes the fields and includes a runnable syntax example.

To resume a saved painting, run `python3 paint.py serve JOURNAL --context`. Send one JSON object per line. The opening reply includes a `discover` request for the journal’s tools, operation schemas, and request examples. Close the journal with `{"op":"quit"}`.

## Check a passage

`observe` returns a PNG path in `image`. Request the whole canvas or a crop in native pixels.

```sh
python3 paint.py capabilities work/painting.sqlite --operation observe
```

Send the returned `example` and `color_example` to view the same crop under the journal’s light and with shading and cast shadows suppressed. Use `preview-stroke` to compare candidate marks on the same paint, and commit the chosen one with its returned `keep` request.

`python3 paint.py --help` lists the offline commands. Add `--help` to a command for its arguments.

## Paint a continuous stroke

Send `{"op":"capabilities","operation":"stroke"}` and adapt its `path_example`. `path.smooth` passes through the supplied waypoints. A polyline preserves corners. Pressure knots set contact along the path. Optional `timing` knots map travel fractions to elapsed time fractions. Both profiles use fractions from 0 to 1.

Use the [FFrames adapter](integrations/fframes/README.md) for a relief still or movie.
