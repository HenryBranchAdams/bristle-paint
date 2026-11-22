# Crossing evaluation

From the repository root, use Python 3, Git and the usual native engine prerequisites. Choose fresh output directories. The runner preserves stdout, stderr, PNGs and completed repetitions in the case folder, including after errors.

```sh
python evaluation/evaluate.py list
python evaluation/evaluate.py run work/reference milestone
python evaluation/evaluate.py run work/candidate milestone
python evaluation/evaluate.py compare work/reference work/candidate work/comparison
python -m unittest discover -s evaluation
```

To compare commits, run the suite in each checkout containing this harness, then supply both absolute receipt directories. Choose a saved reviewed run as the reference to compare with a quality baseline. The comparison embeds both receipts and links both images. A visual pass confirms capture. Inspect the paired images to judge appearance. Median render seconds are descriptive and have no gating threshold.

The default smoke suite runs mass and appearance. Select a case ID or tier from list, milestone for all three native cases, or full to add optional FFrames relief. Each subprocess has a 120-second budget (three subprocesses for performance, two for relief). Performance uses fresh processes against a warm native library. Timing includes native replay and PNG encoding/writing. The compiler version is the available host compiler. Prebuilt kernels may have been compiled elsewhere. Binary hashes identify the selected library. CPU load and frequency are uncontrolled.

Extend registry.json and the adapter in evaluate.py together. The pinned fixture includes seed, calibration, ground, tool settings and actions. SHA-256 over the canonical case and shared registry metadata identifies its declared meaning. result.schema.json defines v1 run receipts. Compare requires retained artifacts, since it verifies their hashes. Missing baselines, changed workloads and command errors return nonzero. Native and visual coverage extend under #14 and #15, performance under #16. CI and original authoring follow under #17 and #18.
