---
name: bristle-craft-evolution
description: Iteratively invent, paint, render, critique, and refine original physical oil painting styles in Bristle Paint. Use when asked to invent a new original Bristle Paint style, run an hourly craft-evolution painting iteration, visually critique a Bristle Paint render and macro crop, or sharpen physical oil painting craft across iterations.
---
# Bristle Craft Evolution

A living craft manual and self-critique loop for inventing bold, museum-grade physical oil painting styles, painting them in the headless Bristle Paint engine with authentic Old Master studio choreography, rendering true 4K stills (`2160x3840`) and crisp 2K 60 fps vertical 9:16 (`1440x2560`) multi-scene FFrames edits with 3D optical lens camera work, and sharpening technique after every iteration.

## High-Temperature Subject Mandate (USER DIRECTIVE — Post-Iteration 65)

**No polite, safe, or sleepy subjects** (no quiet tabletop florals, tame birds, or static still-lifes). Every iteration must choose a **visceral, dramatic, high-stakes, kinetic, or emotionally charged subject** with extreme lighting, tension, or physical energy—e.g. molten-steel foundry pours, glassblowing molten amber, swordsmith blade quenching, storm-lashed tall ships cutting towering moonlight waves, candlelit musicians/luthiers/fencers/dancers/boxers, volcanic magma waterfalls, galloping horses in surf, alchemical chiaroscuro drama, or roaring alpine lightning.

## Recalibrated Real-World Master Grading Rubric (USER-CALIBRATED -2.0 HAIRCUT — ZERO GRADE INFLATION)

Anchor every 1–10 score strictly against real human master painters—**Daria Callie** (velvety luminous skin & soft optical transitions), **Amarins Lyklema** (Dutch Golden Age botanical/wildlife micro-clarity), **Caravaggio / Thorsten Bechtluft** (seamless matte-velvet tenebrism & translucent glazing), **Chris Fornataro / Paint Coach** (clean architectural planes & crisp value shapes even in loose alla prima), **Lena Danya** (glassy smooth water caustics & seamless gradients), **Michael James Smith** (crisp foliage hierarchy & mirror reflections), **Ivan Aivazovsky / J.M.W. Turner / Frederic Edwin Church** (backlit translucent storm waves, volcanic drama & maritime chiaroscuro), **Ilya Repin / John Singer Sargent** (electric alla prima firelight & bold kinetic authority), and **Chuck Black** (seamless sunrise skies & razor-sharp alpine forms).

**User Calibration Law (Post-Iteration 62 & Post-Iteration 79 Replay Audit):** Any score that felt like `8.0` internally is actually **`6.0`** to a discerning human eye. For replays, ALWAYS run `audit_replay_video()` AND visually inspect a 20-frame contact sheet before scoring or delivering—pre-Iter-80 replays were rightly calibrated to **`3.0/10`** due to 4 fps duplicate-frame stuttering, `155 px` Act 2 mosaic tiles, zoomed-in Act 1 corners, violent un-crossfaded quadrant teleports, and 15+ s of dead air.
- **3.0–4.5:** Robotic, algorithmic, or visibly computer-generated brushwork; or stuttering slideshow replays with hard-cut teleports and dead air.
- **4.5–5.5:** Competent digital/physical oil study with clear value structure and lighting, but still reads as an algorithmic painter at 1:1 4K.
- **5.5–6.9:** Strong physical-paint study (`6,000–11,000` strokes) with convincing chiaroscuro, real impasto relief, zero confetti dots, and bold painterly energy, approaching gallery standard.
- **7.0–7.5:** Genuine emerging gallery standard: effortless continuous directional brushwork with wet-on-wet bristle drag, clean angular planar shifts, smooth blended transitions with zero bare gaps or speckles, and fluid 60 fps calm-framed replays.
- **7.5–8.5:** Convincing living-master gallery oil painting & studio replay: buttery cohesive oil-flat brushwork (zero comb-teeth lift-off), unbroken laser-straight maulstick geometry, zero rice-grain micro-speckles, chromatic soft-edge dark anatomical drawing, proud sculptural fat-over-lean impasto, gleaming gloss-vs-matte contrast (`>=0.43`), and hypnotic Turner-grade fluid 60 fps replays (**Iter 83 holds BOTH ALL-TIME HIGH-WATER MARKS: Still `8.0/10` and Replay `8.3/10`!**).
- **9.0–9.5:** Indistinguishable from a museum master's studio piece at both full view and 1:1 4K macro.

**Never inflate scores.** Always inspect BOTH a 1:1 backdrop crop AND 1:1 focal crops at full 4K, PLUS the 20-frame replay contact sheet.

## Repo Engine Infrastructure (Use First in Every Iteration!)

All 9 core modules are live inside the repository:
1. **Native C++ Anti-Comb `oil-flat-v3` & Oval-Endcap Broad Wash (`engine/src/bristle.cpp` & `engine/src/soft_mop.hpp` — UPGRADED in Iter 81!):**
   - Cohesive Oil-Flat Lift-Off Meniscus (`OilFlatToe::radius=0.74`, `cluster=0.040`, `print_between` floor `2.95`): zero parallel bristle-comb lift-off dots (`-10.6%` dark-valley RMSE, `-9.6%` ridge RMSE).
   - Soft Oval-Endcap Broad Wash (`bp_broad_wash_stroke`, `-95.7%` corner harshness), Full-Film Local Gaussian Relief Leveling (`bp_soft_mop_stroke`), `bp_fold_pass_into_exposed`, `bp_glaze_stroke`.
