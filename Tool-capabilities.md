# Bristle Paint tool capabilities

```sh
python3 paint.py capabilities
python3 paint.py capabilities painting.sqlite
python3 paint.py capabilities painting.sqlite --operation stroke
```

These commands return JSON. In an open `serve` session, send `{"op":"capabilities"}` for the same map with an `ok` field. The read uses saved setup only and skips replay and rendering. `saved_journal` lists the actual brush and tool names, nominal sizes in material pixels, saved profiles and journal engine identity. A null brush profile means the ordinary width-only flat. Use `context` for the verified head and `inventory` for retained paint. `fresh_study` lists current release options and points to their validators.

Ask for an operation by name with `{"op":"capabilities","operation":"stroke"}`. Pose coordinates and examples use the journal's native pixels. A `preview-stroke` reply includes a `keep` request for each candidate. Send the chosen object verbatim to save its loads, wipes and stroke together. Another edit to the painting makes an unused choice stale. A retry of a saved choice returns its original revision. The local choice receipts live beside the previews and survive closing and reopening the journal.

Open the [native swatch sheet](Swatch-sheet.md) for paired standard and raking views with exact actions you can replay.

## Choose the contact by the mark

Start with the job and the area you want to affect. A narrow accent needs a different footprint from a lift across a broad veil. Size tools for the painting when you set up a fresh study. On a saved wet passage, try a small fork before applying a new contact across the whole area. Compare the edge and relief as well as the color.

