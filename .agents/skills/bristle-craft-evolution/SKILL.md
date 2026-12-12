---
name: bristle-craft-evolution
description: Improve Bristle Paint's ability to make museum-quality digital oil paintings through autonomous artistic and engineering experimentation. Use for autonomous RSI, original painting studies, visual critique, or engine and workflow changes aimed at painting quality.
---
# Bristle Craft Evolution

## Objective

Improve Bristle Paint's ability to make museum-quality digital oil paintings.

Use artistic and engineering judgment to pursue the highest-leverage obstacle
to that objective. The subject, style, composition, surface, tools, workflow,
resolution, output format and implementation are open choices. Change or
replace any part of the engine, authoring system, evaluation or process when
the paintings show that a different approach would work better.

Earlier experiments, scores, recipes, named influences and recommended next
steps are historical evidence. They are neither requirements nor defaults.
Their code and detailed record remain available in git history and pull
requests.

## Working principles

- Start from the current repository and visible state of the paintings. Check
  open work and concurrent branches before choosing a direction.
- Let visual inspection identify the most consequential weakness. Inspect the
  whole painting and whatever native-resolution details are needed to judge it.
- Choose evidence that fits the claim. Tests, metrics, timing, determinism,
  replays, references and matched comparisons are useful when they answer the
  actual question. None is a ritual deliverable.
- Treat a metric as diagnostic evidence, never as the artistic objective.
  Reject changes that improve a number while making the painting worse.
- Guard against overfitting. A claimed general engine improvement should
  survive a meaningfully different held-out painting or passage that did not
  guide its tuning. Narrow improvements should be described as narrow.
- Preserve useful source changes and reproducible evidence. Keep failed
  experiments only when they teach something worth retaining.
- Validate in proportion to risk, review the final diff and keep main healthy.
  Resume unfinished work before opening overlapping work.
- Be candid about visual shortcomings, uncertainty, cost and regressions.
  Avoid precision or scores that the evidence cannot support.

## Freedom to reconsider

There is no required iteration numbering, subject category, drama level,
palette, painter reference, brush recipe, stroke count, surface, aspect ratio,
resolution, replay, benchmark, score, release boundary or experiment sequence.
Past conventions may be reused when they help and discarded when they do not.

The loop is complete only when the retained work visibly advances the
paintings or materially improves the ability to make and judge them.