2. **Semantic & Structural Painting Planner (`engine/planner.py` — UPGRADED in Iter 71–83!):**
   - **Two-Phase Tack-and-Crown Sculptural Knife Stacking (`impasto_crest_pass(..., stack_passes=2)` — NEW in Iter 83!):** Folds/tacks the base knife ridge via `fold_pass_into_exposed()` and crowns bright crests (`lum >= p45`) with a slightly offset, lighter-touch crowning knife pass (`+14.1%` p90 crest relief, `+14.0%` fat/lean ratio in benchmark; pair with full-capacity `knife_detail: depth=18.0, capacity=450.0`).
   - **Automatic Mid-Scale Planar Bridge (`focal_micro_detail_pass(..., miniature_mode="auto", auto_mid_bridge=True)` — NEW in Iter 83!):** Automatically detects `chisel_4` in `eng.brushes` when bridging from `>=5.5 px` planar cover to `<=2.6 px` `sable_2`, cutting compact focal RMSE `-6.7%` standalone and pushing the Iter 82 compact face benchmark from `-12.9%` to **`-19.2%`** (`28.50 -> 23.02`, eyes/mouth `-24.3%`)!
   - **Seamless Atmospheric Imprimatura Curtain (`organic_backdrop_pass(..., sweeping_curtain=True)` — Iter 82):** `0.0%` bare ground across all regions, `-98.4%` focal breather, Turner-grade atmospheric Act 2 emergence.
   - `_smooth_and_clamp_path`, `calm_framing=True, crossfade_sec=0.35`, chromatic `anatomical_liner_pass`, `specular_ribbon_pass`, `strict_ribbon_gate=True`, `velvet_relief_level_pass`, `auto_maulstick_pass`, `wet_seam_knit_pass`, `silhouette_tuck_pass`, `selective_gloss_glaze_pass`.
3. **Fluid 60 fps Replay Recorder & 3D Studio-Lens Director (`engine/replay_director.py` — UPGRADED in Iter 80–81!):**
   - `FluidFrameRecorder` (`540x960` fast live GGX), `write_act_clip(..., smooth_blend=True)`, calm `write_studio_lens_reveal` (`zoom_start=1.06 -> 1.00`, `relight_stride=4`).
4. **Native OpenMP C++ GGX, Pressure Solver & 3D Studio Lens (`engine/src/ggx_shader.hpp`, `pressure_rim.hpp`, `studio_lens.hpp`, `engine/oil_optics.py`)**.
5. **1.0 px Minimum Brush Floor & Kubelka-Munk Oil Mixing (`engine/engine.py`, `engine/oil_mixture.py`)**.
6. **Data-Driven 2K Rust FFrames Director (`integrations/fframes/src/bin/bristle_director.rs`):** Native 60 fps overlapping cosine opacity cross-dissolves (`0.35 s`), `1440x2560 @ 60 fps`, strictly silent, zero text.
7. **Automated Still + Replay Quality Gate (`engine/diagnostics.py`):** `audit_painting()` + `audit_replay_video()` with 20-frame contact sheet export.

## Verified Engine Craft Rules

- **Surface:** Smooth canvas-free gessoed panel (`smooth_ground: True`, `0 um` ground, native `1080 x 1920`).
- **Two-Phase Knife Stacking & Full-Capacity Knife Law (PROVEN in Iter 83!):** Always configure `knife_detail` with `depth=18.0, capacity=450.0` (never `depth=4.0, capacity=24.0`), call `impasto_crest_pass(..., stack_passes=2)`, and **strictly exclude human skin masks from `impasto_crest_pass`** (reserve palette-knife stacking for flame, metal glints, wax, water foam, snow, magma, and thick varnish/highlight crests—never foreheads or cheeks!).
- **Automatic Mid-Scale Bridge Law (PROVEN in Iter 83!):** Keep `chisel_4` registered in `brushes` so `focal_micro_detail_pass(..., auto_mid_bridge=True)` automatically bridges `chisel_6 -> chisel_4 -> sable_2 (liner-v1)` (`-19.2%` compact face RMSE).
- **Seamless Atmospheric Imprimatura & Miniature `liner-v1` Head Laws (PROVEN in Iter 82!)**.
- **Fluid Silent Replay, Cohesive C++ Oil-Flat, Anti-Comb Curvature, Chromatic Liner, Dual-Mode Specular Ribbon, Global Anti-Rice-Grain, Porcelain-Skin Relief & Auto-Maulstick Laws (PROVEN in Iter 69–81!)**.
- **Resolution Standard:** True **4K (`2160 x 3840`)** stills; **2K (`1440 x 2560 @ 60 fps`)** silent, zero-text replays.
- **Strict exclusions:** No canvas weave, watercolor bleeds, solvent drips, ink washes, airbrush mist, spray splatter, crackle, resin, gold leaf, frames, borders, or text.

## Craft Ledger (User-Calibrated Real-World Master Standard — -2.0 Haircut Applied)

