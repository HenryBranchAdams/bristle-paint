# Evaluation CI

PRs and pushes to main touching the paths in
`.github/workflows/evaluation.yml` run the smoke lane. This includes registry,
fixture, schema, engine, renderer, integration and workflow changes.
Documentation-only changes outside those paths skip it. Ordinary jobs use
read-only contents access. Only the npm download cache is reused, keyed by the
lockfile and runner platform. Results always start in a fresh directory.

| Selection | Registry and repository coverage | Planning budget (time / raw evidence) |
| --- | --- | --- |
| smoke (default) | Native mass gate and appearance capture, harness and policy tests, live Python/Node, viewer tests and build | 10 min / 10 MiB |
| advisory (manual) | Smoke plus three render repetitions, median and range in seconds | 12 min / 12 MiB |
| companions (manual) | Native RGB/height reconstruction, mixed-tool visual capture, optional Chrome recovery, compact serial performance, backing registration and scripted authoring checks | 18 min / 30 MiB |
| full (manual) | All registered cases, optional Chrome and Cargo, root unit tests, public regress, backing registration and scripted authoring checks | 77 min / 150 MiB |
| failure-drill (manual) | Mass with an impossible zero bound in this process only. Expected red job with ledger and reason | 3 min / 2 MiB |

Times and sizes are planning budgets. The workflow bounds the collection and
check steps separately and reserves time for artifact upload. The artifact
expires after 14 days. A cancelled runner or killed host may prevent upload.
A partially written receipt or missing summary means incomplete. Consult
`checks/checks.md` and the individual logs for commands that timed out or failed.
CPU is the public default. A missing Cargo driver or Chromium produces explicit
optional skips for its cases. A present but broken driver yields an error. The
hosted full lane uses Ubuntu 22.04, whose x264 library exports the ABI 163 symbol
required by the pinned Linux FFmpeg archive. It verifies that symbol and builds
the locked release executable before evaluating paintings. Its release directory
goes on PATH for CPU stills and movies. The relief case records system setup,
Cargo build and public still timings separately, with a 120-second still budget.
It decodes the PNG and checks the final sample, dimensions, ground identity
and Studio finish against the native capture. The raw receipt is `relief/2.stdout`.
The manual lanes use software WebGL when Chromium is available. Independent review
of a visual packet and hardware GPU checks use the separate workflows in the
[visual guide](../VISUAL.md) and [viewer guide](../../integrations/web-viewer/README.md).
No paid authoring, scheduled performance comparisons or timing thresholds are enabled.

## Reproduce

Use Python 3.12, Git, a C++ compiler, Node 22+, npm and GNU timeout.
From the repository root on Linux, activate a Python 3.12 virtual environment
so the shell checks' `python` uses the same dependencies. Choose a fresh output
directory each time.

```sh
python3 -m pip install 'jsonschema>=4.18,<5' numpy Pillow
TIER=smoke
python3 evaluation/ci/lane.py "$TIER" work/ci
bash evaluation/ci/checks.sh "$TIER" work/ci/checks
python3 evaluation/ci/history.py report
```

For `companions` or `full` with Chrome evidence, prepare the locked viewer and set both browser variables before running the commands:

```sh
npm --prefix integrations/web-viewer ci --no-audit --no-fund
npm --prefix integrations/web-viewer run build -- --mode receipt
export CHROMIUM="$(command -v google-chrome || command -v chromium)"
export BRISTLE_CHROMIUM="$CHROMIUM" BRISTLE_VIEWER_PREPARED=1
```

The authoring checks run a pinned scripted cohort, including failed and interrupted
attempts and a synthetic tally control. The backing registration check retains
manufactured known-height, independent-grid, mask and timing controls.
Independently judged paintings and calibrated physical comparisons require separate evidence.

The job summary links to the whole artifact. Extract it and open
`summary.md`, then `comparison/report.md` for the before/after images.
The summary records installed NumPy, Pillow and jsonschema distribution versions
from the lane's Python process, using local metadata without importing those
packages or making network requests. Missing or unreadable metadata is explicit
and informational; workload
checks still decide failures. The existing `candidate/result.json` environment
records that process's Python version and executable. These summary fields do not
change receipt schemas or comparison compatibility.
Native stdout, stderr, matched PNG/height data, source/build manifests and
every completed timing sample live under candidate/ and baseline/. A visual
review row means capture succeeded and awaits human judgment. Missing baselines,
different workloads, framing or environments are listed as incomparable. They
cannot support a timing or quality claim. Receipt/schema or evidence errors
and failed native invariants block. No jobs update a baseline.

For failure evidence run `python3 evaluation/ci/lane.py failure-drill work/red`
and verify the expected exit 1 and `python3 evaluation/ci/verify_drill.py work/red`.
Only explicit dispatch selects this red workflow job.
For an optional skip run full on a system without Cargo. On the same host as
a retained timing baseline, changing OMP_NUM_THREADS for an advisory run
exercises the v1 environment mismatch. Use controlled, idle, matching hosts
for timing interpretation. CPU load is uncontrolled in the normal workflow.

## Select and propose a reviewed baseline

The index in history/index.json selects an immutable directory containing the
actual v1 receipt and each hash-checked file it references. The seed is a
proposal captured from clean #13 main. Its review is part of the integration
PR. Old records remain in Git after CI artifacts expire. Limit each new
record to 4 MiB. For larger corpora, arrange durable versioned storage before
promotion. Do not commit general CI output.

1. Run the complete milestone from a clean, identified commit. Inspect the
   downloaded pair and native evidence, check framing/fixture manifests and
   verify the intended quality profile and performance environment. Record any
   unassessed visual rubric explicitly.
2. In a topic checkout prepare a new record. Supply the real rationale and
   describe engine, fixture/rubric and tolerance changes separately. The
   proposal copies verified artifacts, records the superseded ID, and selects
   the proposed ID in the same diff. Merging this diff after human review is
   the promotion decision. No workflow writes this index.
3. Review both records and `history.py report` in the PR. Inspect metrics only
   within groups sharing the full environment, case manifest and quality profile.
   Retain the previous record. To roll back, review a change to the selected
   pointer, or use the explicit baseline override for a local comparison.

```sh
python3 evaluation/evaluate.py run work/proposal milestone
python3 evaluation/ci/history.py propose work/proposal --name crossing-v2 \
  --profile native-crossing-1x --rationale 'Explain the review decision' \
  --changes 'Engine: ... Fixture/rubric: ... Tolerance: ...'
python3 evaluation/ci/lane.py smoke work/inspect-old --baseline crossing-v1
```

The selected baseline covers the initial crossing workload. The manual
companion lanes retain their own receipts and report missing baselines until
compatible references are reviewed. [Controlled performance evidence](../performance.md)
and [opt-in authoring receipts](../authoring/README.md) are independently reproducible.
