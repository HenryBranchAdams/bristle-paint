# Bristle Paint

Bristle Paint is a headless oil-brush engine for painting one stroke at a time. Individual bristles carry paint, pick up wet color and leave it on the surface or on the next stroke. A journal records each gesture so you can replay a mark or fork the painting just before it.

## Start with the oil flat

From the repository root, start a journal with the 3 mm flat on prepared cotton. You need Python 3 and a C++17 compiler. The native renderer builds on first use.

```sh
mkdir -p work
python3 paint.py serve work/my-oil.sqlite
```

Send one JSON action per line. Send `{"op":"quit"}` to close the session. To save the current color and physical relief for relighting, send `{"op":"capture-relief","output":"work/my-surface"}`. To resume, run `python3 paint.py serve work/my-oil.sqlite`. Use `python3 paint.py capabilities work/my-oil.sqlite` to see the tools saved with that painting.

For an original painting, start with the [agent guide](Agent-guide.md#paint-from-imagination). It covers the block-in, tool choices and how to judge a change. The [swatch sheet](Swatch-sheet.md) shows the marks each tool makes. For loading, wiping, wet pickup and optional ground settings, see the [oil flat operating guide](docs/oil-flat.md).

Use the [tool capability map](Tool-capabilities.md) to choose a brush, knife or pad, and the [finish workflow](Finish-a-painting.md) to assess the whole painting and a native detail. For a reference-led study, use the [oil reference atlas](Oil-reference-atlas.md).

## Render a saved stroke

To see a flat lay down blue, wipe, cross it with red and continue from the same load, render the bundled study.

```sh
mkdir -p work
python3 paint.py render studies/studio-oil.json work/oil-flat.png
```

![A flat lays down blue, wipes, then crosses it with red](outputs/paint-physics/evidence/studio-oil/flat.png)

## Edit a stroke

Fork the journal at the revision before the mark you want to change. To try this with a saved wet crossing, follow the [worked fork example](docs/oil-flat.md#edit-a-stroke). To revise an earlier gesture and replay the later marks, use the [stroke revision workflow](Agent-guide.md#revise-a-gesture-from-feedback).

## Comparison with physical oil

The studio flat prints some of its wet tip as the bristles lift. A vertical dab and four filmed flicks show what this changes. Two filmed endings still need less paint, and the loaded brush leaves overly regular grooves. An original lemon painted from bare ground tests how these marks work together. [Filmed comparisons, painting and measurements](paintings/lemon-in-blue/README.md)

## Physics and evidence

| If you are working on… | Start here |
| --- | --- |
| The CLI or brush simulation | [paint.py](paint.py) loads the active [engine](engine/). [studies](studies/) contains replayable inputs. |
| A regression or visual change | Use the [evaluation runner](evaluation/README.md) to list cases and compare runs. [bench](bench/) contains the individual experiments. |
| Viewing a painting | Open the [browser viewer](integrations/web-viewer/README.md) or connect a [live journal](integrations/web-viewer/live/README.md). |
| Resuming an engineering thread | The [roadmap](outputs/paint-physics/Roadmap.md#next-refinement-work) links each issue to its evidence and next decision. The [painting guidance trial results](evaluation/authoring/Quality-trials.md) record which changes were adopted and why the trials stopped. |

Use the ignored `work/` directory for local renders, comparisons and scratch journals. The tracked `outputs/` collection includes historical engine snapshots, replay inputs and evidence used by regression tests. For the regression command and source-image comparisons, see the [physics and evidence guide](docs/oil-flat.md#physics-and-evidence).