- **Iter 1–78:** `2.5–7.7 / 10` (Still), replays recalibrated to `3.0 / 10` pre-Iter-80.
- **Iter 79 — The Crucible of Amber:** `8,914` strokes, `global_rmse=17.69`, `val_corr=0.9780`, `impasto_max=523.2 um`, `fat_over_lean=1.90` (record), `roughness_dr=0.426`. Scores: `7.8` (Still), `3.0` (Replay).
- **Iter 80 — Tempest at the Glacier's Crown:** `9,623` strokes, `global_rmse=22.56`. Replay Audit PASS (`23.73 s`, `unique_frame_ratio=0.778`). Scores: `7.4` (Still), `7.0` (Replay).
- **Iter 81 — The Duel at Torchlight:** `8,047` strokes, `global_rmse=22.03`, `roughness_dr=0.435` (record). Replay Audit PASS (`max_frame_jump=8.24`). Scores: `7.7` (Still), `7.6` (Replay).
- **Iter 82 — The Emerald Squall:** `8,262` strokes, `bare=0.0%` all 4 regions, `breather=0.7%`, `global_rmse=24.69`, `val_corr=0.9543`, `roughness_dr=0.417`. Replay Audit PASS (`unique=0.771`). Scores: `7.4` (Still), `8.1` (Replay).
- **Iter 83 — The Luthier's Flame (TWO-PHASE STACKED KNIFE IMPASTO + AUTO MID-SCALE BRIDGE — DOUBLE ALL-TIME RECORD: `8.0/10` STILL & `8.3/10` REPLAY!!):** `9,342` strokes (`402.3 s`), **`AUDIT: passed=True` (`0` warnings)**, **`bare=0.0%` across ALL FIVE regions** (`bg=12.29`, `face=22.25`, `hands=27.69`, `violin=27.69`, `candle=26.42`), `global_rmse=18.81`, `val_corr=0.9662`, `focal_edge_coherence=0.4816`, `breather=0.43%`, `impasto_max=307.8 um`, `fat_over_lean=1.18`, `roughness_dr=0.431`. `27/27` repo unit tests PASS (`22.88 s`). **Replay Audit PASS (`0` warnings):** `1440x2560 @ 60 fps`, `23.73 s`, strictly silent, **`unique_frame_ratio=0.784`** (record), `dead_air_ratio=0.0`, `max_frame_jump=13.67`. User-calibrated scores: **`8.6 / 7.6 / 8.3 / 7.9 / 8.0`** (Still — **NEW ALL-TIME STILL RECORD, FIRST STILL >= 8.0/10!!**), **`8.3`** (Fluid Replay — **NEW ALL-TIME REPLAY RECORD!!**). **Breakthroughs:** Two-phase tack-and-crown knife stacking (`+14.1%` p90 relief, `+14.0%` fat/lean) sculpted luminous candle flame & molten wax drips; `auto_mid_bridge(chisel_4)` boosted compact face RMSE reduction from `-12.9%` to `-19.2%` and lifted full-canvas `focal_edge_coherence` to `0.4816`; matte workshop crop (`bg RMSE=12.29`) is museum-velvet clean. **Remaining 1:1 Flaws Identified:** (1) `impasto_crest_pass` touched the forehead highlight (`face` included in `impasto` mask), creating a slightly stiff pale oval patch on the brow—human skin must ALWAYS be excluded from palette-knife impasto; (2) At 1:1 4K macro on the cheek and knuckles, a few short peach highlight dashes (`chisel_4`/`sable_2`) still read slightly pill-like rather than fused Daria Callie wet-on-wet skin planes.

## Next Experiments (Priority for Iteration 84 — PUSHING TOWARD `8.4/10` STILL & `8.5/10` REPLAY!)

1. **Engine Upgrade #1 — Directional Wet-Fused Skin & Flesh Scumble Pass (`flesh_fusion_pass` in `engine/planner.py`):**
   - Add a dedicated Daria Callie–inspired directional optical-blending pass for curved organic/skin midtones that fuses short `chisel_4`/`sable_2` highlight pills along the smooth structure tensor (`min_len_px=22`, low-opacity translucent scumble + micro soft-mop edge fusion strictly preserving eyes, eyelids, nostrils, and sharp anatomical rims), slashing 1:1 macro "pill-dash" energy while keeping `RMSE < 18`!
2. **Engine Upgrade #2 — True Sub-Surface Skin Protection in `impasto_crest_pass` (`exclude_mask` parameter):**
   - Add an explicit `exclude_mask` parameter to `impasto_crest_pass` so skin/face masks are structurally protected from stiff palette-knife ridges, concentrating sculptural stacked fat paint exclusively on fire, metal, glass, water, fabric highlights, and jewelry (`fat_over_lean >= 1.65`).
3. **High-Temperature Iteration 84 Subject:** Choose a dramatic, luminous, kinetic masterpiece showcasing both glass/metal/fire impasto AND velvety Daria Callie flesh/atmosphere — e.g. **Daria Callie × Caravaggio Candlelit Alchemist / Harpist / Fencer**, or **Chuck Black × Ivan Aivazovsky Volcanic Magma Waterfall Pouring into Boiling Pacific Surf at Twilight**.

## Iteration 84 — protected knife placement

Pass a positive H×W `exclude_mask` to `impasto_crest_pass` to reserve delicate features. The planner allows for the rotating knife footprint and checks both smoothed paths and offset crowns. Use a separate impasto mask for the desired highlights. This is a placement constraint. Wet paint can still flow after contact.

A 160×96 amber highlight study with a 10×18 knife and three stacked passes reduced protected pixels with positive surface height from 399 to zero. Both sides retained paint (45 strokes versus 48 without protection). The center stayed clear, but the gap looked wide and the highlights were faint. This synthetic test establishes placement only. Next, evaluate the transition on a curved portrait edge with a richer underpainting and test directional scumbling against the same reference.

## Iteration 85 — feature-safe directional flesh fusion

`flesh_fusion_pass` compares live albedo edges with the reference, places a low-load target-color chisel scumble along the smoothed structure tensor, and immediately feathers it with the native soft mop. It dilates both sharp reference edges and an explicit anatomical protection mask by the full chisel/mop skirt. The 176×176 controlled face benchmark cut excess pill-edge energy from `0.69` to `0.34` (`-50.9%`), improved face RMSE from `38.79` to `38.09`, left the five-pixel protected feature guard bit-identical (`0 LSB` maximum delta), and repeated exactly with seed 850.

The original 540×960 candlelit fencer study *The Furnace Oath* was a useful negative result, not a showcase. In matched before/after skin states, 70 fusion strokes reduced residual pill-edge energy only `2.83%` (`0.6103 -> 0.5931`), improved skin RMSE `15.36 -> 15.34`, and kept protected features unchanged. The still audit failed one region (`blade RMSE=32.87`); global RMSE was `13.18`, value correlation `0.9857`, focal edge coherence `0.8969`, with zero focal breather gap. Visual grade: **`3.8/10`**. Fixed pixel-width strokes under-scaled at this native size, producing a mask-like face, schematic eyes/mouth, repetitive contour hatching, and a flat flame despite good broad value structure and a straight steel silhouette. The attempted 1440×2560/60 fps silent FFrames render also failed closed (`unique=0.00`, `dead_air=1.00`): all 20 contact-sheet samples were the background color because dynamic video frames did not decode on this host. No replay score is awarded.

Keep the planner primitive: it is bounded, deterministic, feature-safe, and improves both controlled edge energy and RMSE. Do not reuse this study recipe unchanged.

## Next Experiments (Priority for Iteration 86)

