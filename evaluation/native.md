# Native material, compatibility and surface evaluation

Run the bounded suite from the repository root with the public Python/C++17 runtime. Use a fresh directory each time. Node with TypeScript stripping (e.g. Node 24) runs the compact live viewer client. The Python live bridge tests require a loopback socket.

```sh
python3 evaluation/evaluate.py run work/native native
python3 -m unittest discover -s evaluation -p test_native_cases.py -v
```

For the extended suite install the locked viewer dependencies, then run all native cases. The original regression can take substantially longer than the bounded suite. FFrames adapter tests require its documented Rust toolchain and system dependencies. The receipt counts unavailable optional integrations separately.

```sh
npm ci --prefix integrations/web-viewer
python3 evaluation/evaluate.py run work/native-all native-all
```

For a baseline comparison, select the **same suite** in both checkouts and use the baseline and candidate directories with `compare`. Selecting `native-extended` alone runs the public regression, TypeScript viewer tests, live Chromium receipt and locked FFrames tests. The original `paint.py regress` and `--strict-reference` entry points still work.

| Case | What to inspect |
| --- | --- |
| native-material | Per-action ledgers include supplied, wiped, brush and canvas masses. Each component must balance within 0.0003 mg, the rework bench limit. Both receivers must contain more tagged donor after deep contact than shallow contact. Set, wiped and absent controls require zero. |
| native-archive | Loaded pull, dry tail and wet crossing compare decoded pixels to the archived renderer on this host. Stored original PNG drift is descriptive here. The public regression’s strict flag gates stored pixels. |
| native-journal | The original mixed-tool SQLite journal from 0f061e6 reopens with its saved revision. A guarded fork continues the retained knife load. Pixel and statistic expectations come from this host’s current engine. The original and continued databases, previews and decoded differences stay in the receipt. Historical author-run comparisons have separate provenance in [cross-build receipts](../tests/fixtures/recent-journals/README.md). |
| native-tools and native-layers | The root cross-tool and pad tests check inventories, exposed undercoat, clean receivers, checkpoint restore and replay of paired native fields. The pad motion controls allow 3% loss variation and 0.1 µm RMS free-surface difference under refinement. |
| native-fields | Five generated frames retain registered albedo and ground-inclusive datum-relative float32 heights. The generator checks journal and material state around observation, applies the incremental frame and checks each plane against direct native reads. Plane mismatches during reconstruction save both buffers and the first differing byte. Comparing runs gates each plane hash on the same host and flags a cross-host difference for review. |
| native-wire, native-publication and native-client | The committed wire fixtures have exact SHA-256 and round-trip checks. Malformed frames, stale epochs, missing bases, clipped halos, unchanged stamps, live native equality and client resynchronization are exercised by existing tests. The [surface contract](../integrations/web-viewer/SURFACE.md) describes generated height differences across hosts. |
| native-reference | Six held-out lead-white reflectance residuals are rescored from the archived figure readings and predictions. The receipt records scale, medium, mounting and uncertainty. The score describes a dry optical thickness series. Wet transfer on matched primed canvas remains physically unvalidated. |
| native-regression, native-viewer, native-browser and native-fframes | Extended production entry points cover the full archived regression, TypeScript consumers including incremental mesh equality, and available Rust adapter assertions. The optional Chromium receipt compares revision 5 after live patches and reload with direct same-host native fields. Set CHROMIUM to the browser executable if it is outside /usr/bin/chromium. |

Read the case reason and retained command logs on failure. The extended regression passes --failure-evidence to retain completed legacy measurements and the failing workspace on an exception. A completed case is written to the v1 receipt before the next starts. Inputs are identified by repository path and SHA-256 in each case’s inputs.json. Generated studies, the original wire bytes used for verification and replay outputs are retained where applicable. Existing root unittest fixtures can reconstruct their temporary studies from the recorded commit. The negative test changes one byte in a disposable knife frame and checks the failed report, expected/observed digest and retained frame.

## Model limitations

The starter flat recovered zero original trail paint on the 1 mm continuously pressed return, while the lifted return recovered 33.59 native volume units. The compliant blade’s ridge peak varied from 1.60 µm to nearly zero to 1.71 µm over three movement limits. These observations constrain interpretation of the receiving-print and refinement cases. [Pressed return](../outputs/paint-physics/Pressed-return.md) · [Blade convergence](../outputs/paint-physics/Blade-convergence.md)
