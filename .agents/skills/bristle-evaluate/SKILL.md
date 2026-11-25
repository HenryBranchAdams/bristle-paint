---
name: bristle-evaluate
description: Compare a Bristle brush, engine, renderer, or painting-guidance change with a baseline.
---

# Evaluate a change

Name the change you expect to see and choose a comparison that can show it.

- For oil-brush feel or paint texture, run the dedicated `oil` review on both revisions in fresh directories. [Oil review command and baseline](../../../evaluation/OIL.md)
- For other engine or tool changes, replay the same gestures with the same setup and seed. [Evaluation runner](../../../evaluation/README.md)
- For a renderer change, use the same captured color, height, and camera view. [Visual comparisons](../../../evaluation/VISUAL.md)
- For painting guidance, compare independent attempts made with the same brief, tools, and budget. [Authoring pilot](../../../evaluation/authoring/README.md)

Inspect the paired results. Keep the images or measurements with their source revisions and explain what improved, what regressed, or why the comparison was inconclusive.