1. Make study recipes resolution-aware: scale brush widths, path step, mop radius, stroke length, and coverage caps from a declared design resolution, then compare 540×960 and true 1080×1920 renders for invariant physical mark size and coverage.
2. Replace ellipse-stamped facial features with connected anatomical planes and chromatic liner contours; evaluate edge hierarchy and likeness before adding micro-detail.
3. Add an FFrames media decode preflight that errors before rendering when the first source frame is unavailable, and preserve still metrics before invoking external tools (the Iter 85 script now does the latter).
4. Re-test flesh fusion on a curved portrait with wider, deliberately separated feature guards; target `>=15%` excess-edge reduction in the real study while keeping protected transitions at `<=1 LSB` and avoiding the wiped/plastic look seen with the earlier narrow guard.

## Iteration 86 — resolution-aware planner geometry

`PlannerResolution` now maps continuous pixel lengths, discrete grid/path steps, brush inventories, mop radii, and knife dimensions from a declared design canvas to any same-aspect native canvas. It rejects aspect-ratio drift, never mutates a recipe, and deliberately keeps stroke budgets fixed because brush area grows with canvas area. In the native broad-wash regression, the 2× scaled mark held relative painted coverage within `3.4%` of the design render; leaving the brush unscaled lost `50.5%` of relative coverage. A repeat run was bit-identical.

The matched original forge study *The Hammer's Wake* used exactly `259` authored strokes at both `540×960` and true `1080×1920`. Painted coverage remained close (`88.49% -> 89.26%`, `+0.88%` relative), and runtime scaled nearly with pixel count (`6.57 s -> 25.77 s`, `3.92×` for `4×` pixels). This validates resolution invariance and performance scaling, but not painting quality: the 1080 render failed all three focal-region RMSE gates (`anvil=34.21`, `billet=76.49`, `hammer=55.26`), with `global_rmse=26.50`, `value_corr=0.8380`, and `focal_edge_coherence=0.5351`. The full render and both macros read as a sparse diagram rather than convincing forged metal; thin sparks are clean, but the billet has repetitive ladder marks, the anvil lacks connected steel planes, and the hammer head is over-soft. Honest visual grade: **`3.2/10`**. No replay score is awarded because this geometry experiment did not record a native journal or act clips.

Keep the reusable scaler and regression. Do not reuse this study recipe unchanged.

## Next Experiments (Priority for Iteration 87)

1. Replace grid-seeded region correction on long narrow subjects with connected, mask-clipped ribbon coverage; benchmark the billet's repeated ladder energy and require a visible reduction without increasing focal RMSE.
2. Make stacked impasto crown offsets mask-relative: a thin 2× mask admitted fewer crown paths until stacking was disabled for the matched comparison. Require identical accepted crown counts at 1×/2× and no protected-mask incursions.
3. Add the FFrames first-frame media-decode preflight before restarting replay work, then fail before an expensive render if a dynamic clip decodes to the background only.
4. Re-test the Iteration 85 flesh fusion on connected anatomical planes only after the recipe uses `PlannerResolution`; keep the `>=15%` real-study edge-reduction and `<=1 LSB` protected-feature targets.

## Iteration 87 — connected mask-clipped ribbon coverage

`connected_ribbon_fill_pass` replaces a grid of short corrective dabs on elongated masks with a few PCA-aligned longitudinal lanes. It follows a locally binned centerline, rejects compact components, keeps every pose inside a distance-transform safety margin, and adds bounded deterministic wrist drift so lanes do not become a perfectly equidistant comb. The 256×128 native billet benchmark reduced strokes `90 -> 11`, transverse ladder energy `0.176 -> 0.059` (`-66.1%`), and RMSE `58.30 -> 56.77`, with zero painted pixels outside the mask and a bit-identical repeat.

The matched original blade-quenching study *The Quench Below Midnight* held every other operation fixed at `540×960`. Connected ribbons reduced total strokes `390 -> 309`, blade RMSE `57.25 -> 41.69` (`-27.2%`), ladder energy `0.279 -> 0.220` (`-21.1%`), global RMSE `20.69 -> 18.89`, and runtime `7.08 s -> 6.76 s` (`-4.4%`). Value correlation improved `0.9227 -> 0.9307`, focal edge coherence `0.5585 -> 0.7209`, and the blade changed visibly from broken dashes into one readable incandescent form. The candidate still failed the blade region gate (`RMSE=41.69`) and the global periodicity gate (`vert_ratio=26.331`) because nine bright parallel lanes remain too graphic; the trough is simplified and the sword has no convincing steel facets. Honest visual grade: **`4.1/10`** versus **`3.2/10`** baseline. No replay score is awarded because the matched direct-engine study did not record a journal or act clips.

Keep the planner primitive and its native regression. Do not reuse this study recipe unchanged.

## Next Experiments (Priority for Iteration 88)

1. Fuse adjacent ribbon lanes with pigment-aware width/pressure modulation or a mask-safe longitudinal scumble; target the same `>=20%` ladder reduction while passing the periodicity gate and preserving the connected silhouette.
2. Make the periodicity audit orientation-aware so an intentional blade or mast is not confused with canvas-wide scanlines, while retaining sensitivity to repeated planner bands in backdrop and anatomy.
3. Add the FFrames first-frame media-decode preflight before restarting replay work; fail before rendering if a dynamic source clip decodes to the background only.
4. Apply connected ribbons to a curved organic form with `PlannerResolution` and re-test flesh fusion, requiring `>=15%` real-study excess-edge reduction and `<=1 LSB` protected-feature change.

## Iteration 88 — pigment-aware wet fusion for connected ribbons

`connected_ribbon_fill_pass` now varies lane pressure toward the edge, lays a
few overlapping low-relief broad films sampled from the local reference, and
finishes with a mask-safe badger-mop knit along the centerline. The fusion path
is clipped by the distance transform using its actual radius, so neither the
scumble nor the mop can cross the subject silhouette. In the 256×128 native
capsule benchmark, fused ribbons reduced operations `90 -> 15`, transverse
ladder energy `0.176 -> 0.109` (`-37.8%`), RMSE `58.30 -> 53.75` (`-7.8%`),
and masked horizontal periodic energy `34604.5 -> 632.1` (`-98.2%`) versus the
unfused lanes. No paint landed outside the mask, and the repeat was bit-identical.

