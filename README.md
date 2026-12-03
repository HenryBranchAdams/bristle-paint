# Bristle Paint

Bristle Paint is a headless oil-paint simulator. Brushes and other implements hold, transfer, and pick up paint on a canvas. A SQLite journal records the accepted actions.

Requires Python 3.10+ and a C++17 compiler. The native kernel builds on first use.

```sh
mkdir -p work
python3 paint.py serve work/painting.sqlite --context
```

`serve` opens an existing journal or creates a blank panel. To inspect creation settings, run `python3 paint.py capabilities --configuration setup`. Pass a JSON object or file to `serve --setup` when creating a journal.

Send one JSON object per line. The opening reply includes a `discover` request. Send that request to inspect the journal’s tools, operation schemas, and request examples.

- Ask for `{"op":"capabilities","operation":"stroke"}` for a single mark. Use the card's `example` for timed poses or its `path_example` for a curve. Give each new edit a distinct `id`.
- Ask for `{"op":"capabilities","operation":"preview-stroke"}` and adapt the card's `single_example` to try a mark on the current paint. Inspect the trial's `image` and send its `keep` request to commit it.
- `{"op":"observe"}` writes a PNG and returns its path in `image`.
- `{"op":"quit"}` closes the journal.

The [stroke palette](examples/README.md) pairs six native swatches with their exact setup and requests. For an original painting, choose the composition from the brief and use your own journal to judge how the marks work together.

`python3 paint.py --help` lists the offline commands. Add `--help` to a command for its arguments.

Use the [FFrames adapter](integrations/fframes/README.md) for a relief still or movie.
