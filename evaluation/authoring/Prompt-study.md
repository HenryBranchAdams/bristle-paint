# What one sentence changes

The same author painted two oil studies from imagination with the same 300 × 480 toned prepared canvas, engine, tool kit and presentation light. The source brief was identical. One version added a sentence about what should lead the picture.

> Paint an original oil from imagination of a just-extinguished candle in a shallow brass saucer on a dark wooden table. Include thin smoke and a spent match. Choose the arrangement and handling.

The added sentence was “Make the smoke the first thing the viewer sees, with the candle nearly lost in the dark.”

![A warm candle study and a smoke-led study made from the same brief with one sentence added](imagination-evidence/same-scene.png)

In *Still Warm*, the larger candle and saucer occupy the lit part of the table. I gave the wax an opaque side and used broken highlights along the turned brass. Thin smoke runs into the dark above. In *The Last Curl*, I moved the smaller candle into the lower shadow and let the smoke occupy the upper field. Broader gray-blue strokes establish the curl. Selected edges fade into the background, and two pad lifts interrupted the brightest streaks. Some directional brush tracks remain visible in the smoke at native size. [Details in both lights](imagination-evidence/native-details.png) · [Last smoke correction under matched light](imagination-evidence/smoke-lift.png)

The extra sentence changed the layout, where the highest-value shapes sit and what kind of paint each area needed. As a descriptive brightness check in the standard render, the middle row of the brightest 2% of pixels moved from row 260 to row 220 on the same 480-pixel-high canvas. The two studies used 63 and 64 individually chosen native strokes. Two separate clean pad contacts removed 12.38 native volume units in the last smoke correction. I kept that version after comparing a fork with more light paint along the curl. [Exact gestures, starting hashes and replay receipt](imagination-evidence/receipt.json)

The change in focus illustrates what one actionable sentence can steer in a painting. The author knew both assignments, so estimating how strongly a prompt affects independent agents calls for repeated fresh runs. For that comparison, keep this authoring guidance, tools, preview and budget fixed, and vary one pictorial direction at a time. At thumbnail size, have readers identify what their eye reaches first. At native size, check whether the marks support that read. A separate comparison can hold the prompt fixed and vary the guidance.

## Replay the two paintings

Regenerate the shared blank and attach either retained action list. The delivered images and both journal heads reproduced on the authoring host.

```sh
python3 evaluation/authoring/imagination_prompt.py work/candle-prompt
python3 - <<'PY'
import json
from pathlib import Path

folder = Path("work/candle-prompt")
evidence = Path("evaluation/authoring/imagination-evidence")
blank = json.loads((folder / "blank.json").read_bytes())
for arm in ("base", "directed"):
    actions = json.loads((evidence / f"{arm}-actions.json").read_bytes())
    (folder / f"{arm}.json").write_text(json.dumps(dict(blank, actions=actions)))
PY
python3 paint.py render work/candle-prompt/base.json work/candle-prompt/still-warm.png
python3 paint.py render work/candle-prompt/directed.json work/candle-prompt/last-curl.png
```
