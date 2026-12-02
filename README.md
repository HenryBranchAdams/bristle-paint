# Bristle Paint

Bristle Paint is a headless oil-brush engine for painting one stroke at a time. Individual bristles carry paint, pick up wet color and leave it on the surface or on the next stroke. A journal records each gesture so you can replay a mark or fork the painting just before it.

## Start with the oil flat

From the repository root, start a journal with the 3 mm oil flat on prepared cotton. Stroke previews, observations and ordinary PNG renders show raised brush marks and soft shadows on a subdued canvas weave. A study with its own lamp uses that light. You need Python 3 and a C++17 compiler. The native renderer builds on first use.

```sh
mkdir -p work
python3 paint.py serve work/my-oil.sqlite
```

Send one JSON request per line. Start with the opening reply's `discover` request, `{"op":"capabilities"}`. Under `implements`, find the mark you want to make and send the named brush or tool's `lookup`. Under `directory`, you can also choose an operation by purpose. For example, `{"op":"capabilities","operation":"load","brush":"flat"}` gives the flat's supported doses, units and a ready-to-send example. The same description is available offline with `python3 paint.py capabilities work/my-oil.sqlite --operation load --brush flat`.

Send `{"op":"capabilities","operation":"preview-stroke"}` for a trial scaled to this canvas. After trying the mark, send its returned `keep` request to save it. A direct `stroke` returns the native image by default. Open the path in its `image` field to judge the mark. Send `{"op":"quit"}` to close the session and run the same command to resume.

Before the first mark, run `python3 paint.py capabilities --configuration setup` to browse blank-kit settings. For a full study, use `--configuration study` and follow a field such as `--field open_seconds`. This example opens a 21 × 15 mm toned panel with a 3 mm broad flat and a 0.125 mm detail flat. The starter cotton has 20 native pixels per millimetre.

```sh
python3 paint.py serve work/small-panel.sqlite --setup '{"canvas":{"width":420,"height":300,"paper":"#384542"},"brushes":{"flat":60,"detail":2.5}}'
```

Send `{"op":"capabilities","operation":"stroke"}` for a cubic stroke you can reshape by moving four control points. Its pressure can change along the curve. The journal records the resulting timed brush poses.

To save this revision's native color and physical height, send `{"op":"capture-relief","output":"work/my-surface"}`. Render it with `python3 paint.py relief-replay still work/my-surface work/detail.png`. To watch the brush lay down oil, run `python3 paint.py relief-replay capture work/painting.sqlite work/replay --journal`, then `python3 paint.py relief-replay render work/replay work/painting.mp4`. Movies and relief stills open with fresh, unvarnished oil under soft Studio lighting. [Replay commands](integrations/fframes/README.md) · [Four paintings under moving light](paintings/studio-commissions/replay/README.md)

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
| Brush feel or oil texture | Run `python evaluation/evaluate.py oil work/oil-review` for the two filmed endings, cobalt pull and lemon rind. [Reading the comparison](evaluation/OIL.md) |
| A release regression | Use the [evaluation runner](evaluation/README.md) to list cases and compare runs. |
| Viewing a painting | Open the [browser viewer](integrations/web-viewer/README.md) or connect a [live journal](integrations/web-viewer/live/README.md). |

Use the ignored `work/` directory for local renders, comparisons and scratch journals. The tracked `outputs/` collection includes historical engine snapshots, replay inputs and evidence used by regression tests. [Historical experiment index](outputs/paint-physics/Roadmap.md) · [Regression command and source-image comparisons](docs/oil-flat.md#physics-and-evidence)
