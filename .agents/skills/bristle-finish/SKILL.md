---
name: bristle-finish
description: Inspect, critique, finish, or repair an existing Bristle Paint painting. Use when a form reads poorly, a passage feels flat or overworked, a stroke needs revision, or alternatives need comparison. Diagnose from actual images, preview or fork a focused correction, and choose a deliverable head. Use bristle-paint for a new painting.
---

# Finish a Bristle painting

Run commands from the repository root. Follow [Finish a painting](../../../Finish-a-painting.md); consult its diagnosis table for the defect actually visible. Let the brief and the painting determine the treatment.

## Inspect before deciding

1. Read `python3 paint.py capabilities JOURNAL` and `python3 paint.py context JOURNAL`. Record the verified source revision and digest. Open a live session with `python3 paint.py serve JOURNAL --context`.
2. Render and **open** a thumbnail, the full image, and a selected crop at native size using `observe`. Choose coordinates from this painting. Inspect the same crop under standard and raking light when surface body matters; use unlit/native color to distinguish a paint defect from lighting or reduction.
3. Name the most consequential visible problem, the intended improvement, and a nearby passage to preserve. If the current painting already serves the brief, record why and deliver it. A critique-only request ends with the assessment and proposed correction.

## Compare one decision

- For a trial mark on the current surface, follow [preview-stroke](../../../Agent-guide.md#preview-a-stroke-on-the-current-paint). Compare up to four named variants from the **same saved head**, with matched crop and light and a `guard_crop` when useful. Inspect `comparison_image` and the individual native views. A preview leaves the live journal and retained charge unchanged.
- To keep a preview, send the chosen load/wipe/stroke actions as normal edits with unique request IDs and current revision guards. Read each response; subsequent guards must follow the new head. The preview itself is not a committed correction.
- For a sequence or an uncertain direction, preserve the source and use `python3 paint.py fork JOURNAL REVISION CANDIDATE.sqlite`. Reopen the candidate and verify its starting head before painting.
- For an earlier gesture, use [revise-stroke](../../../Agent-guide.md#revise-a-gesture-from-feedback) or [revise-strokes](../../../Agent-guide.md#revise-several-strokes-as-one-passage). Inspect both the immediate edit and the finished replay: altered wet paint and retained load can change later marks.

Open before and after at identical crop, scale, lighting, and sampling. Judge the whole painting alongside the target and protected native crops. Use measurements and guards to explain a material change; they do not decide whether the painting improved. Keep the original when the tradeoff is worse. For a close call, ask a fresh reader to compare unlabeled views with the brief, without the intended answer.

## Stop and record

Keep the head that best delivers the brief at thumbnail, full view, and selected native detail. Continue only for a consequential defect with a specific worthwhile correction. Do not require extra polishing, a stroke quota, or a target amount of relief.

Retain the original, candidates, and the [finish record](../../../Finish-a-painting.md#finish-record): intent, selected revision/digest, images actually opened, target/protected crops, correction attempted (or why none), matched comparison, and keep/reject decision. Report an unresolved defect honestly when further attempts do not improve it.

The [native-finish trial](../../../evaluation/authoring/quality-evidence/native-finish/Results.md) supports retaining the ordinary finish workflow; it does not establish an additional mandatory polishing pass or consistently strong native-size quality.
