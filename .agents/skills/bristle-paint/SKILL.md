---
name: bristle-paint
description: Create or continue a native Bristle Paint oil painting from a brief, including original work and explicitly requested reference studies. Use for composition, block-in, tool setup, and stroke-by-stroke authoring. Route critique or repair of an existing painting to bristle-finish and video or relief presentation to bristle-replay.
---

# Paint with Bristle

Run commands from the repository root. Use the [agent guide](../../../Agent-guide.md) for the native workflow and the [tool capability map](../../../Tool-capabilities.md) for supported contacts. Keep artistic choices responsive to the brief; use the guides as operating knowledge, not a fixed composition or style.

## Establish the painting

- State the intended read and honor the requested subject, proportions, format, and source restrictions. Start original work from imagination on a blank native canvas. Consult artwork or photographs for a reference-led study when requested. Author the painted image through Bristle's native operations; preserve its journal.
- Record the checkout revision, journal path, canvas settings, and seed when present. For an existing painting, read its saved capabilities and verified head before editing. Preserve its original journal when trying a competing direction.
- Choose the support, dimensions, brush sizes, and additional tools before creating a journal; setup is fixed at creation. `--oil-fast` supplies one general-purpose flat. For a different kit, follow [fresh-study configuration](../../../Tool-capabilities.md#configure-alternatives-on-a-fresh-study) and use an empty actions list for a blank painting.
- For a custom kit, check the current [study validator](../../../engine/engine.py) (search `brush width in pixels`) before choosing nominal widths. Its bounds depend on `canvas.pixels_per_unit`. Make fine marks through supported contact, angle, pressure, and partial charge, then inspect a scratch pull.

For a fresh painting using the default kit:

```sh
python3 paint.py capabilities
python3 paint.py serve work/painting.sqlite --oil-fast --context
```

Use a fresh path. To continue a saved painting, use `python3 paint.py serve JOURNAL --context`. Keep one live process per journal so paint, wetness, and tool charge carry between decisions. Read `context` and `inventory` when resuming. Use unique request IDs and current `if_revision` / `if_revision_id` guards for mutations.

## Paint and look

1. Choose the large shapes and value masses that carry the brief. If the arrangement is open, consider two distinct compositions and choose one. Give backgrounds a light, depth, and edge-support role before placing texture.
2. Place consequential marks for a plane, edge, light, or material change. Inspect a mark before repeating its treatment. Form-aware procedural paths and small families of marks are welcome once their behavior is visible. Decide deliberately when to retain charge, wipe, top up, or reload.
3. Open the actual rendered block-in before detail. Follow the [early junction check](../../../Agent-guide.md#finish-from-visual-evidence): inspect the whole and a native crop of a meaningful contact or overlap; record its revision, plausible wrong reading, distinguishing cue, and a nearby passage to preserve. If the cue is weak, make one focused pass of at most six painting strokes. Open the same views at matched scale and light immediately after that pass, before any accents or texture; do not defer this check to the final head. If clear, record the visible reason and leave it alone. The six-stroke bound applies to this check.
4. Use [native swatches](../../../Swatch-sheet.md) or a small scratch study when the intended contact is uncertain. Check native and raking views when paint body matters. Read capabilities before relying on an unfamiliar tool or experimental option.
5. Use [bristle-finish](../bristle-finish/SKILL.md) to choose the last worthwhile correction from the whole painting. Preserve successful passages and rejected alternatives.

## Complete

Deliver an inspected full painting, its native journal, and the brief [finish record](../../../Finish-a-painting.md#finish-record) identifying the chosen revision/digest, viewed images, and any keep/reject decision. State material limitations visible in the result. Use [bristle-replay](../bristle-replay/SKILL.md) when a replay or lit relief presentation is requested. A convincing thumbnail alone is not evidence of a convincing native detail.