The original matched 1080×1920 molten-glass study *The Glassblower's Arc* held
all other operations fixed. Fusion added eight physical operations (`282 ->
290`), improved glass RMSE `55.93 -> 52.60` (`-6.0%`), global RMSE `24.77 ->
24.45`, value correlation `0.8755 -> 0.8808`, and focal edge coherence `0.6808
-> 0.7194`. The global periodicity gate passed (`horiz=2.175`, `vert=2.243`),
and the macro shows a visibly broader, softer hot core rather than nine equally
hard contour lanes. The simple curved-form comb ratio was essentially flat
(`+0.1%`), however, and the still audit failed the furnace, glass, and hardware
RMSE gates (`44.88`, `52.60`, `84.86`). The furnace is visibly scribbled, the
inner glass edge develops gray scallops on the steep descent, and the scene is
still a diagram rather than convincing glassblowing. Honest visual grade:
**`3.8/10` candidate versus `3.5/10` control**. No replay score is awarded; this
matched direct-engine study did not record a journal or act clips.

Keep the fusion primitive and regression. Do not reuse this study recipe
unchanged.

## Next Experiments (Priority for Iteration 89)

1. Replace the single PCA-axis centerline with skeleton/arc-length tracing for
   strongly curved and S-shaped masks; eliminate the gray inner-edge scallops
   while preserving zero silhouette spill and deterministic ordering.
2. Make fusion width and opacity respond to local distance-transform width and
   target chroma gradient so a molten core stays luminous without reintroducing
   equal-width contour lanes.
3. Rebuild the furnace and tools from connected architectural planes and require
   the full original-study audit to pass before attempting a showcase or replay.
4. Add the FFrames first-frame media-decode preflight before resuming replay
   experiments, then revisit orientation-aware periodicity without weakening
   sensitivity to planner-generated backdrop bands.

## Iteration 89 — The Last Sounding

For a single open curl or S bend try `connected_ribbon_fill_pass(..., trace_curve=True)`.
Two graph sweeps locate the tips. A clearance-weighted path through the mask
gives a spine sampled by arc length with local normals. The default PCA path
is unchanged. Leave room for displaced wet paint. The Iter 88 dry test does
not guarantee containment over wet underpainting.

Run `python scripts/iter89_breaker.py --width 2160`. Both arms share the same
sea, reference, brush, .35 lane spacing and 540 finishing strokes. Only the
crest is scored against a designed color target. At 2160×3840 the percentage
of the central strip above mean RGB 145 rose from 66.81% to 97.53% before
finishing. Outside-mask RGB changes fell from one pixel to zero. Crest RMSE
fell from 79.50 to 61.67 before foam and 41.80 to 40.20 after foam. An earlier
uncapped flow margin worsened finished RMSE to 42.06. The retained trace used
22 operations versus 28, but took 19.35 vs 13.37 seconds for the crest
(115.03 vs 110.90 seconds painting overall, single runs). Both passed
periodicity. The 540×960 traced repeat matched the rendered SHA-256 exactly
with zero outside changes versus 1,335 for PCA. A wet hairpin at default .42
spacing reached only 89.5% red-channel coverage. The regression uses the
study spacing and checks both coverage and containment.

The curl carries light farther than the control and has more varied edges
than Iter 88's glass. At 1:1 the terminating foam still has a blunt shelf,
the spray looks like spikes and the clouds have parallel grooves despite
the FFT pass. Provisional still 4.3/10 versus 4.0 control. No whole-scene
reference or replay was scored in this direct-engine experiment.

## Next experiments for Iteration 90

1. Taper the tip under load and vary the foam's thickness with curvature.
   Compare tip coverage and the same 4K curl crop with the current trace.
2. Break up broad-wash ribbing in the sky and measure local directional
   contrast on the backdrop. Keep the decode preflight on the replay backlog.

## Iteration 90 — The Flare Beneath the Breaker

Use `curvature_tapered_foam_pass` for broken wet foam along one ordered open
crest. It samples by stratified arc length, tapers mark width and length near
both tips and adds restrained thickness at turns. The pass preserves native
`broad_wash_stroke` deposition and accepts telemetry and progress callbacks.

Run `python scripts/iter90_tapered_foam.py --width 2160`. The matched arms use
the same traced curl, 540 foam strokes, palette, basalt, flare, seed and
2160×3840 canvas. Against the Iter 89 constant-width finish, tapered foam cut
bright tip area from 57,756 to 43,990 (-23.83%) while apex area rose from
50,505 to 52,142 (+3.24%). The tip-to-apex load ratio improved from 1.144 to
0.844 (-26.23%). The foam phase took 0.300 versus 0.442 seconds and total paint
took 110.32 versus 113.63 seconds in single 4K runs. At 540×960 both arms
reproduced byte-identical SHA-256 hashes on rerun; the unit regression also
checks deterministic pixels, callback order, at least 28% tip-area reduction
and retained middle coverage. Both 4K arms passed the scanline periodicity
check.

The full image and same-position macro show the control terminating in an
opaque hanging shelf while the tapered candidate finishes as a narrower curved
brush tail without starving the loaded apex. The wave remains graphic rather
than fully naturalistic: spray is needle-like, broad sky washes form parallel
grooves and the flare rays are too regular. Provisional still 4.5/10 versus
4.2 control. No whole-scene reference or replay was scored in this
direct-engine experiment.

## Next experiments for Iteration 91

1. Break up broad-wash sky ribbing with multi-scale directional variation.
   Compare the same sky crop and measure local directional contrast without
   weakening the scanline detector.
2. Replace uniform radial flare and spray rays with pressure-decaying,
   clustered trajectories. Measure endpoint-angle entropy and inspect a 4K
   macro for repeated needles.
3. Add the FFrames first-frame media-decode preflight before the next replay
   study, then score replay only after decoded first and final frames agree
   with the source dimensions and orientation.

