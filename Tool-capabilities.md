# Bristle Paint tool capabilities

```sh
python3 paint.py capabilities
python3 paint.py capabilities painting.sqlite
python3 paint.py capabilities painting.sqlite --operation stroke
python3 paint.py capabilities --configuration setup --field tools.brayer.rolling
python3 paint.py capabilities --configuration study --field wet_rework.swept_pressure_um
```

These commands return JSON. In an open `serve` session, send `{"op":"capabilities"}` for the same map with an `ok` field. The read uses saved setup only and skips replay and rendering. `saved_journal` lists the actual brush and tool names, nominal sizes in material pixels, saved profiles and journal engine identity. The saved `head` identifies an explicitly chosen round, filbert, rake or fan. An omitted head selects the flat. A null bristle profile uses the ordinary compliance, splay and density. Use `context` for the verified journal revision and `inventory` for retained paint. `fresh_study` lists current release options and points to their validators.

Ask for an operation by name with `{"op":"capabilities","operation":"stroke"}`. Pose coordinates and examples use the journal's native pixels. A `preview-stroke` reply includes a `keep` request for each candidate. Send the chosen object verbatim to save its loads, wipes and stroke together. Another edit to the painting makes an unused choice stale. A retry of a saved choice returns its original revision. The local choice receipts live beside the previews and survive closing and reopening the journal.

The `directory` gives the purpose, prerequisites and next `lookup` for every live operation. The `implements` entries describe the marks each named brush or tool can make. For a pad saved as `lift`, send `{"op":"capabilities","tool":"lift"}` and follow `operations.inventory`. The focused card's `example` reads the paint held by that pad. Offline, `python3 paint.py capabilities painting.sqlite --operation inventory --tool lift` returns the same card. A rejected lookup includes a `recover` request you can send in the live session.

Open the [native swatch sheet](Swatch-sheet.md) for paired standard and raking views with exact actions you can replay.

## Choose the contact by the mark

Start with the job and the area you want to affect. A narrow accent needs a different footprint from a lift across a broad veil. Size tools for the painting when you set up a fresh study. On a saved wet passage, try a small fork before applying a new contact across the whole area. Compare the edge and relief as well as the color.

