# Python type checking

This is a tested integration proposal for [issue #122](https://github.com/HenryBranchAdams/bristle-paint/issues/122), prepared separately from the stable release. It adds a fast check for Python contract mistakes while preserving the existing engine and evaluation workflows.

## Run the check

From the repository root, use an isolated environment:

```sh
python3 -m venv work/typecheck-venv
work/typecheck-venv/bin/python -m pip install -r requirements-typecheck.txt
work/typecheck-venv/bin/ty check --python work/typecheck-venv
```

If uv is already available, the equivalent one-off command is:

```sh
uvx --from ty==1.0.0 ty check
```

The checker is pinned to `ty==1.0.0`. It is a development tool and is not needed to paint, reopen journals or render replays. This integration does not introduce Python packaging or require uv.

## Scope and imports

[ty.toml](../ty.toml) checks these paths by default:

| Path | Purpose |
| --- | --- |
| `paint.py` | Public launcher |
| `engine/` | Active Python engine, journal and discovery code |
| `tools/` | Repository maintenance tools |
| `integrations/web-viewer/live/` | Live publication and its focused tests |
| `integrations/web-viewer/fixtures/` | Viewer fixture generators |

At the recorded base revision, this is 39 Python files. Historical engines in `outputs/`, local work, general benchmarks, root tests and the evaluation suite are outside this initial scope. The benchmark directory is available for import resolution because `paint.py regress` imports `bench/regression.py`; it is not a default check target.

The engine is organized as scripts using bare module imports. The launcher puts `engine/` first on `sys.path`, so `from paint import Session` refers to `engine/paint.py`, not the root launcher. The configuration mirrors that order and provides the live-publication, benchmark and tooling import directories. Keep those paths aligned with the actual launchers instead of suppressing unresolved imports.

The static target is Python 3.12, matching the existing evaluation CI. That choice does not establish a new runtime minimum. The active engine and the scoped viewer Python use standard-library dependencies, so this check needs only Python and ty; it does not build or invoke the native renderer.

## Existing diagnostics and future changes

[ty-baseline.json](../ty-baseline.json) records the 41 existing diagnostics. A normal check suppresses matching entries and fails for new, unmatched diagnostics. No rules are disabled globally, no imports are replaced with `Any`, and no ignore comments are added to runtime code.

These are diagnostics to examine, not a count of confirmed bugs. Representative findings include:

- `measurement.py`: twelve diagnostics arise because the checker cannot distinguish a nested dictionary from other values in heterogeneous metadata. A precise metadata type or separately typed nested dictionary would express the existing structure.
- `paint.py`: dictionary values and a nonempty action sequence have contracts enforced elsewhere but not expressed in their inferred types.
- `publication.py`: paired optional state, a condition-variable predicate and HTTP method signatures need clearer contracts. Inspection did not establish an ordinary public path that constructs the invalid state reported by the optional-value checks.

Prefer accurate annotations, explicit invariants and focused regressions where behavior really changes. Avoid a broad annotation rewrite as part of initial adoption. In particular, `engine/engine.py` includes its own source bytes in `ENGINE_ID`; editing even its annotations changes engine identity. This proposal leaves all existing runtime files untouched.

### Maintain the baseline deliberately

Ty's diagnostic baseline format is still a preview feature. Keep the checker pin and baseline changes together in review. After intentionally fixing diagnostics, regenerate locally, inspect the reduction and run the check again:

```sh
work/typecheck-venv/bin/ty check --python work/typecheck-venv --update-baseline
work/typecheck-venv/bin/ty check --python work/typecheck-venv
git diff -- ty-baseline.json
```

Do not regenerate the baseline automatically in CI or accept added entries merely to make a failing check green. Baseline matching uses diagnostic characteristics; it does not prove that every new problem is distinguishable from old ones. A green check means no unmatched diagnostics in the selected scope, not complete annotations, validated C ABI/buffer dimensions, or correct paint appearance.

## CI proposal

The separate [Python types workflow](../.github/workflows/typecheck.yml) uses Ubuntu 24.04 and Python 3.12, installs the exact checker pin, and runs:

```sh
ty check --output-format github
```

This emits GitHub annotations and retains ty's failing exit status. The workflow never updates the baseline. Relevant PRs and main pushes trigger it; it also supports manual dispatch after adoption. It is not wired into release generation, and the existing evaluation workflow remains unchanged. Adding a workflow does not configure repository branch protection or make a status check required.

## Initial investigation evidence

Measured on December 1, 2026 against main commit [`4230a6f`](https://github.com/HenryBranchAdams/bristle-paint/commit/4230a6fab73ecb77e2160055a5b1e6e308425d2d), using ty 1.0.0 and Python 3.12.16 on Linux. Files were retrieved through the GitHub connector and checked against their Git blob hashes; this was a source snapshot, not a full clone with history or all archived assets.

| Scope | Python files | Diagnostics before baseline |
| --- | ---: | ---: |
| Initial configured scope | 39 | 41: 40 errors, 1 warning |
| Additional evaluation and root tests | 116 | 172 |
| Combined exploratory scan | 155 | 213: 211 errors, 2 warnings |

The wider scan used the same engine ordering plus the benchmark, tooling, root-test, viewer-fixture, evaluation, evaluation/ci and evaluation/authoring import directories. It used NumPy 2.3.5, Pillow 13.0.0 and jsonschema 4.26.0 from the analysis environment, and reported no unresolved imports in its checked files. Those results are exploratory; these packages are not dependencies of the proposed first check. Expand the scope in a separate change with its own dependency and baseline review.

### Validation performed

| Check | Observed result |
| --- | --- |
| Pinned check in an isolated environment containing only ty | Exit 0 with the recorded baseline |
| New incompatible assignment in previously clean `tools/check_agent_links.py` | Exit 1 with a GitHub error annotation |
| New incompatible assignment in already baselined `engine/measurement.py` | Exit 1 with a GitHub error annotation |
| New Python file under `engine/` containing an incompatible assignment | Exit 1 |
| Deliberate incompatible assignment in a temporary `outputs/` file | Excluded; normal check still exits 0 |
| Copy of the source/configuration/baseline in a different directory | Exit 0; no absolute-path baseline dependency |
| Source restored after every temporary probe | Original Git blob hashes preserved |

Five repeated local checks took 0.214, 0.191, 0.186, 0.168 and 0.211 seconds, a median of **0.191 seconds**, excluding installation. These timings describe this small scope on this machine; they are not a comparison against other checkers or a promise about hosted CI time.

Hosted GitHub Actions have not run for this prototype. Full painting, physics and replay evaluations were not run because the proposal changes no runtime or rendering code. The existing native and visual evidence routes remain necessary for future engine changes.

## Upstream references

- [ty 1.0.0 release and production recommendation](https://github.com/astral-sh/ty/releases/tag/1.0.0)
- [Installation](https://docs.astral.sh/ty/installation/)
- [Configuration and source roots](https://docs.astral.sh/ty/reference/configuration/)
- [Diagnostic baselines and preview status](https://docs.astral.sh/ty/suppression/#baselines)
- [Versioning policy](https://docs.astral.sh/ty/reference/versioning/)
