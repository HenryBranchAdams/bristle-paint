---
name: bristle-evaluate
description: Evaluate a proposed Bristle Paint engine, tool, renderer, or agent-guidance change against a matched baseline. Use for regressions, benchmark comparisons, art-quality experiments, and evidence for adopting a change. Choose fixed-journal, fixed-surface, or fresh-authoring trials as appropriate; do not launch a research campaign for an ordinary painting task.
---

# Evaluate a Bristle change

Run commands from the repository root. Start with one reproducible problem, a proposed change, and a decision the comparison should resolve. Use a fresh output directory and preserve the baseline.

## Choose the comparison

| Question | Hold fixed | Read before running |
| --- | --- | --- |
| Did the engine or tool physics improve? | Saved actions, seed, support, dimensions, loads, crops, and observation settings; vary the engine/tool change | [Evaluation runner](../../../evaluation/README.md), [native cases](../../../evaluation/native.md) |
| Did the surface presentation improve? | The same native color/height bytes and registered views; vary the intended renderer or presentation setting | [Visual review](../../../evaluation/VISUAL.md), [output fidelity](../../../outputs/paint-physics/Output-fidelity.md) |
| Did instructions help an artist? | Brief, allowed inputs, kit, model configuration, and budget; use fresh artist contexts and vary the intended guidance | [Authoring pilot](../../../evaluation/authoring/README.md) |

Use fixed actions to isolate engine behavior. Use newly authored work to assess how guidance changes decisions. If a tool change also changes the available artist actions, declare that broader experiment separately.

## Declare a bounded trial

- Record baseline/candidate commits, participating source and binary identities, chosen cases or briefs, seeds, budgets, repetitions, and comparison views before running.
- State the success criterion, protected behavior, and stopping condition. Choose the smallest relevant registered case or tier, then broaden only for a concrete remaining risk or required gate.
- Keep experimental physics options explicit. Reuse the same harness and workload when comparing historical builds. Record unavailable capabilities, errors, and host/build limitations.

Discover the available runner cases:

```sh
python3 evaluation/evaluate.py list
```

For an engine comparison, run `python3 evaluation/evaluate.py run OUTPUT CASE_OR_TIER` separately in the baseline and candidate checkouts. Then use `python3 evaluation/evaluate.py compare BASELINE_OUTPUT CANDIDATE_OUTPUT COMPARISON_OUTPUT` with absolute receipt paths. Follow the selected lane's prerequisites and validation commands.

## Preserve the evidence

For fresh-authoring trials, give artists only the declared staged inputs and their own outputs. Keep other attempts and coordinator evidence outside their contexts. Preserve every assigned attempt, including errors, incomplete runs, and rejected outcomes. Use the pilot's declared limits as experimental controls, not universal painting limits.

Give blinded readers only their review packet and brief. Keep reveal mappings and intended conclusions private until ballots are returned. Label model and human judgments accurately, retain ties and disagreements, and report the complete denominator. Keep holdout work out of tuning.

Inspect actual paired full views and native details. A workflow pass establishes that the declared checks completed; it does not establish better art. Use numerical measurements to explain material behavior and visual observations to assess the brief.

## Decide and stop

Report adopt, reject, or inconclusive with the observed tradeoff, tested scope, retained receipt/artifact paths, and remaining uncertainty. Update durable guidance only to the extent supported by the evidence.

Respect the [closed guidance-trial status](../../../evaluation/authoring/README.md): keep the existing early junction check and ordinary finish workflow. Reopen that line only for a reproducible defect in a real painting and a specific change worth comparing. Do not turn provisional model-review results into a universal quality claim or keep iterating without a decision.