## Iteration 91 — The Beacon Between Three Strikes

Use `atmospheric_crossgrain_pass` on a safely inset sky or smoke mask after the
broad value design is established. It samples color from a blurred copy of the
existing atmosphere, alternates low-opacity oblique wrist arcs at several
widths, and immediately knits each crossing with the native wet badger mop.
The distance-transform guard keeps both deposited paint and the mop footprint
inside the supplied mask. This is a corrective wet-film pass, not a replacement
for designing connected cloud masses.

Run `python scripts/iter91_lightning_beacon.py --width 2160`. Both arms share
the same 2160×3840 sea, traced crest, 540 tapered foam marks, beacon, three
lightning strikes, optics and seeds. The candidate adds 72 mask-safe
cross-grain/mop pairs. In the fixed pre-lightning sky crop, horizontal rib
energy fell from `7.197` to `3.954` (`-45.07%`), high-frequency groove RMS fell
from `5.869` to `4.052` (`-30.95%`), and directional bias improved from `0.534`
to `0.482` (`-9.89%`). Mean sky luma changed only `-0.74`; both full renders
passed the scanline gate. Total paint time rose from `117.82 s` to `124.71 s`
(`+5.84%`, single runs). Two 540×960 candidate renders matched the same
SHA-256 exactly. The native regression independently checks deterministic
pixels, progress order, complete bounded placement, and a visible reduction
in synthetic parallel-rib bias.

The full render and matched 4K sky crop show the middle storm bank changing
from evenly combed stripes into broader wet cloud masses. The pale upper bank
still carries parallel grain, so the pass reduces rather than eliminates the
problem. The lightning is now the dominant failure: constant-width segmented
bolts read as glowing wire, and the lighthouse is a soft black column without
enough architectural planes. Provisional still `4.4/10` versus `4.2` control.
No replay score is claimed for this direct-engine study.

## Next experiments for Iteration 92

1. Replace uniform lightning polylines with pressure-decaying, recursively
   clustered branches. Measure endpoint-angle entropy, width decay and inspect
   a 4K strike macro for repeated wire segments.
2. Build the beacon from connected lit and shadow planes with a readable
   lantern room and wave occlusion. Require a measurable local value hierarchy
   rather than a single dark silhouette.
3. Retain a lighter cross-grain cleanup for the upper pale cloud bank and
   compare the same crop; do not trade remaining ribs for foggy value loss.
4. Add the FFrames first-frame media-decode preflight before the next replay
   study and fail before expensive rendering when source dimensions or
   orientation cannot be decoded.

## Iteration 92 — The Beacon's Last Warning

Use `pressure_branching_lightning_pass` when an energetic sky needs a physical
discharge rather than a constant-width polyline. It builds a deterministic
jagged trunk, decays pressure toward the terminal, recursively grows shorter
and thinner side channels, and grounds independently tapered marks with a thin
continuous channel so acute joins do not open into dotted gaps. The optional
segment callback exposes width, angle and generation for study telemetry.

Run `python scripts/iter92_branching_lightning.py --width 2160`. The retained
candidate reuses Iteration 91's exact cross-grain atmosphere, sea, traced crest,
540 tapered foam marks, beacon, palette, optics and seeds; only the three
lightning constructions change. At 540x960 the unchanged control reproduced
Iteration 91's retained SHA-256 exactly. The branching candidate rendered 54
measured segments with width CV `0.482`, branch-angle entropy `2.717 bits`, and
a terminal/trunk width ratio of `0.257`; two runs reproduced SHA-256
`19406d9e...a0bdc4` exactly. At 2160x3840 it rendered 67 segments, width CV
`0.621`, angle entropy `3.031 bits`, and terminal ratio `0.116`. Paint time was
`126.96 s` versus the retained Iteration 91 control's `124.71 s` (`+1.81%`,
single runs). The scanline gate passed and directional ratios improved from
`8.682 / 6.837` to `8.019 / 4.577` (horizontal / vertical).

The matched full view and 4K lightning crop show a visible change from three
smooth uniform glowing wires to pressure-decaying, asymmetric trees with fine
secondary channels. An initial candidate exposed gaps between tapered trunk
segments; the retained thin scaffold fixes continuity without erasing the
width hierarchy. At 1:1, several overlaid trunk segments still produce pale
lozenge-like thickness knots and some branches terminate too abruptly. The
lighthouse remains the scene's weakest form: a soft black column without a
lantern room or connected lit/shadow planes. Provisional still `4.6/10` versus
`4.4` control. No replay score is claimed for this direct-engine study.

## Next experiments for Iteration 93

1. Build the beacon from connected architectural planes, separating light,
   midtone and shadow with a readable lantern room and wave occlusion. Measure
   local value separation and inspect a 4K focal crop.
2. Replace the lightning trunk's overlapping tapered lozenges with a truly
   variable-width continuous physical stroke or junction-aware cap; preserve
   the terminal ratio below `0.30` and deterministic branch ordering.
3. Apply a lighter cross-grain cleanup to the upper pale cloud bank while
   preserving its value range; compare the same fixed 4K crop.
4. Add the FFrames first-frame media-decode preflight before resuming replay
   work, and award no replay score without a decoded-frame audit and 20-frame
   visual contact sheet.

## Iteration 93 — The Watchtower in the Undertow

Use `architectural_beacon_pass` for a physically painted tapered tower that
needs more information than a soft silhouette. It grounds overlapping mass
segments on one continuous scaffold, lays connected longitudinal light,
midtone and shadow planes, and constructs a projecting deck, enclosed lantern,
three mullions, roof, lamp core and optional two-stage beam. Semantic callbacks
make the plane sequence measurable without exposing implementation randomness.

