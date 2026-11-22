# Porous sponge

[Issue #5](https://github.com/HenryBranchAdams/bristle-paint/issues/5) · [Working branch](https://github.com/HenryBranchAdams/bristle-paint/tree/tools/porous-sponge)

## Contact study

![Native color plate with pressure and angle dabs, a curved drag, raised ground, wet pickup and carry](evidence/porous-sponge/panel-albedo.png)

- **Top.** Green dabs at pressure .31 and .87, a separate .87 dab turned 90°, and a 320 ms drag that turns and feathers out. The light dab released 10.822 native volume units and the compressed dab released 79.077. The 90° control rotates the same cavities.
- **Middle.** The blue strip was allowed to set for 150 s. A clean sponge dab at x = 84 removed zero measurable paint. On the right, a separate .31 green print on flat ground released 10.822 units. Repeating the pose over a 34 µm raised strip released 12.629. Ground is synthetic and the pitch is 50 µm.
- **Bottom.** A clean sponge dab removed 98.607 units from the wet blue strip and retained the same tagged volume. The later receiver gained 56.630 net tagged units. Cleaning discarded the 41.977 units left in the sponge. The final clean dab on the right left the bare receiver unchanged.

[Before contact](evidence/porous-sponge/panel-before.png) · [Same end state under raking light](evidence/porous-sponge/panel-rake.png) · [Per-action paint ledger](evidence/porous-sponge/panel-material.json)

![At matched loads, the pad leaves a soft blue blot and the sponge leaves a broken blue mark](evidence/porous-sponge/pad-comparison.png)

Both tools measured 44 × 26 px with 155 units of capacity, carried the same blue pigment, and dabbed at pressure .87 on the same bare ground. The pad started with 108.654 tagged units after lifting from a wet donor. The sponge started with 108.500 tagged units from a direct load. The sponge released 67.504 units against the pad’s 2.767. The comparison establishes a deposition advantage for this dab and loading range. The pad still provided the broader, softer lift on the donor strip. [Matched control ledger](evidence/porous-sponge/pad-comparison-material.json)

## Windward bank

![Windward bank at its native 600 by 300 pixels, with broken green foliage along the near bank](evidence/porous-sponge/headland.png)

The flat lays in the pale sky, blue water and dark headland. A 33 × 22 px sponge carries the foliage color along the near ridge at upper left. Short turns follow overlapping clumps. Two small final dabs break the lit edge as it recedes. The sky and water keep their flat marks. [Block-in at the same scale](evidence/porous-sponge/headland-block-in.png) · [Painting ledger](evidence/porous-sponge/headland-material.json)

## Recipe

Save a named entry in the study’s `tools` map.

```json
{"sponge":{"kind":"sponge","width":44,"depth":26,"capacity":155,"pattern_seed":1438}}
```

Load with `{"op":"load","tool":"sponge","color":"#456438","amount":0.82}`. Give journal edits the usual request IDs. Use a single pose at .3 pressure for interrupted coverage. Increase pressure toward .85 for a broader bearing area, or turn the tool between dabs to carry the same pore geometry into a different orientation. For a short shaped edge, keep contact through a few poses and ease pressure toward the end. The panel uses a 64 px path at .32–.64 pressure. At the headland scale, use lower fills and several 15–45 px gestures to group foliage without leaving equal isolated impressions.

Check what remains with `{"op":"inventory","tool":"sponge"}`. A fractional load replaces the previous mixture by default. Use `"mode":"topup"` to keep and mix what is already in the tool. Use `{"op":"wipe","tool":"sponge","fraction":1}` before a clean lift or when the carried color should go to disposal.

## Verification and handoff

- The saved `pattern_seed` is an unsigned 32-bit integer. Omission saves seed 1 for sponges. Knife, pad and unnamed brush actions keep their settings and dispatch. The native test checks a translated and a 90° rotated deposit, a different seed, refined sampling along the drag, finite loading and cleaning, and amount integration after repeated overlapping dabs.
- The tagged and total ledgers each record supply, live retention, canvas and disposal. The acceptance tolerance on the isolated panel is 0.003 native volume units per action. The maximum tagged error was 5.42 × 10⁻⁷ and the total error was below the six-decimal reporting precision. In the painting the maximum total error was 0.00427 units, of which 0.00422 was already present in the flat block-in. The maximum tagged error there was below 5.5 × 10⁻⁸.
- Study and journal captures match byte for byte. The journal reproduces RGB, amount, tagged paint, free-surface height and tool inventory. A same-build checkpoint restores the carried mixture. The seed is reconstructed from saved configuration before applying the checkpoint.
- All eight sponge tests, four knife tests, five pad tests and the native relief replay test passed. The branch’s full brush and journal regression passed. All three archived images matched the current build pixel for pixel on this host. The stored wet-crossing reference showed the same one-channel-level difference at seven pixels for both the archived and current builds.
- The pre-sponge fixture was written on the exact branch base, `0e5252cf3bade37b58910f03823953a48f0dafdd`. It mixes default flat actions with named knife and pad actions. On the same Linux host, the archived build and sponge build gave identical decoded RGB, amount and tracer hashes, stats and revision digest from that journal. The history admission for this base retains its original root and applies only to its existing tool kinds and schema.
- The prepared FFrames input covers revisions 7–19 with 15 native color and height samples, including three dabs and the continuous drag. Native fields were captured on Linux x86-64 with GCC 14.2.0, engine `fab4dce03fb9a8cddd49080e9ef76d299279d9776ce046ca78b54b376eea5cdc` and native kernel `352c130966f82d5e`. The renderer exited at the prerequisite check because the cloud checkout has FFmpeg but no Cargo driver. The packed capture is ready for the local FFrames runtime. [Capture manifest](evidence/porous-sponge/native/manifest.json) · [Packed fields](evidence/porous-sponge/native/fields.bin)

```sh
python3 bench/porous_sponge.py work/sponge-panel
python3 bench/porous_sponge.py work/sponge-pad --pad-control
python3 bench/porous_sponge.py work/sponge-painting --painting
python3 tests/test_porous_sponge.py
python3 tests/test_painting_knife.py
python3 tests/test_canvas_wiping_pad.py
python3 tests/test_relief_replay.py
python3 paint.py regress --output work/sponge-regression.json
python3 paint.py relief-replay capture work/sponge-panel/study.json work/sponge-native \
  --after 7 --at 19 --every-ms 32 --crop 10 10 305 48
python3 paint.py relief-replay render work/sponge-native work/sponge-replay.mp4 \
  --cpu --fps 30 --speed .25 --hold 1.5
python3 paint.py relief-replay still work/sponge-native work/sponge-relief.png --cpu
python3 paint.py relief-replay still work/sponge-native work/sponge-flat.png --cpu --flat
```

For the current batch, the packed-field SHA-256 is `ce5cb423bea17297de9aed40e3bb321d83f5cd37f5d6bd12735cc32477c22108`. The raking light plate was produced by the engine directly from the panel’s native state.

## Integration and limits

The sponge owns `engine/src/sponge_contact.inc`. It uses native kind 2 and the shared finite mixture and transport. Coordination should reconcile `engine/engine.py`, `engine/paint.py` and `engine/src/bristle.cpp` with the blade- and brush-profile branches. The blade also extends `engine/src/wet_tools.hpp`; retain both profile parameters and seed in the combined binding. `engine/src/wet_tool_engine.inc` wires the new dispatch and uses the layered placement path only for sponge releases. There is no checkpoint layout change. The knife and pad contact includes are untouched.

The contact model has one compressible profile and a finite, well-mixed store. Cavities have several scales and keep their positions in local coordinates. Strong bearing sites can release paint while weaker contacts and clean sites can collect. Pickup and later release can both occur while dragging through wet paint. The profile uses free-surface relief relative to the saved datum and caps its contribution. The contact geometry uses angle and pressure. When the store fills within one step, pickup can favor sites visited earlier in that step. The fitted coefficients are qualitative and the model leaves out elastic history, per-pore storage, and pigment or binder separation.