| Intent | First choice and when to switch |
| --- | --- |
| Lay in a mass or turn a form | Start with the ordinary flat. For a horizontal pull, angle near 90° to present the broad face. Rotate toward the narrow edge and use signed lean for a localized, tapered accent. Positive lean bears near ferrule-range 1. For stronger grouped tracks try `firm-sparse-v1`. For wider contact at moderate pressure with fewer high ridges try `compliant-dense-v1`. Compare with matched paint supplies because capacity changes. [Profile comparisons](outputs/paint-physics/Brush-profiles.md) |
| Place a plane, scrape a ridge or coat relief | Load an ordinary knife and pull with lean near zero for a plane. Clean it and increase absolute lean to scrape fresh paint. For a broken highlight skim with the edge. Choose a knife with `profile: "card"` for a fuller band over set relief, or `"compliant_edge"` for a thinner, more even film. Check the displaced lip as well as the cleared track. [Knife gestures](outputs/paint-physics/Painting-knife.md) · [Blade comparisons](outputs/paint-physics/Blade-profiles.md) |
| Lift a veil or break up a silhouette | Touch with a clean pad to blot, or drag to thin a veil. A pad with `pickup_allocation: "proportional"` spreads remaining pickup capacity across its contact. For irregular dabs or stronger receiving prints choose a seeded sponge and vary its angle and pressure. Inspect retained charge before repeating either pass. [Pad gestures](outputs/paint-physics/Canvas-wiping-pad.md) · [Sponge comparison](outputs/paint-physics/Porous-sponge.md) |
| Scumble or leave broken coverage | On dry relief or set paint, give the flat a small charge, wipe most of it and skim lightly. Check a native crop with `paint_summary` to tell whether the underlying value reads through thin paint or exposed gaps. Try a different angle or charged edge on a scratch pull before covering a large area. [Light scumble recipe](evaluation/wet-recipes/README.md) |
| Join wet masses or carry color | Make a short oblique drag along a fresh join with a wiped flat. For a deliberate print, pick up with a clean sponge, lift to zero pressure and dab separately at a receiver. Look at the first two prints before loading again. [Wet drag and two-print recipes](evaluation/wet-recipes/README.md) |
| Inspect and revise a passage | Use `observe` with `view_divisor` for the composition, then inspect a native `crop` and `inventory`. Try a mark with `preview-stroke`, inspect paint with `measure`, or follow a donor with `carry`. Use `context --action REV` to locate an earlier gesture. Compare a fork with `revise-stroke`, or use `revise-strokes` to replay related edits together and check protected crops in the finish. For a knife, pad or sponge use explicit points or `resample`. [Live preview](Agent-guide.md#preview-a-stroke-on-the-current-paint) · [One revision](Agent-guide.md#revise-a-gesture-from-feedback) · [Several revisions](Agent-guide.md#revise-several-strokes-as-one-passage) |

For a fine brush mark beside a wet edge, `pressure_displacement: false` skips the pressure-driven spread for that action. Compare it with the configured contact using `preview-stroke` before committing. [Fine contact in two paintings](evaluation/authoring/Quality-trials.md#keep-the-fine-mark-within-the-edge)

To compare different paint loads or pressure profiles on the same saved canvas, pass named `variants` to `preview-stroke`. The comparison uses aligned native crops with optional overlays for changed pixels. [Preview request and outputs](Agent-guide.md#preview-a-stroke-on-the-current-paint)

On a physically scaled canvas, set `volume_mm3` on a brush load to dispense a known volume. Read `inventory.total.volume_mm3` for the paint left on the brush and `observe` with `paint_summary: true` for the volume on the canvas or in a crop. [One load and three pulls](paintings/one-brushload/README.md)

## Charge one edge and make a trial pull

Start a fresh journal with `python3 paint.py serve painting.sqlite --oil-fast --context` and send these lines. Timed poses are `[ms,x,y,pressure,angle_degrees,optional_lean]`. Pressure is 0–1, lean is −1 to 1, and the first pose starts at zero. Use a fresh head for these revision guards.

```jsonl
{"op":"load","id":"edge-load","if_revision":0,"brush":"flat","color":"#cb945f","amount":0.5,"tip_fraction":1,"range":[0,0.5]}
{"op":"wipe","id":"edge-wipe","if_revision":1,"brush":"flat","fraction":0.35,"range":[0,0.25]}
{"op":"stroke","id":"edge-trial","if_revision":2,"brush":"flat","points":[[0,70,100,0,75,-0.4],[45,80,100,0.35,75,-0.4],[215,150,102,0.32,75,-0.4],[260,164,104,0,75,-0.4]],"preview":false}
{"op":"inventory","brush":"flat","bins":8}
{"op":"observe","crop":[45,55,155,90],"paint_summary":true}
```

`load` defaults to replacement within the specified range, with any feathering at its edges. Paint outside the charged area stays on the brush. Use `mode: "topup"` to add paint within remaining capacity. Brush ranges follow the ferrule as it turns. A fractional `wipe` sends retained paint to disposal. Lifting from the canvas uses a `stroke`. A named knife or sponge accepts a simple color load. A pad acquires paint from the canvas. Wet tools accept whole-store fractional wipes and a single retained mixture per tool. Ferrule ranges and tip/coat controls are brush-specific, as are per-bristle traces.

## Choose a panel and tools before painting

Save the example below as `kit.json` and run `python3 paint.py serve alternate.sqlite --setup kit.json`. The oil starter takes care of the cotton scan. Larger panels reflect the sample at its edges and keep the same physical scale. Choose a different part of the sample with `canvas.origin` in native pixels. On this starter, brushes accept widths from 2 to 1024 px and wet tools accept widths and depths from 4 to 1024 px. Tool capacity uses native volume units. Select a named implement in a request with `"brush":"detail"` or `"tool":"blade"`.

```json
{
  "canvas": {"width":420,"height":300,"paper":"#384542"},
  "brushes": {"flat":60,"detail":2.5},
  "brush_profiles": {"flat": "firm-sparse-v1"},
  "tools": {
    "blade": {"kind":"knife","profile":"card","width":48,"depth":28,"capacity":150},
    "lift": {"kind":"pad","pickup_allocation":"proportional","width":38,"depth":22,"capacity":95},
    "dab": {"kind":"sponge","pattern_seed":29,"width":38,"depth":22,"capacity":95}
  }
}
```

Resume a saved journal with `python3 paint.py serve alternate.sqlite`. To reopen an exported study including its actions and custom material settings, use `--study`. Send `{"op":"capabilities","operation":"stroke"}` for examples of timed poses and a cubic path. A path accepts four cubic control points or a polyline, and a pressure value or a sequence of [fraction of travel, pressure] pairs. It also works inside `preview-stroke`.

Set paint limits wet pickup. Continuous pressed brush returns remain experimental, so verify actual pickup before relying on carry. A brayer, dry graphite or charcoal, and removal of set paint are deferred. [Wet recipe controls](evaluation/wet-recipes/README.md#diagnose-a-weak-result) · [Tool roadmap](outputs/paint-physics/Roadmap.md)
