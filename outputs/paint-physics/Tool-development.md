# Knife and pad integration

This is the shared interface for the first native [knife](https://github.com/HenryBranchAdams/bristle-paint/issues/2) and [pad](https://github.com/HenryBranchAdams/bristle-paint/issues/3). Both branches can implement contact against this interface while the coordination thread builds dispatch and material transfer.

## Public action contract

- Save an optional `tools` map alongside `brushes`. For each name save `kind` (`knife` or `pad`), `width` along the tool axis, `depth` across it and `capacity` in native paint volume. Width, depth and positions use saved material pixels. Names are unique across both maps. The first behavior for each kind is tied to the engine identity.
- Use `{"op":"stroke","tool":"knife","points":[...]}` or the corresponding pad name. Poses retain `[ms,x,y,pressure,angle_deg,lean?]`, top-left origin, clockwise angle along the width axis, shortest angular interpolation and normalized pressure. Zero pressure releases contact. For the knife, flat face is lean zero and increasing absolute lean presents an edge. The pad may use signed lean to bias contact. A one-pose action can dab. A timed stationary hold can continue transferring paint.
- Knife loading uses `{"op":"load","tool":"knife","color":"#c5a183","amount":0.6}`. Amount is a fraction of capacity. Replace and `mode:"topup"` use the same order as brush loading. An optional `tracer` tags the supplied volume. The pad starts clean and acquires paint through contact. `{"op":"wipe","tool":"pad","fraction":1}` cleans the tool into disposal. Canvas wiping is a pad stroke. Existing brush actions and the default brush keep their saved meanings.
- Expose named retained capacity, volume and donor in observations. Balance supplied paint and donor against canvas, both kinds of live stores and disposal. Count direct redistribution separately from pickup and release. Journal actions and saved configuration reconstruct tool state from the start, including through an older or unavailable disk checkpoint. Same-build disk checkpoints serialize the retained mixtures. Verified journal replay reconstructs them when no matching checkpoint exists. RGB and free-surface height must be read together from the same in-progress sample.

## Native ownership

Coordination owns `engine/engine.py`, `engine/paint.py`, serialization, observation, and shared `bristle.cpp` dispatch and material helpers. Knife owns `engine/src/knife_contact.inc` and knife tests, study and recipe. Pad owns `engine/src/pad_contact.inc` and pad tests, study and recipe. The two includes live inside `Engine`. Ask coordination before changing a shared file. Keep temporary build adapters out of the tool PRs.

The native entry points are `void knife_contact(WetTool &tool, const WetToolStep &step)` and `void pad_contact(WetTool &tool, const WetToolStep &step)`. `WetTool` has `double width, depth, capacity` and `RidgeFlow::Mixture retained` in native volume. `WetToolStep` has `Pose previous, pose`, `double time` (absolute native seconds), `double elapsed_ms, distance` for this advance and `bool touchdown`. The shared sampler calls at positive-pressure touchdown and positive-pressure advances. Native x, y, width, depth and distance use simulation length units. Per-cell requests below are native volume. Read `canvas`, `w`, `h`, `cell_area`, and `free_surface_um(cell)` to plan contact.

- `tool_collect(tool, x, y, volume, time)` transfers accessible wet paint into the finite tool capacity and returns the volume transferred.
- `tool_release(tool, x, y, volume, time)` places up to that retained volume on the upper canvas and returns the volume placed.
- `tool_push(x, y, target_x, target_y, volume, time)` moves accessible wet paint within the canvas and returns the volume moved. Invalid targets leave the source alone.

Keep writes behind these helpers so the tools share layer order, workability, optical and height state, and material accounting. Work from the top down and stop at a fixed layer. A contact can revisit accessible paint without inheriting the flat's active-pass protection. Compare a short continuous reversal against a lift and a modest step refinement. Treat coefficients as qualitative until measured. Run the project's brush regression and native replay checks before merging a shared change.

## Parallel development

| Issue | Cloud thread | Branch |
| --- | --- | --- |
| [#2 Painting knife](https://github.com/HenryBranchAdams/bristle-paint/issues/2) | [Painting knife](codex://threads/6b0350e4-8d8c-83ea-aca2-ee2e0abcb0e3) | [`tools/painting-knife`](https://github.com/HenryBranchAdams/bristle-paint/tree/tools/painting-knife) |
| [#3 Canvas-wiping pad](https://github.com/HenryBranchAdams/bristle-paint/issues/3) | [Canvas-wiping pad](codex://threads/6b0350eb-2958-83ea-a3bf-6eb5178ab0eb) | [`tools/canvas-wiping-pad`](https://github.com/HenryBranchAdams/bristle-paint/tree/tools/canvas-wiping-pad) |

Coordination shares the native foundation from `tools/shared-wet-tools`. Each development branch can add and test its contact include independently. The combined study will exercise tool switching against one journal.


## First milestone integration review

The production engine and the knife and pad regressions landed together at [0f061e6](https://github.com/HenryBranchAdams/bristle-paint/commit/0f061e6c029e077fecc6db6ed83a16004805ed0d). The pad cloud branch’s final commit labeled the four comparison views. The final knife cloud commit added an independent rendering of the same panel, which is linked below. The main study keeps the clip made on the combined kernel. The separate cloud workspaces shared the established contract and both supplied tests for retention, workability, and native replay.

The Linux knife workspace reported one channel level of drift at seven pixels against the stored wet-crossing reference. Its same-host archived comparison matched. The strict stored-reference suite passed on the combined kernel on Apple Silicon. This is a platform-specific observation. [Cloud knife replay](https://github.com/HenryBranchAdams/bristle-paint/blob/07a583465eec142affebe986d0be90ab5f7add0e/outputs/paint-physics/evidence/painting-knife/panel-fframes.mp4) · [Combined native replay and material evidence](Knife-pad-integration.md)


## Remaining roadmap

The active work started from [22d3a12](https://github.com/HenryBranchAdams/bristle-paint/commit/22d3a12). The coordination checkout owns production configuration, journal compatibility, acceptance on `main` and roadmap updates. Material branches can test separate mechanisms in parallel. Review overlapping brush-kernel changes together before adopting either one.

| Work | Cloud chat | Working branch |
| --- | --- | --- |
| Successive pulls, depleted tracks and lift | [Bristle Paint · depletion, mark variety and lift](codex://threads/6b036fc5-e2ac-83e9-bd5f-95bec55210d5) | `roadmap/depletion-lift` |
| Still-pressed reversal and carried prints | [Bristle Paint · still-pressed wet blending](codex://threads/6b036fe0-7bf0-83ea-aab2-962a49d250d7) | `roadmap/pressed-blending` |
| Virtual knife sweep, ridge and carry | [Bristle Paint · blade ridge and carry convergence](codex://threads/6b036fe7-1d4c-83e8-861d-2dd0d45400fc) | `roadmap/blade-convergence` |
| Prepared support, optics and registered measurements | [Bristle Paint · prepared ground, optics and physical validation](codex://threads/6b036fd9-724c-83e9-a904-32badd05e0d6) | `roadmap/physical-validation` |
| Evaluation runner and first end-to-end comparison | [Bristle Paint #13 · evaluation foundation](codex://threads/6b036ffe-5058-83ea-999e-224448b060c6) | `roadmap/evaluation-foundation` |

The evaluation foundation landed at [926faf9](https://github.com/HenryBranchAdams/bristle-paint/commit/926faf9). The follow-on branches use its [v1 contract](../../evaluation/README.md#shared-v1-extension-points).

| Issue | Cloud chat | Working branch |
| --- | --- | --- |
| #14 Native correctness and replay | [Bristle Paint #14 · native correctness and replay](codex://threads/6b037369-cd60-83ea-a461-67bb1504a0fa) | `roadmap/eval-native` |
| #15 Matched visual evidence | [Bristle Paint #15 · matched visual evidence](codex://threads/6b037358-f82c-83ea-a062-0087dc3130f7) | `roadmap/eval-visual` |
| #16 Performance workloads | [Bristle Paint #16 · comparable performance workloads](codex://threads/6b037361-f7a8-83e8-9ed3-3d28db1dc0f0) | `roadmap/eval-performance` |
| #17 CI and baseline history | [Bristle Paint #17 · evaluation CI and baseline history](codex://threads/6b037371-36d8-83e9-84be-29a900fb10ea) | `roadmap/eval-ci` |
| #18 Opt-in authoring evaluation | [Bristle Paint #18 · authoring evaluation pilot](codex://threads/6b037561-4f04-83ea-a327-a3c0104c30f5) | `roadmap/eval-authoring` |

The [blind authoring and revision trial](codex://threads/6b0374ef-6ef8-83e9-9261-7ecfa84c10df) used the public guide and oil-fast build at `e5e7748`. The artist painted *Last Tack* from a blank canvas, then revised the sail lift after feedback. The initial journal, guarded edit and same-host journal/study replay are on main. [Painting and evidence](../../paintings/last-tack/README.md)

All eleven branches in this round were reviewed. The four material branches supplied bounded studies, including [terminal lean](Depletion-terminal-lean.md), [pressed reversal](Pressed-clearance.md), [blade convergence](Blade-convergence.md) and [physical registration](Physical-validation.md). The terminal-lean integration includes a correction to isolate the comparison library. The visual branch's large comparison archive remains linked at its pinned cloud commit. The native, performance, CI and authoring branches are integrated. Their technical outcomes and independent review status are recorded on the [roadmap](Roadmap.md#evaluation-and-release-checks).

## Appearance and material refinements

| Issue | Cloud chat | Integrated branch |
| --- | --- | --- |
| [#23 Prepared ground](https://github.com/HenryBranchAdams/bristle-paint/issues/23) | [Registered prepared-ground audit](codex://threads/6b039f98-d250-83e9-9221-3775280f50c4?hostId=durable) | `codex/23-prepared-ground-audit` |
| [#24 Subsequent pulls](https://github.com/HenryBranchAdams/bristle-paint/issues/24) | [Tip supply and pressure fill](codex://threads/6b039f92-4328-83e9-a2c0-9ef0b139e0ed?hostId=durable) | `issue-24-contact-delivery` |
| [#27 Commercial comparison protocol](https://github.com/HenryBranchAdams/bristle-paint/issues/27) | [Matched Bristle ground and layer order](codex://threads/6b03982a-043c-83e9-a667-0c3fe95da0da?hostId=durable) | `codex/issue-27-controlled-pairs` |

## Agent painting craft

| Issue | Cloud chat | Integrated branch |
| --- | --- | --- |
| [#30 Tool discovery](https://github.com/HenryBranchAdams/bristle-paint/issues/30) | [Agent tool and technique map](codex://threads/6b03b12d-5eb4-83ea-a720-ab05d50200cf?hostId=durable) | `authoring/tool-map` |
| [#31 Oil references](https://github.com/HenryBranchAdams/bristle-paint/issues/31) | [Museum-backed oil reference atlas](codex://threads/6b03b135-1284-83e9-8f09-cc6329a5b0dd?hostId=durable) | `authoring/oil-reference-atlas` |
| [#32 Finish workflow](https://github.com/HenryBranchAdams/bristle-paint/issues/32) | [Finishing and revision workflow](codex://threads/6b03b127-0c3c-83e9-858e-b26c37e100f9?hostId=durable) | `authoring/finish-workflow` |

The coordinator checked the CLI and live route, completed the atlas with public-domain museum previews and verified the finish guide's observation request. The independent artist comparisons use the frozen [#33 trial](https://github.com/HenryBranchAdams/bristle-paint/issues/33).

## Earlier cloud work

| Issue | Cloud thread | Working branch |
| --- | --- | --- |
| [#4 Blade profiles](https://github.com/HenryBranchAdams/bristle-paint/issues/4) | [Blade profiles and clearance](codex://threads/6b035846-8ba0-83ea-8619-c2a83ef980e0) | `tools/blade-profiles` |
| [#5 Porous sponge](https://github.com/HenryBranchAdams/bristle-paint/issues/5) | [Porous sponge contact](codex://threads/6b03584d-9438-83ea-9406-cfc22bdb50c5) | `tools/porous-sponge` |
| [#6 Brush profiles](https://github.com/HenryBranchAdams/bristle-paint/issues/6) | [Mechanically distinct flats](codex://threads/6b035856-4aec-83ea-ae42-1077969030f0) | `tools/brush-profiles` |

The branches use `0e5252c` as their common base. Blade and sponge work share the existing wet-tool storage and transfer. Brush profiles extend the current width-based configuration with opt-in contact differences. Coordination owns the shared bindings, serialized settings, compatibility checks and combined replay. Review changes to the native dispatch and Python schema together before merging. Compare the original tool and brush in their unchanged configurations, including the journal written by the first combined runtime.


## Tool-family release

The combined build keeps the original brush, knife and pad paths and adds the tested opt-in profiles and sponge. It carries the four implementation receipts together.

- [Blade profiles](Blade-profiles.md) from [the blade cloud branch at 73836b4](https://github.com/HenryBranchAdams/bristle-paint/commit/73836b4). Time-aware firm support gives the same deposit after an explicit wait or an equally long raised-brush action. The stable comparison is even spreading and gross displacement. Fine terminal ridge height remains sensitive to sampling.
- [Porous sponge](Porous-sponge.md) from [the sponge cloud branch at 947c405](https://github.com/HenryBranchAdams/bristle-paint/commit/947c405). The combined branch adds FFrames replays of the matched dab and drag study and the windward bank passage.
- [Brush profiles](Brush-profiles.md) from [the brush cloud branch at 768c3a2](https://github.com/HenryBranchAdams/bristle-paint/commit/768c3a2). The combined branch includes the standard-library test fix and renders the headland passage from the archived paired fields.
- [Native surface format](../../integrations/web-viewer/SURFACE.md) from [the format cloud branch at 923ae18](https://github.com/HenryBranchAdams/bristle-paint/commit/923ae18). Its committed fixture gives the browser and FFrames the same payloads even across native platforms.

On Apple Silicon, kernel `e93051ff085ad0e7` passed the strict 56-group regression. The exact prior runtime matched the mixed-tool journal, its retained-knife continuation, and the 51-action *Cutbank at Dusk* native state. Thirty-three focused tests covered tool choice, combined contact, checkpoint restoration, replay and the snapshot contract. The combined crossing exercises a card, firm sparse brush, sponge, wiping pad and compliant edge on one patch of wet paint, with every stroke changing its registered RGB and height.

## Interactive viewer work

| Issue | Cloud thread | Branch |
| --- | --- | --- |
| [#10 Surface contract](https://github.com/HenryBranchAdams/bristle-paint/issues/10) | [Native surface contract](codex://threads/6b035b75-4030-83e9-b1a7-c15c864360e5) | `tools/native-surface-contract` |
| [#11 Browser surface](https://github.com/HenryBranchAdams/bristle-paint/issues/11) | [Native browser surface](codex://threads/6b035d0c-3068-83ea-9f84-dd77179a40c4) | `tools/browser-surface-viewer` |
| [#12 Live publication](https://github.com/HenryBranchAdams/bristle-paint/issues/12) | [Live painting publication](codex://threads/6b035d05-5c20-83ea-a5f5-b7f6c027b0e5) | `tools/live-surface-publication` |

The two consumers began against v1 at `78398e1`. The renderer owns decoding and applying wire frames in TypeScript. The bridge owns transport, delivery and observation of committed session state. Coordination checks both against the same native fixture before linking them in the live demo.


The [viewer at bdd714e](https://github.com/HenryBranchAdams/bristle-paint/commit/bdd714e)
and the [live bridge at 2dafde0](https://github.com/HenryBranchAdams/bristle-paint/commit/2dafde0)
were integrated into one production build. The static fixture and live
session modes share the frame decoder, camera, lighting and controls.
The combined acceptance run used the exact shared wire bytes in the
browser and FFrames. It advanced a real session through the compact tool
sequence and a settling wait, reconnected, and checked final browser
payload equality. [Viewer receipt](../../integrations/web-viewer/README.md#apple-silicon-acceptance) ·
[Live receipt](../../integrations/web-viewer/live/README.md#combined-build-on-apple-silicon)
