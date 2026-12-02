# Crossing evaluation

For daily changes to the studio flat, run `python3 evaluation/evaluate.py oil work/oil-review` in a fresh directory. The single contact sheet puts the sparse and full filmed endings beside the third cobalt pull and the lemon rind. Add `--study` to compare release timing, opacity and carry across all four registered flicks and trace where the brush deposited paint. [Oil review, requirements and reference results](OIL.md)

Three oil texture studies measure where a loaded flat leaves its last paint, how much streak detail survives a wet crossing, and how a raised ridge catches a moving light. Each includes matched images and a replay command. [Flat brush lift](evidence/flat-lift/README.md) · [Wet Blend streaks](evidence/rebelle-blend/strands/README.md) · [Fresh Oil highlights](../outputs/paint-physics/Fresh-oil-transition.md)

From the repository root, use Python 3, Git and the usual native engine prerequisites. Choose fresh output directories. The runner preserves stdout, stderr, PNGs and completed repetitions in the case folder, including after errors.

```sh
python3 evaluation/evaluate.py list
python3 evaluation/evaluate.py run work/reference milestone
python3 evaluation/evaluate.py run work/candidate milestone
python3 evaluation/evaluate.py compare work/reference work/candidate work/comparison
python3 -m unittest discover -s evaluation
```

To compare commits, run the suite in each checkout containing this harness, then supply both absolute receipt directories. Choose a saved reviewed run as the reference to compare with a quality baseline. The comparison embeds both receipts and links both images. A visual pass confirms capture. Inspect the paired images to judge appearance. Median render seconds are descriptive and have no gating threshold.

Choose a case ID or tier from `list`. The default smoke suite runs mass and appearance. See [native evaluation](native.md) for the native prerequisites. Each original crossing subprocess has a 120-second budget (three subprocesses for performance, two for relief). Performance uses fresh processes against a warm native library. Timing includes native replay and PNG encoding/writing. The compiler version is the available host compiler. Prebuilt kernels may have been compiled elsewhere. Binary hashes identify the selected library. CPU load and frequency are uncontrolled.

Extend registry.json and the adapter in evaluate.py together. The pinned fixture includes seed, calibration, ground, tool settings and actions. SHA-256 over the canonical case and shared registry metadata identifies its declared meaning. result.schema.json defines v1 run receipts. Compare requires retained artifacts, since it verifies their hashes. Missing baselines, changed workloads and command errors return nonzero.

## Automated checks and the authoring pilot

To reproduce the automated checks, use the dependencies and both stages in the [CI guide](ci/README.md#reproduce).

For a change to painter instructions, choose a matched artist comparison in the [authoring guide](authoring/README.md). For a changed tool-discovery reply, compare the requests the artists made and their resulting paint. See the [original discovery investigation](../outputs/paint-physics/Agent-tool-discovery.md) and the [matched public sessions](authoring/evidence/tool-discovery/README.md).

## Shared v1 extension points

For compare and its tests install the Python package `jsonschema>=4.18`. Listing the registry uses the standard library. The default crossing run also uses the native engine. Check the linked guides for prerequisites of other cases. Each registry case has a stable id and an optional adapter (defaults to id). Reuse an adapter with a new case ID, or register a new adapter in ADAPTERS, implement its execution and comparison, and test its success payload in read_receipt. A declared optional integration can report a capability skip. A required missing capability, failed invocation or unknown adapter records an error. Syntax, schema and completion errors leave a diagnostic in the fresh comparison directory.

The appearance adapter uses a single public measurement export. The ZIP retains native framing metadata, appearance.png and the registered float32 free-surface plane in micrometres. The extracted render.png and free_surface_um.npy are compared byte-for-byte at identical crop, canvas, revision, pitch and datum. A changed payload prompts visual review. Each comparison lists checked paths relative to each run, expected and observed SHA-256 values (null for missing files). Legacy PNG-only receipts have a different appearance manifest.

renderer_build records the participating source hashes and binary identity. Native rendering uses the bound native library and Python sources. The relief adapter records its Rust sources, Cargo.toml, toolchain declaration, Cargo.lock, resolved Cargo driver and, when Cargo reports it, the executed release binary. Null means inapplicable or unavailable. The lock identifies selected dependencies, not the compiler that built a cached executable.

To exercise distinct engines with a clean baseline worktree, run these commands from the topic branch. The detached baseline commit adds only the same harness to the historical tree.

```sh
topic=$(git rev-parse HEAD)
git worktree add --detach ../crossing-old cc4fbcc
git -C ../crossing-old checkout "$topic" -- evaluation
git -C ../crossing-old commit -m "Apply identical evaluation harness to historical engine"
python3 ../crossing-old/evaluation/evaluate.py run ../crossing-old/work/reference milestone
python3 evaluation/evaluate.py run work/proposed milestone
python3 evaluation/evaluate.py compare ../crossing-old/work/reference work/proposed work/engine-comparison
```

For matched engine and browser-renderer comparisons, the visual-corpus selector captures registered intermediate and final states. The visual review guide includes the two comparison commands, controls, ballots and retained milestone evidence. [Visual review guide](VISUAL.md)