| Intent | First choice and when to switch |
| --- | --- |
| Lay in a mass or turn a form | Start with the ordinary flat. For a horizontal pull, angle near 90° to present the broad face. Rotate toward the narrow edge and use signed lean for a localized, tapered accent. Positive lean bears near ferrule-range 1. For stronger grouped tracks try `firm-sparse-v1`. For wider contact at moderate pressure with fewer high ridges try `compliant-dense-v1`. Compare with matched paint supplies because capacity changes. [Profile comparisons](outputs/paint-physics/Brush-profiles.md) |
| Touch down with a round or oval mark | Choose `round-v1` for a circular tuft or `filbert-v1` for an oval tuft with rounded ends. Set the initial angle to turn a stationary dab. During a pull these heads align across the stroke's direction. |
| Build parallel ridges in a coat of paint | Choose `rake-v1`. The grouped bristles can lay a connected band of color with distinct ridges in its surface. |
| Soften a broad passage with a fan | Choose `fan-v1`. Rotate the ferrule to use its broad face or turn it edgewise for a narrower mark. |
| Pull a ribbon of oil with a narrow working edge | Both oil flats turn with the barrel. Choose `oil-flat-v1` for a narrow working edge that opens under pressure. Choose `oil-flat-v2` to open the wet edge further as you pull sideways across the ferrule. |
| Draw a fine line with a tapered lift | Choose `liner-v1`. Its pointed tuft narrows as pressure falls, and the finite paint feed eases when the receiving film fills. |
| Place a plane, scrape a ridge or coat relief | Load an ordinary knife and pull with lean near zero for a plane. Clean it and increase absolute lean to scrape fresh paint. For a broken highlight skim with the edge. Choose a knife with `profile: "card"` for a fuller band over set relief, or `"compliant_edge"` for a thinner, more even film. Check the displaced lip as well as the cleared track. [Knife gestures](outputs/paint-physics/Painting-knife.md) · [Blade comparisons](outputs/paint-physics/Blade-profiles.md) |
| Lift a veil or break up a silhouette | Touch with a clean pad to blot, or drag to thin a veil. A pad with `pickup_allocation: "proportional"` spreads remaining pickup capacity across its contact. For irregular dabs or stronger receiving prints choose a seeded sponge and vary its angle and pressure. Inspect retained charge before repeating either pass. [Pad gestures](outputs/paint-physics/Canvas-wiping-pad.md) · [Sponge comparison](outputs/paint-physics/Porous-sponge.md) |
| Scumble or leave broken coverage | On dry relief or set paint, give the flat a small charge, wipe most of it and skim lightly. Check a native crop with `paint_summary` to tell whether the underlying value reads through thin paint or exposed gaps. Try a different angle or charged edge on a scratch pull before covering a large area. [Light scumble recipe](evaluation/wet-recipes/README.md) |
| Join wet masses or carry color | Make a short oblique drag along a fresh join with a wiped flat. For a deliberate print, pick up with a clean sponge, lift to zero pressure and dab separately at a receiver. Look at the first two prints before loading again. [Wet drag and two-print recipes](evaluation/wet-recipes/README.md) |
| Blend a wet join on the canvas | Configure a named Brush Blend brush and pull it through workable paint. The contact moves paint with the stroke and keeps any retained brush charge in place. |
| Inspect and revise a passage | Use `observe` with `view_divisor` for the composition, then inspect a native `crop` and `inventory`. Try a mark with `preview-stroke`, inspect paint with `measure`, or follow a donor with `carry`. Use `context --action REV` to locate an earlier gesture. Compare a fork with `revise-stroke`, or use `revise-strokes` to replay related edits together and check protected crops in the finish. For a knife, pad or sponge use explicit points or `resample`. [Live preview](Agent-guide.md#preview-a-stroke-on-the-current-paint) · [One revision](Agent-guide.md#revise-a-gesture-from-feedback) · [Several revisions](Agent-guide.md#revise-several-strokes-as-one-passage) |

For a fine brush mark beside a wet edge, `pressure_displacement: false` skips the pressure-driven spread for that action. Compare it with the configured contact using `preview-stroke` before committing. [Fine contact in two paintings](evaluation/authoring/Quality-trials.md#keep-the-fine-mark-within-the-edge)

To compare different paint loads or pressure profiles on the same saved canvas, pass named `variants` to `preview-stroke`. The comparison uses aligned native crops with optional overlays for changed pixels. [Preview request and outputs](Agent-guide.md#preview-a-stroke-on-the-current-paint)

On a physically scaled canvas, set `volume_mm3` on a brush load to dispense a known volume. Read `inventory.total.volume_mm3` for the paint left on the brush and `observe` with `paint_summary: true` for the volume on the canvas or in a crop. [One load and three pulls](paintings/one-brushload/README.md)

## Charge one edge and make a trial pull

Start a fresh journal with `python3 paint.py serve painting.sqlite --oil-fast --context` and send these lines. For the timed pose fields and units, request the named brush’s `stroke` card. Use a fresh head for these revision guards.

```jsonl
{"op":"load","id":"edge-load","if_revision":0,"brush":"flat","color":"#cb945f","amount":0.5,"tip_fraction":1,"range":[0,0.5]}
{"op":"wipe","id":"edge-wipe","if_revision":1,"brush":"flat","fraction":0.35,"range":[0,0.25]}
{"op":"stroke","id":"edge-trial","if_revision":2,"brush":"flat","points":[[0,70,100,0,75,-0.4],[45,80,100,0.35,75,-0.4],[215,150,102,0.32,75,-0.4],[260,164,104,0,75,-0.4]],"preview":false}
{"op":"inventory","brush":"flat","bins":8}
{"op":"observe","crop":[45,55,155,90],"paint_summary":true}
```

`load` defaults to replacement within the specified range, with any feathering at its edges. Paint outside the charged area stays on the brush. Use `mode: "topup"` to add paint within remaining capacity. Brush ranges follow the ferrule as it turns. A fractional `wipe` sends retained paint to disposal. Lifting from the canvas uses a `stroke`. A named knife or sponge accepts a simple color load. A pad acquires paint from the canvas. Wet tools accept whole-store fractional wipes. A knife, pad or sponge retains one mixture, while the brayer carries paint in separate bins around and across its cylinder. Ferrule ranges and tip/coat controls are brush-specific, as are per-bristle traces.

For a brush named `flat`, send `{"op":"capabilities","operation":"load","brush":"flat"}` to see the dose units available on this painting. Its `edge_example` charges one side of the ferrule. Send `read_charge` with `"bins":4` to inspect the distribution. A named brayer's load description includes a `sector_example` for a single angular sector. Give each new edit a fresh ID.

## Light a mapped surface

Choose the oil relief finish for one view or save it as `canvas.light` in a study. Supply both `slope_gain` and `wet_depth_um` with `model: "oil-relief-v1"`. Slope gain scales the measured surface slope for shading. Wet depth controls how quickly the finish becomes visible as paint thickens. An ambient fraction of 1 removes the shading.

```jsonl
{"op":"observe","light":{"model":"oil-relief-v1","azimuth_deg":218,"elevation_deg":32,"ambient":0.55,"slope_gain":2,"wet_depth_um":12}}
```

## Choose a panel and tools before painting

Before opening a journal, run `python3 paint.py capabilities --configuration setup` for the complete blank-kit schema and an executable example. Each field lookup also works in a live session. For example, send `{"op":"capabilities","configuration":"setup","field":"tools.brayer.rolling"}` for the cylinder settings. Send `{"op":"context"}` to inspect the kit already saved in the journal.

Save the example below as `kit.json` and run `python3 paint.py serve alternate.sqlite --setup kit.json`. The oil starter takes care of the cotton scan. Larger panels reflect the sample at its edges and keep the same physical scale. Choose a different part of the sample with `canvas.origin` in native pixels. Follow the setup card’s field lookups for dimensions, capacities and supported ranges. Select a named implement in a request with `"brush":"detail"` or `"tool":"blade"`.

```json
{
  "canvas": {"width":420,"height":300,"paper":"#384542"},
  "brushes": {"flat":60,"detail":2.5,"petal":24},
  "brush_heads": {"detail":"round-v1","petal":"filbert-v1"},
  "brush_profiles": {"flat": "firm-sparse-v1"},
  "tools": {
    "blade": {"kind":"knife","profile":"card","width":48,"depth":28,"capacity":150},
    "lift": {"kind":"pad","pickup_allocation":"proportional","width":38,"depth":22,"capacity":95},
    "dab": {"kind":"sponge","pattern_seed":29,"width":38,"depth":22,"capacity":95}
  }
}
```

For a portable painting, follow the blank kit’s `full_study` request or run `python3 paint.py capabilities --configuration study`. Save the returned `example` as a JSON file and open it with `--study`. Its `fields` lead to settings such as `open_seconds`, `brush_feed.by_brush.<name>.recharge_seconds` and `canvas.ground_map.height_um_f32le`. With a journal, a focused lookup includes its saved engine and setting. Use `export` to read the full sampled ground. The study’s initial strokes take timed `points`.

Resume a saved journal with `python3 paint.py serve alternate.sqlite`. To reopen an exported study including its actions and custom material settings, use `--study`. Send `{"op":"capabilities","operation":"stroke"}` for examples of timed poses and a cubic path. A path accepts four cubic control points or a polyline, and a pressure value or a sequence of [fraction of travel, pressure] pairs. It also works inside `preview-stroke`.

Set paint limits wet pickup. Continuous pressed brush returns remain experimental, so verify actual pickup before relying on carry. Dry graphite or charcoal and removal of set paint are deferred. [Wet recipe controls](evaluation/wet-recipes/README.md#diagnose-a-weak-result) · [Tool roadmap](outputs/paint-physics/Roadmap.md)

## Seat a Flat through travel

Select `"brush_heads":{"flat":"oil-flat-v4"}` in a fresh kit or study. This experimental head seats as the brush travels. Changing pressure alone while the brush is held down at a fixed position, barrel angle and lean pauses paint transfer. The next moving segment starts at the recorded pressure.

## Use the directional oil knife

To try the experimental directional oil knife, set a named knife's `profile` to `oil_smooth` when creating a journal with `--setup` or `--study`. The contact toe widens as the blade inclines. Version 2 meters oil across the rounded film on the moving blade. Version 3 leaves a lighter heel on moderately pressed pulls and uses the configured depth to scale the contact toe. Versions 1 and 2 derive the toe from the width. Omitting `profile_version` selects version 1. The normal knife stroke controls supply angle and signed lean.

```json
{"blade":{"kind":"knife","width":40,"depth":14,"capacity":2400,"profile":"oil_smooth","profile_version":3}}
```

## Blend workable paint with a brush

In a fresh `--setup` kit or `bristle-paint/2` study, give a name in `brushes` a `brush_blend` entry. `span` and `length` are the contact width and length in nominal brush diameters. Higher `falloff` confines movement closer to the contact center. Positive `leading_bias` shifts the contact forward by a fraction of its half-length. Version 1 scales each step's paint movement by `travel_gain`. Versions 2 and 3 use `travel_gain` as forward reach in brush diameters at full pressure, and require `transfer_rate` to meter how much mobile paint moves. Use `python3 paint.py capabilities --configuration setup --field brush_blend` for the bounds.

```json
{"brushes":{"flat":60,"blend":28},"brush_blend":{"blend":{"version":1,"span":1,"length":0.7,"travel_gain":0.7,"falloff":2,"leading_bias":0.2}}}
```

Lay down oil with `flat`, then send a normal `stroke` naming `blend`. Versions 1 and 2 orient the contact with travel. The experimental version 3 measures `span` along the barrel angle and `length` across it. `leading_bias` still shifts contact along travel by a fraction of half the configured `length`. Turning the barrel can broaden contact and push paint to one side. Version 3 spreads each transfer around its forward destination to reduce crosswise bands. A calibrated thickness scale enables a finite wet contact depth. Brush Blend redistributes workable canvas paint, keeps paint already on the brush in its store, and needs movement to act.

## Tint a brush on lift

Add `"brush_tint":{"detail":"pressure-release-v1"}` to a fresh `--setup` kit or `bristle-paint/2` study containing a brush named `detail`. Load the brush and ease pressure as it crosses workable color. When the brush lifts, the sampled color tints its remaining charge without transferring canvas paint or its tracer into the brush. Use separate brush names for `brush_tint` and `brush_blend`. Run `python3 paint.py capabilities --configuration setup --field brush_tint` to see the setting.

## Roll a broad oil film with a brayer

Add the following named tool to the `tools` object in a fresh `--setup` kit or a mapped `--study` without resting leveling. Look up `tools.brayer.rolling` in the setup card for the allowed dimensions. Each angular sector has one paint bin per pixel across the axle. Compliance in micrometres sets how far below the highest surface the brayer can bear at full pressure.

```json
{"brayer":{"kind":"brayer","width":40,"capacity":240,"rolling":{"version":1,"radius_px":10.185916357881302,"sectors":64,"compliance_um":100}}}
```

The cylinder starts at phase zero. This load marks sectors 8 through 15, counting from zero. Without `sectors` the load covers the whole cylinder. `amount` is the fraction of each selected bin's capacity. A replace load discards the old charge in those bins. A wipe removes the specified fraction from every bin and keeps the phase.

```jsonl
{"op":"load","id":"roll-load","tool":"brayer","color":"#c0aa83","amount":0.85,"sectors":[8,16]}
{"op":"stroke","id":"roll-first","tool":"brayer","points":[[0,70,100,0.65,90],[700,200,100,0.65,90]],"preview":false}
{"op":"stroke","id":"roll-lift","tool":"brayer","points":[[0,200,100,0,90],[130,70,160,0,90]],"preview":false}
{"op":"stroke","id":"roll-print","tool":"brayer","points":[[0,70,160,0.65,90],[350,134,160,0.65,90]],"preview":false}
{"op":"inventory","tool":"brayer"}
```

Give the axle an integer y position, angle 90° and zero lean. Horizontal travel rotates the cylinder without slip, including reverse travel. Two zero-pressure poses move it without turning. For a stationary touchdown or lift, put one endpoint at zero pressure. Contact at a site leaves some of that bin's existing paint and can pick up workable oil for a later print. Turning, sideways contact, slip, stationary pressure holds and pressure displacement are outside this model.

`inventory` reports retained paint, tagged paint and `phase_px` as a distance along the circumference from zero. To compare marked returns, use `observe` with a native crop, `measure` for the tagged material field, or `relief-replay capture JOURNAL CAPTURE --journal` for the oil and height during rolling. Reopening or forking a journal reconstructs both phase and charge. Enable `--checkpoint-mib` to save them in a local restart checkpoint. [Salt on the Tide Gate study and replay](paintings/salt-on-the-tide-gate/README.md)
