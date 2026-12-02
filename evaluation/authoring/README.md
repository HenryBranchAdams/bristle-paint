# Manual agent authoring pilot, v1

Run from the repository root with Python 3.11+, Git, a C++17 compiler, NumPy and Pillow. The explicit tests also use jsonschema. This lane runs on demand and uses no account credentials or model client. The artist can plan individual marks, generate paths procedurally, or use form-aware geometry. The unit of comparison is one newly started artist session on one task.

To test a painting instruction, give fresh artists the same brief, model, blank kit and budget. Change the instruction where an artist normally encounters it. For a discovery test, start at the normal entry point and let the artist choose which references to open. Retain every assignment, its block-in, decisions, final image and journal. Repeat on a different subject. Give a fresh reviewer the brief, anonymized thumbnails and native images. Record the visible reason for each preference or tie. [Whole-painting protocol](Craft-trial.md)

The sealed pilot below supplies Agent-guide.md to every artist. Use it to compare prompts with that guide held fixed. Use the whole-painting protocol to test a changed guide or entry point.

The [matched preview trial](Preview-trial.md) compares painting with standard and native-relief previews while holding the brief and kit fixed. In [the candle prompt study](Prompt-study.md) one author paints the same subject from imagination with two versions of a brief. The [archived quality trials](Quality-trials.md) used whole paintings and native studies to test how well artists resolve quieter forms.

The painting-quality guidance work is closed. Both blinded model reviewers favored the early junction check in three of four pairs. In the later trial, both blinded model reviewers preferred the ordinary finish at native size on both subjects. Keep the current artist workflow, including the early junction check. Consistently strong native-size finish across subjects remains unproven. Reopen this line when a real painting exposes a reproducible defect and there is a specific change worth comparing. [Early junction results](quality-evidence/early-junction/RESULTS.md) · [Stopping report](quality-evidence/native-finish/Results.md)

## Give the artist a task

Run `python3 evaluation/authoring/pilot.py run --help` for task IDs. Choose an original for a new painting, `band-release` for a synthetic guarded revision, or `cutbank-pad` for a revision on saved paint. Each [task](tasks/) pins its source, budget, allowed inputs and rubric.

Supply the exact prompt in the config, the local orchestration as one Python driver, and any utility seed and sampling parameters there. Each invocation creates a new attempt directory before setup. The pilot stages the allowlisted files in its artist subdirectory and initializes a private painting.sqlite. For revision it verifies the starting digest and uses the public fork command. The receipt inventories the staged inputs and checks their hashes again after authoring. For fresh trials use a new artist context with access only to those inputs, its own outputs and tool responses. Treat links in the guide as citations. Keep the checkout, host filesystem, other attempts, network references and coordinator evidence outside the artist session. The local driver runs as a trusted operator on the host; its working directory alone provides no OS access boundary. A remote model may vary even with the same seed.

For a manual original session, use this configuration and run the following in a terminal. The printed directory identifies the active attempt. In another terminal follow its driver.out (`tail -f`) for native responses and open the preview paths returned by observe. The clock runs while you inspect and plan. Send one public serve JSON request per line and finish with `{"op":"quit"}` or EOF.

```sh
A=evaluation/authoring
mkdir -p work
cat > work/manual.json <<'JSON'
{"provenance":"manual-control","provider":"local","model":"human","version":"session-1","sampling":{},"utility_seed":null,"prompt":"Follow the assigned brief and inspect the block-in before reworking a wet join.","journal":"painting.sqlite"}
JSON
python3 "$A/pilot.py" run work/still-life still-life work/manual.json "$A/manual.py"
```

For an agent, set provenance to fresh-authoring and use the actual provider, model and version. Start the local agent through the declared driver and retain its transcript in driver.out or an artist-side file. Pass the staged prompt, task and guide explicitly. Call the staged paint.py for every public tool invocation. It preserves command arguments, errors, standard output, exit status and serve JSONL traffic in calls/. Use serve for interactive stroke/observe/checkpoint loops or revise-stroke for guarded replacement, including explicit native poses. For revision inspect both source and revised heads. Point config.journal to the final journal relative to the artist directory, for example edit/revised.sqlite. Preserve retries within the attempt.

Author time starts at driver launch and ends at exit. The 900 s limit terminates the driver process group. The post-run allowance is 256 author requests, counting each attempted serve input line and each other CLI invocation, including errors and retries. Setup and evaluator capture are outside both counts. The pilot flags overruns. Use local tools only, with a paid external-call budget of zero. When a meter is available the driver writes measured totals in usage.json with tokens and/or cost_usd; missing readings appear as null. The receipt preserves externally reported usage separately from measured elapsed time and counted requests. A hard interruption can leave a partial directory. Keep it in its cohort.

## Run the controlled revision twice