Run `python scripts/iter93_architectural_beacon.py --width 2160`. Both arms
retain Iteration 92's exact cross-grain storm, traced breaker, 540 tapered foam
marks, recursive lightning, palette, optics and seeds; only the beacon changes.
At 540x960 the soft control reproduced Iteration 92's retained SHA-256 exactly.
The candidate doubled left/right tower value separation from `13.56` to `27.69`
(`+104.1%`) with 17 architectural operations and repeated byte-identically at
SHA-256 `15368e3d...3397bb`. Paint time was effectively flat in the matched
540 runs (`4.07 -> 4.09 s`, `+0.56%`). At 2160x3840, tower-plane separation
rose from `16.06` to `30.57` (`+90.3%`); candidate paint time was `129.70 s`
versus Iteration 92's `126.96 s` (`+2.16%`, single runs). The scanline gate
passed (`7.371 / 4.506`).

The full render and 4K crop show a clear lantern room, deck, roof, mullions and
warm aperture where the control had an ambiguous yellow cap. The wave overlap
still conveys danger without erasing the structure. The improvement remains
study-grade: long broad-wash facets round into three vertical cylinders at 1:1,
the tower base is too blunt, and the roof/deck read as dark bars rather than
crisp masonry. Provisional still `4.8/10` versus `4.6` control. No replay score
is claimed for this direct-engine study.

## Next experiments for Iteration 94

1. Add mask-clipped polygonal masonry planes or straight-edge physical strokes
   so architectural facets stay angular rather than rounding into cylinders;
   retain at least `25` luma levels of plane separation.
2. Taper and occlude the tower base against the water with connected reflected
   color, eliminating the blunt capsule end without losing silhouette clarity.
3. Replace the lightning trunk's overlapping tapered lozenges with a truly
   variable-width continuous channel while keeping terminal ratio below `0.30`.
4. Add the FFrames decode preflight before another replay study; require the
   full decoded-frame audit and 20-frame contact sheet before scoring replay.

## Iteration 94 — The Black Lantern Holds

Call `architectural_beacon_pass(..., crisp_masonry=True)` after the wet tower
planes are established. Three low-load chromatic liner strokes clarify the lit
edge, facet turn and shadow edge without repainting the mass; three unequal
cross-grain water strokes then occlude the lower endpoints so the tower enters
the surf rather than ending as a capsule. This is a restrained finishing pass,
not a substitute for the connected value block-in.

Run `python scripts/iter94_angular_masonry.py --width 2160`. Both arms retain
Iteration 93's exact storm, breaker, foam, recursive lightning, lantern, optics
and seeds. An initial 15-lane and then seven-lane oil-flat experiment was
rejected because visible vertical combing cost up to 38% runtime. The retained
edge-and-waterline construction repeats byte-identically at 540x960 (SHA-256
`8bfa4332...7ddcc`). It keeps tower-plane separation above the declared target
at `26.77` luma levels versus `27.69` control. At 2160x3840 separation is
`28.48` versus `30.57` (`-6.8%`) while lantern/tower contrast is effectively
preserved (`70.89 -> 71.43`). Paint time is `132.32 s` versus `129.70 s`
(`+2.02%`, single runs), and the scanline gate passes (`7.333 / 5.213`).

The full view and 4K crop show a more legible tapered silhouette, a quieter
central facet turn and a water-crossed base. The first 4K attempt used near-
black full-length edges and looked inked; the retained version halves pigment
load, shifts seams into chromatic midtones and stops above the waterline. It is
still not masonry: the body remains softly cylindrical and the long edge marks
are more drawn than naturally discovered. Provisional still `4.9/10` versus
`4.8` control. No replay score is claimed for this direct-engine study.

## Next experiments for Iteration 95

1. Implement a genuinely mask-clipped polygonal oil-plane fill for trapezoids
   and architectural facets; compare edge straightness and interior comb energy
   against the retained wet-wash tower, not against the rejected lane study.
2. Break the tower-water contact with reflected vertical color and foam overlap
   rather than horizontal concealment alone.
3. Replace lightning lozenges with one variable-width continuous channel while
   retaining terminal ratio below `0.30` and deterministic branch topology.
4. Add and test the FFrames first-frame decode preflight before resuming replay
   work; do not score replay without the decoded audit and contact sheet.

## Iteration 95 — The Stone Light Against the Surge

Use `polygonal_oil_plane_pass` when a long trapezoid or architectural facet
must remain angular without being assembled from visible parallel lanes. The
native `Engine.polygonal_oil_plane` operation clips a continuous wet pigment
film to the supplied polygon while retaining physical paint amount, relief,
wet age and later pickup. Broad low-frequency thickness and coverage variation
keeps the film from becoming a sterile bitmap fill. In
`architectural_beacon_pass(..., polygonal_facets=True)`, three overlapping
trapezoids replace the rounded longitudinal washes; staggered surf strokes
occlude the plane ends at the water contact.

Run `python scripts/iter95_polygonal_oil_planes.py --width 2160`. The matched
control is Iteration 94's retained crisp-masonry arm with identical storm,
breaker, foam, lightning, lantern, optics and seeds. Two ribbon-based attempts
were rejected: the first exposed three tapered legs and reduced 540p plane
separation to `19.10`; denser overlap restored separation to `36.54` but left
an unmistakable vertical comb and raised paint time to `6.01 s`. The retained
continuous-film candidate repeats byte-identically at 540x960 (render SHA-256
`efa3ae0d...04af385`). It raises tower-plane separation from `26.77` to
`33.20` (`+24.0%`) while paint time remains within noise (`4.02 -> 3.90 s`,
single final runs). At 2160x3840, separation rises from `28.48` to `30.00`
(`+5.35%`), lantern/tower contrast changes from `71.43` to `70.66` (`-1.08%`),
and paint time improves from `132.32` to `131.89 s` (`-0.33%`, single runs).
The scanline gate passes (`7.329 / 4.689`).

The full render and 4K macro now read as one tapered, planar masonry body rather
than a softly cylindrical tower with drawn-on edges. Subtle underpaint and film
variation survive inside the planes, and the wave still overlaps the lantern
without erasing it. The improvement is real but narrow: the planes remain too
geometrically clean against the violent sea, the base contact still has a faint
horizontal concealment band, and there is no reflected vertical color tying
the tower into the water. Provisional still `5.0/10` versus `4.9` control. No
replay score is claimed for this direct-engine study.

## Next experiments for Iteration 96

