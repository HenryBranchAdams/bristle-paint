# Bristle Paint

Bristle Paint is a headless oil-brush engine for painting one stroke at a time. Individual bristles carry paint, pick up wet color and leave it on the surface or on the next stroke. A journal records each gesture so you can replay a mark or fork the painting just before it.

## Start with the oil flat

A new journal starts with a 3 mm oil flat on prepared cotton. Stroke previews, observations and ordinary PNG renders show raised brush marks and soft shadows on a subdued canvas weave. A saved lamp takes precedence. You need Python 3 and a C++17 compiler for the native renderer, which builds on first use.

**New painting.** Start with `python3 paint.py serve work/painting.sqlite` for the stock panel. To choose the panel dimensions, ground and brush widths before the first mark, inspect `python3 paint.py capabilities --configuration setup`. This example creates a 9:16 panel with a broad flat and a detail flat.

```sh
mkdir -p work
python3 paint.py serve work/painting.sqlite --setup '{"canvas":{"width":108,"height":192,"paper":"#394752"},"brushes":{"flat":25,"detail":5}}'
```

When the standard cotton panel and single oil flat suit the brief, create it with `python3 paint.py serve work/painting.sqlite`. Choose one creation command. For advanced material settings, use the [study configuration](Tool-capabilities.md#choose-a-panel-and-tools-before-painting).

**Resume.** Run `python3 paint.py serve work/painting.sqlite --context` on the saved file. Read the revision and digest in the opening context. Send `{"op":"observe"}` for the whole image and use the named implement’s `inventory` before the next mark.

Send one JSON object per line. Send the opening reply’s `discover` request. Check `saved_journal.canvas_px`, choose the implement for the mark, and follow its `lookup`. The same card is available offline, for example `python3 paint.py capabilities work/painting.sqlite --operation load --brush flat`.

For a trial stroke, send `{"op":"capabilities","operation":"preview-stroke"}`, then send its `single_example`. Inspect the result and send its `keep` object to accept it. For a direct curved stroke, request the `stroke` card and adapt its `path_example`.

### Deliver the requested finish

- **Native still.** Send `{"op":"observe"}` at the chosen head. Copy the full PNG at `image` to the delivery path.
- **Studio still or camera move over finished paint.** Send `{"op":"capture-relief","output":"work/my-surface"}`. In the shell, run `python3 paint.py relief-replay still work/my-surface work/painting.png` for the still. Use that same surface for a camera move.
- **Stroke-by-stroke movie.** Capture the painting history and render it in fresh-oil Studio light. [Camera and export options](integrations/fframes/README.md)

```sh
python3 paint.py relief-replay capture work/painting.sqlite work/replay --journal
python3 paint.py relief-replay render work/replay work/painting.mp4
```

Check the dimensions and framing of the delivered image or movie against the brief. For an editable handoff, send `{"op":"quit"}` and deliver the closed `work/painting.sqlite` with the revision and digest you inspected.

For examples of visible marks and the loads that made them, see the [swatch sheet](Swatch-sheet.md) and [oil flat operating guide](docs/oil-flat.md).

To use an optional Codex skill, mention it by name. Each skill points to the journal or guide for current commands and settings. [$bristle-paint](.agents/skills/bristle-paint/SKILL.md) · [$bristle-finish](.agents/skills/bristle-finish/SKILL.md) · [$bristle-replay](.agents/skills/bristle-replay/SKILL.md) · [$bristle-evaluate](.agents/skills/bristle-evaluate/SKILL.md)

## Render a saved stroke

To see a flat lay down blue, wipe, cross it with red and continue from the same load, render the bundled study.

```sh
mkdir -p work
python3 paint.py render studies/studio-oil.json work/oil-flat.png
```

![Blue and red oil strokes under the default light](evaluation/evidence/studio-oil/native-finish.png)

For a complete painting, follow a red ferry from the first dark channel to the last cut in the ice. The study includes the editable journal and a 40-second relief film. [First Crossing](paintings/first-crossing/README.md)

For a study of powdery wing scales, watch a porous sponge carry wet citron across a luna moth’s forewing. A low camera pass follows the twist in its tail. [Under the Porch Light](paintings/under-the-porch-light/README.md)

A close view of a 1910 locomotive follows the cast lettering on its red buffer beam and the iron coupling below it. See the three painted compositions, editable panel, and 57-second relief film. [The Buffer Beam](paintings/the-buffer-beam/README.md)

## Edit a stroke

Fork the journal at the revision before the mark you want to change. To try this with a saved wet crossing, follow the [worked fork example](docs/oil-flat.md#edit-a-stroke). To revise an earlier gesture and replay the later marks, use the [stroke revision workflow](Agent-guide.md#revise-a-gesture-from-feedback).

## Comparison with physical oil

Four artists started from blank journals and made 320 accepted strokes. Their finished paintings and recorded gestures show how detail flats handle a seed glint and a threaded needle, and why keeping wet coats in order matters on the heron’s neck and the rainy street. [Paintings, native journals and studio observations](paintings/studio-commissions/README.md)

One 2 mm³ charge makes three progressively drier pulls. The studio flat now shares the receiving film among lifting tips, and the saved journal can report how much paint remains after each pass. The third pull still leaves a dark patch as pressure falls. Four filmed oil strokes and the same swatch under opposite lights show where the model succeeds and where it misses. [Three pulls, still and measurements](paintings/one-brushload/README.md) · [Lemon painted from bare ground](paintings/lemon-in-blue/README.md)

## Physics and evidence

For an issue-driven repository change, follow the [contribution and review route](CONTRIBUTING.md).

| If you are working on… | Start here |
| --- | --- |
| The CLI or brush simulation | [paint.py](paint.py) loads the active [engine](engine/). [studies](studies/) contains replayable inputs. |
| Brush feel or oil texture | Run `python3 evaluation/evaluate.py oil work/oil-review` for the two filmed endings, cobalt pull and lemon rind. [Reading the comparison](evaluation/OIL.md) |
| A release regression | Use the [evaluation runner](evaluation/README.md) to list cases and compare runs. |
| Viewing a painting | Open the [browser viewer](integrations/web-viewer/README.md) or connect a [live journal](integrations/web-viewer/live/README.md). |

Use the ignored `work/` directory for local renders, comparisons and scratch journals. The tracked `outputs/` collection includes historical engine snapshots, replay inputs and evidence used by regression tests. [Historical experiment index](outputs/paint-physics/Roadmap.md) · [Regression command and source-image comparisons](docs/oil-flat.md#physics-and-evidence)
