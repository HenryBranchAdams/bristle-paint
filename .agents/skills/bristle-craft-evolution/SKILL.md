---
name: bristle-craft-evolution
description: Paint and revise a Bristle oil journal, try brushwork or test an improvement to the simulator.
---

# Bristle Paint

What should someone see across the room? What will they find up close?
Make a small color study, look at it at thumbnail size and change what
isn’t working. Invent your marks. For people, use [Bristle Figure](../bristle-figure/SKILL.md)
from the first study through the final paint check.

Start with the [Python panel](../../../README.md#make-a-mark).
`python3 -m examples.paintbox` shows what survives the trip from one
stroke to the next. In [that example](../../../examples/paintbox.py),
try a different head, pressure or loading.

- Leave out `color` on the next stroke to carry paint. Call `p.wipe("tip")`
  for a clean brush. A pair of colors loads opposite sides of a brush.
- Vary pressure and turn along a flat. Try a knife for a plane, a wiped
  mop for a soft edge or a glaze to tint without leveling the ridges.
- Use `with p.fork() as study:` to try a passage or `study.dry()` on a
  temporary copy. Render before leaving. Give the fork a path to keep it.
  `p.dry()` sets the panel and leaves paint on the tools.
- Turn the light on a print with `p.render("side.png", light_turn=120)`.
  Note `p.revision` before and after a promising gesture for
  [the film](../bristle-replay/SKILL.md).

Keep the journal and engine revision. When testing the simulator, change
one thing on the same gestures and check a second painting. Use measured
oil references to judge physical accuracy.