```sh
A=evaluation/authoring
for repeat in 1 2; do
  python3 "$A/pilot.py" run work/band band-release "$A/controls/config.json" "$A/controls/driver.py"
done
python3 "$A/pilot.py" summary work/band
python3 "$A/test_pilot.py" -v
```

These are two independent processes with fresh journals, author directories and opaque review IDs. The fixed driver intentionally issues the same edit in both. The controls test workflow reliability and repeat accounting. The damaged-entrance and interrupted drivers exercise failure paths. To compare prompts or models, predeclare repetitions for each configuration, use the same cohort and task, and change only the intended author configuration. Keep every assigned attempt, including unfinished ones. Summary verifies the receipts and artifact hashes, checks task, guide, harness, budget, engine tree, library and CLI pins, and groups the complete denominator by agent, prompt, driver and config identity. An incompatible cohort returns nonzero. Each group reports the raw outcomes, sample count, completion fraction and descriptive 95% Wilson interval. Deterministic control repetitions provide no stochastic model-quality estimate. Use the shared evaluation runner for a fixed-journal engine comparison. For an exploratory tool-change trial, pin the artist configuration, separate engine groups and expect different generated actions.

## Read a receipt and assign human review

receipt.json and seal.sha256 identify the artist, budget, material checks, revisions returned by observe, retained errors and files. result.json projects an initialized attempt into the shared v1 result schema. A successful standalone observe at an intermediate painted revision establishes that the engine returned that view. Positive pickup establishes paint transfer. Judge the artist’s visual decision from the block-in, the later painting and the reason for the change or preservation.

For the band-release revision, compare unchanged RGB and free-surface cells in the entrance and a lower mean free surface in the tail, with the same settings and initial load. The fixed support makes a decrease there equivalent to lower mean paint thickness. Preserve capture includes an independent public export/measure replay and a reopened native measurement. They must agree on history, kernel, RGB, height and paint amount. Exported studies, SQLite journals, material ZIPs, raw CLI output, any checkpoints and partial files remain in the attempt directory. report.md gives the workflow outcome.

Give each assigned reviewer only a copy of review/<opaque ID>/, with its assignment.json and registered before/after (or final) PNG and float32 height arrays in micrometres. The operator retains the private attempt-to-assignment mapping. Randomize presentation order across author configurations. Record each reviewer's pseudonym, assignment, dimension, observation and judgment in a separate returned copy. Retain ties, divergent judgments and inability to judge. Keep the original assignment sealed. Exact hue matters only where the brief calls for it. Reviewers may request native evidence from the operator for a claimed material operation. More marks or tool changes earn no workflow credit.

## Send two sealed final states to the visual ballot

Use two distinct completed attempts from one cohort. The operator verifies every registered artifact and seal, the selected task, assigned color/height files, initial fixture and budget pins, and the recaptured final state. The bridge uses each study’s own final revision. The two arms must agree on canvas, pitch, datum, renderer and engine identity. Failed, interrupted and partial attempts remain in the private cohort accounting. Output must be a new directory outside the cohort.

From the repository root, with the visual lane’s Node and Chromium prerequisites installed, run the bridge integration test. It creates and seals a new cohort on the current native build. On Cloud, the temporary and Chromium directories must be writable.

```sh
A=evaluation/authoring
D=work/author-review
mkdir -p "$D" "$D/tmp" "$D/config" "$D/cache"
export TMPDIR="$PWD/$D/tmp" XDG_CONFIG_HOME="$PWD/$D/config" XDG_CACHE_HOME="$PWD/$D/cache"
export BRISTLE_CHROMIUM="$(command -v chromium)"
npm ci --prefix integrations/web-viewer
python3 "$A/test_visual_review.py" -v
```

To build a packet from two completed runs of your own, pass their displayed attempt IDs to `visual_review.py COHORT FIRST SECOND OUTPUT`. Recapture requires the same native binary as those receipts. To verify the retained Cloud packet on another host, use its saved [tally verification](evidence/visual-handoff.md) without recapturing.

Give reviewers only `packet/review/`. Its packet.json lists the blinded views and image hashes, and its index.html carries the public task intent. Overview is native unlit sRGB. Detail is a 1:1 target crop (the central half for an original painting). The displaced raking view uses the shipped 640 × 360 WebGL2 profile. The sealed appearance PNG is a separate native measurement; the bridge checks it and the free-surface plane against an independent recapture before rendering. Return a completed copy of ballot.json per reviewer. To record a human round, run the shipped tally:

```sh
python3 evaluation/visual_cases.py tally "$D/packet" "$D/packet/round-1.json" reviewer-1.json
```

Keep reveal.json and comparison.json private during review. The reveal records the randomly assigned candidate side; its evidence list maps baseline then candidate to attempt IDs, assignment IDs, revision digests and verified assets. The initial results.json records zero reviewers. Each rebuild chooses a fresh packet ID and side assignment. Ballots belong to that specific packet.

[Retained controlled packet and tally test](evidence/visual-handoff.md) · [Public visual contract](../VISUAL.md)