1. Break the tower-water contact with mask-clipped vertical reflections and
   irregular foam overlap; remove the remaining horizontal band while keeping
   at least `28` luma levels of 4K tower-plane separation.
2. Add a restrained broken scumble or irregular polygon boundary mode so large
   planes inherit more oil-paint variation without reviving longitudinal combs.
3. Replace lightning lozenges with one variable-width continuous channel while
   retaining terminal ratio below `0.30` and deterministic branch topology.
4. Add and test the FFrames first-frame decode preflight before resuming replay
   work; do not score replay without the decoded audit and contact sheet.

## Iteration 96 — The Last Gate of Day

Run `python scripts/iter96_breaking_water.py --width 2160`. The control and
candidate share one painted surface and identical GGX lighting. After capturing
the control, apply `breaking_water_pass` at each basalt foot. Feed the facet
colors in their original left-to-right order. The pass breaks their reflections
into progressively displaced oil planes, then drags a swell and short foam
marks across the contact. Mirror the impact side independently of the palette.

Long parallel foam arcs looked like contour lines. A second version passed the
540-wide scanline check but failed at 4K (horizontal ratio 31.307 against 22).
The worst bands were in the sun path. Shorter, tilted glints helped both arms.
The first revised foam increased the mean absolute luma jump across the two
cutoffs from 14.62 to 17.71. Raising and varying the two shoulders and shortening
the crest marks brought it down to 12.55 (14.2% below control).

At 2160×3840 the strongest vertical gradient in a ±48 px strip fell within 4 px
of the old edge in 78.4% of sampled columns before and 20.9% after (peaks over
one luma level). Horizontal/vertical scanline ratios went from 14.247/4.778 to
14.852/4.664. The extra 324 operations took 0.88 s after a 58.44 s block-in
in one run. Two 540×960 repeats had identical RGB SHA-256 `a4f61dde…06abc65`.
Native regression tests cover straight-edge interruption, mirrored impact,
reflection order, distant pixels and exact repeatability of pigment and relief.

Append `--storm` to transfer the pass to Iteration 95. Compare with the
polygonal arm of `scripts/iter95_polygonal_oil_planes.py --width 2160`.
All rows above y=3214 stayed byte-identical. Tower separation held at 30.00
(target ≥28), lantern contrast at 70.66 and scanline ratios passed at
7.332/4.688. Wall times of 131.89 s previously and 149.55 s under concurrent
render and test load do not isolate the cost of this change.

At full view the arch sits in the surf and the tower loses its ruler edge.
At 1:1 the sky is too smooth, light leaks beneath the horizon at the bottom
of the sun, the foam has detached dashes and the darkest tower reflection
looks like stacked chips. The warm path leads the eye well but lacks the
larger wave structure of Iteration 95. Provisional arch still 4.6/10 versus
4.2 control and 5.0 for the previous lighthouse. No replay was recorded or
scored for this direct-engine comparison.

## Next experiments for Iteration 97

1. Carry the large wave direction through the small reflections. Compare
   irregular tapered facets and broken scumble against the rectangular chips
   in the lighthouse crop while maintaining tower separation ≥28.
2. Occlude the solar disc with a distant swell and knit the lit arch edge
   into the rock. Check the horizon and rim at 1:1 for leaks and stray dashes.
3. Test first-frame FFrames decoding before a replay study, then audit the
   encoded video and inspect a 20-frame contact sheet.

## Iteration 97 — The Ocean Takes the Fire

Run `python scripts/iter97_lava_tide.py --width 2160` for both arms. Feed
`breaking_water_pass` the local wave slope (dy/dx in image coordinates) to
lay three bent, tapered films per reflected facet on the swell before foaming.
The default still uses the Iteration 96 planes beneath the swell. Reuse their
seeds for each group so the swell and foam paths stay fixed. The comparison
tests the whole treatment, including paint load and layer order.

The first stream looked like a stepped pipe. Broken rock and an irregular
lip helped, but long hot strands passed at 540 and failed at 2160 (vertical
ratios 43.94 and 42.85). Short crosswise strokes of cooling crust interrupted
the comb. Straight pointed reflections looked like slashes, so the retained
marks bow and feather with their thickness.

At 2160×3840, pixels above row 2662 matched exactly. In the reflection crop
(design x 128–319, y 670–858), the share of luma gradient magnitude following
the −0.30 swell rose from 40.0% to 49.7%. Near-axis edges fell from 14.9% to
11.5% and mean red minus blue rose from 30.67 to 36.36. Scanline ratios
passed at 7.164/15.585 and 9.614/15.182. Water took 1.93 and 1.77 s for
205 and 315 operations in overlapping runs. No speedup inferred. At 540×960
the candidate took 0.09–0.12 s versus 0.06 s and repeated exactly in three
runs (RGB SHA-256 `76064332…b7d21056`). Native tests cover pigment and height
repeatability, reversal of reflected slope and unchanged upper foam.

Run `scripts/iter96_breaking_water.py` and `scripts/iter97_lava_tide.py` with
`--width 2160 --storm` in that order for the transfer. At 4K the lighthouse
reflection lost the rectangular stack. Near-axis edges fell from 19.7% to
15.2%, wave-aligned edges rose from 48.9% to 54.0%, and tower separation and
lantern contrast held at 30.00 and 70.66. Rows above 3432 matched.

The fall reads more forcefully than the sun in Iteration 96. At 1:1 the
glints connect to the light source, but some look like polished needles,
the sky shows parallel ribs, and a flat purple wedge survives under the
foam. Provisional still 4.9/10 versus 4.6 control. Direct engine stills
only. No replay recorded or scored.

## Next experiments for Iteration 98

1. Bend the trailing foam glints with the same current. In the positive
   slope regression the reflection reverses, but the final glints still
   bias the composite toward the original diagonal. Test both directions.
2. Break up the opaque swell face with translucent directional scumble,
   checking that the contact stays hidden and the reflected lights survive.
3. Test a first-frame decode through the FFrames director before restarting
   replay studies. Check source agreement and inspect a decoded contact sheet.
