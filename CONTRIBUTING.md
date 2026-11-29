# Contributing

Start with an [open GitHub issue](https://github.com/HenryBranchAdams/bristle-paint/issues?q=is%3Aissue+is%3Aopen) and record its user-visible outcome, non-goals, owner and a testable stop rule. Use the [issue tracker guide](docs/agents/issue-tracker.md) to find or file an issue and the [triage mapping](docs/agents/triage-labels.md) to assign its role. Keep each change small enough to demonstrate one outcome and review independently. The [historical experiment index](outputs/paint-physics/Roadmap.md) records earlier decisions and evidence.

## Start and choose evidence

Check the working tree and run `git fetch origin main` before creating a topic branch from the verified `origin/main`. Record the base SHA and preserve any existing work. Use ignored `work/` directories for scratch output; tracked historical evidence and benchmark inputs stay in place.

The root [AGENTS.md](AGENTS.md) is the repository instruction entry point. The [README](README.md), linked guides and four [optional skills](.agents/skills/) are read on demand; the skills require explicit invocation. From the repository root, discover the current command and case lists:

```sh
python3 paint.py --help
python3 evaluation/evaluate.py list
```

For a fast offline link check (Python 3.10+ and Git only), run:

```sh
python3 tools/check_agent_links.py
python3 -m unittest discover -s tools -p test_agent_links.py -v
```

A pass covers supported relative links and heading anchors in the [entrypoint scope](tools/check_agent_links.py). The check reports skipped targets separately.

Choose the smallest evaluation that can test the issue's stop rule before editing. Use fresh output directories for each run and the same selection in both checkouts when comparing changes.

| Change | Evidence route |
| --- | --- |
| Instructions or documentation | Check changed relative links and run the public commands and examples affected by the edit. Explain any unrun examples. |
| Oil-brush feel or paint texture | `python3 evaluation/evaluate.py oil work/review-oil` on both revisions; [oil review and calibration limits](evaluation/OIL.md). |
| Engine, tool or journal behavior | Select a case from `list` or run `python3 evaluation/evaluate.py run work/review-native native`; [native cases and prerequisites](evaluation/native.md). |
| Renderer or visible surface | [Matched visual review](evaluation/VISUAL.md): freeze actions for engine comparisons, or native color/height for renderer comparisons; hold camera, light and scale fixed. |
| Painting guidance | For a change to what a painter sees, follow [matched artist comparisons](evaluation/authoring/README.md). Compare the affected decision and the finished paintings. |

For a behavior fix, retain a focused regression that distinguishes the old and intended behavior. For physics or renderer changes, retain frozen, matched before/after inputs, native measurements and images, plus the relevant regression and calibration limits. A visual improvement needs a judgment of the paired evidence.

## CI and interpretation

To reproduce smoke or select a manual tier, run both stages in the [CI guide](evaluation/ci/README.md#reproduce). The [workflow](.github/workflows/evaluation.yml) owns the triggers and time limits.

- **Blocking checks:** native invariants, receipt/schema and evidence integrity, command failures and selected repository tests. Report failures and optional capability skips explicitly.
- **Advisory comparisons:** missing or incompatible baselines and companion coverage gaps can leave a lane green without a valid comparison. Timing has no gating threshold. Read `summary.md`, `comparison/report.md` and `checks/checks.md`.
- **Human sign-off:** a successful image capture or a `review` row does not establish visual quality. Record the reviewer and judgment separately. Software WebGL does not establish hardware GPU behavior; calibrated physical claims need their own evidence.

## Hand off the exact patch

Use the [PR template](.github/pull_request_template.md) to link the issue and record the actual base and head SHAs, exact commands, measured outcomes, retained evidence and explicit not-run reasons. Run `git diff --check` against the recorded base. Separate local validation from GitHub CI results. State remaining uncertainty and which stop-rule evidence is still missing.

Have a reviewer start in a fresh context with the issue, this guide, the base/head diff and evidence, without the implementation conversation. The reviewer should verify the head SHA, inspect the changed paths, independently reproduce the focal checks and report findings against that SHA. Any later patch change needs review of the new SHA. Do not report requested reviews, unrun CI, hardware checks or uninspected images as completed.
