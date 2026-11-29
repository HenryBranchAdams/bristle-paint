# Contributing

Start with an [open GitHub issue](https://github.com/HenryBranchAdams/bristle-paint/issues?q=is%3Aissue+is%3Aopen) and record its user-visible outcome, non-goals, owner and a testable stop rule. Use the [issue tracker guide](docs/agents/issue-tracker.md) to find or file an issue and the [triage mapping](docs/agents/triage-labels.md) to assign its role. Keep each change small enough to demonstrate one outcome and review independently. The [historical experiment index](outputs/paint-physics/Roadmap.md) records earlier decisions and evidence.

## Start and choose evidence

Check the working tree and run `git fetch origin main` before creating a topic branch from the verified `origin/main`. Record the base SHA and preserve any existing work. Use ignored `work/` directories for scratch output; tracked historical evidence and benchmark inputs stay in place.

The root [AGENTS.md](AGENTS.md) is the repository instruction entry point. The [README](README.md), linked guides and four [optional skills](.agents/skills/) are read on demand; the skills require explicit invocation. From the repository root, discover the current command and case lists:

```sh
python3 paint.py --help
python evaluation/evaluate.py list
```

For a fast offline link check (Python 3.10+ and Git only), run:

```sh
python3 tools/check_agent_links.py
python3 -m unittest discover -s tools -p test_agent_links.py -v
```

The [checker's explicit scope](tools/check_agent_links.py) is the three root entry docs, four skill bodies, PR template and evaluation README. It checks relative inline links/images to tracked files or directories and plain ATX (`#`-style) heading anchors, including punctuation removal and duplicate suffixes. It ignores top-level fenced/indented examples, single-line inline code and HTML comments. External and site-root URLs, ignored untracked outputs, and anchors on non-Markdown files report `SKIP`; they are not validated. A missing/untracked target or unmatched supported anchor fails with its source line. Exit 0 means no failures (possibly with skips), 1 means broken links, and 2 means an incomplete check. Reference links, link titles, nested labels, nested/escaped parentheses, multiline links, blockquoted fences, formatted/Setext headings and HTML IDs are unsupported; use the supported subset for checked links. This checks navigation, not instruction freshness or runtime compatibility; discovery stays with the existing [capability tests](tests/test_capabilities.py).

The separate `Agent links` workflow runs on every PR and main push so deleting a linked target outside the entrypoint paths is caught. It installs no dependencies and does not invoke or depend on the engine evaluation job. Existing evaluation path filters and gates are unchanged.

Choose the smallest evaluation that can test the issue's stop rule before editing. Use fresh output directories for each run and the same selection in both checkouts when comparing changes.

| Change | Evidence route |
| --- | --- |
| Instructions or documentation | Check changed relative links and run the documented entrypoints affected by the edit. Explain any unrun examples. |
| Oil-brush feel or paint texture | `python evaluation/evaluate.py oil work/review-oil` on both revisions; [oil review and calibration limits](evaluation/OIL.md). |
| Engine, tool or journal behavior | Select a case from `list` or run `python evaluation/evaluate.py run work/review-native native`; [native cases and prerequisites](evaluation/native.md). |
| Renderer or visible surface | [Matched visual review](evaluation/VISUAL.md): freeze actions for engine comparisons, or native color/height for renderer comparisons; hold camera, light and scale fixed. |
| Painting guidance | [Authoring evaluation](evaluation/authoring/README.md): independent attempts with the same brief, tools and budget. |

For a behavior fix, retain a focused regression that distinguishes the old and intended behavior. For physics or renderer changes, retain frozen, matched before/after inputs, native measurements and images, plus the relevant regression and calibration limits. A visual improvement needs a judgment of the paired evidence.

## CI and interpretation

The [CI guide](evaluation/ci/README.md) gives dependencies, manual tiers and budgets. To reproduce the automatic smoke lane locally, run both commands:

```sh
python evaluation/ci/lane.py smoke work/review-ci
bash evaluation/ci/checks.sh smoke work/review-ci/checks
```

The [workflow path filters](.github/workflows/evaluation.yml) decide whether a PR runs smoke; documentation outside those paths does not trigger it. Manual `full` runs `paint.py regress` through the registry's `native-regression` case in `lane.py`; `checks.sh` adds repository checks, including root unit tests for `full`.

- **Blocking checks:** native invariants, receipt/schema and evidence integrity, command failures and selected repository tests. Report failures and optional capability skips explicitly.
- **Advisory comparisons:** missing or incompatible baselines and companion coverage gaps can leave a lane green without a valid comparison. Timing has no gating threshold. Read `summary.md`, `comparison/report.md` and `checks/checks.md`.
- **Human sign-off:** a successful image capture or a `review` row does not establish visual quality. Record the reviewer and judgment separately. Software WebGL does not establish hardware GPU behavior; calibrated physical claims need their own evidence.

## Hand off the exact patch

Use the PR template to link the issue and record the actual base and head SHAs, exact commands, measured outcomes, retained evidence and explicit not-run reasons. Run `git diff --check` against the recorded base. Separate local validation from GitHub CI results. State remaining uncertainty and which stop-rule evidence is still missing.

Have a reviewer start in a fresh context with the issue, this guide, the base/head diff and evidence, without the implementation conversation. The reviewer should verify the head SHA, inspect the changed paths, independently reproduce the focal checks and report findings against that SHA. Any later patch change needs review of the new SHA. Do not report requested reviews, unrun CI, hardware checks or uninspected images as completed.
