# Local revision receipts

The Codex Cloud Linux shell ran the following at implementation commit `2e3a22dc568db3a6daf7c26dab2876489d751008` on the verified main base `4202e18914bd55f3f8e3530cd7e7ebc17ebc1a44`. The full acceptance archive includes every attempt from that cohort, its inputs, command logs, source and forked journals, available captures, review assignments, shared result and authoring receipt. The summaries describe scripted controls on a synthetic material fixture.

```sh
A=evaluation/authoring
for driver in driver driver damaged-entrance interrupted; do
  python3 "$A/pilot.py" run work/acceptance band-release "$A/controls/config.json" "$A/controls/$driver.py"
done
python3 "$A/pilot.py" summary work/acceptance > work/acceptance-summary.json
```

| Attempt | Control | Workflow | Native evidence |
| --- | --- | --- | --- |
| a2b18bace4b8068454c0 | Guarded lift, first repeat | Complete | Entrance identical. Mean tail height 9.0223 → 8.3193 µm. |
| d5fa6aa4c8aecf39cbd2 | Guarded lift, second repeat | Complete | Same material result from a fresh fork. Separate assignment and logs. |
| bcdbfb1c5fa54e29cf11 | Reduced pressure over the whole stroke | Failed | Tail lowered to 4.3746 µm. Both entrance checks failed. |
| 9cb9fd1f968b60a172b0 | Driver exited with code 3 after inspection | Error | Source and fork survived. The requested revised journal was absent. |

Both positive controls issued three author requests and recorded two inspections. The two captures of each final painting matched on RGB, height and paint amount. For the positive driver, workflow completion was 2/2 (descriptive Wilson 95% interval approximately 0.34–1). The other two drivers each had 0/1 completion. Token and monetary readings are unavailable. Human judgments are pending. The three earlier harness-development probes are archived separately with their original receipts and logs; those probes predate the acceptance cohort.

Verify the distributed archive in a fresh folder. The summary command checks artifact and receipt hashes and uses relative paths after extraction. Historical argv and native response paths refer to the original shell.

```sh
A=evaluation/authoring
mkdir -p work/check-authoring
tar -xzf "$A/evidence/acceptance.tar.gz" -C work/check-authoring
python3 "$A/pilot.py" summary work/check-authoring/acceptance > work/check-authoring/verified.json
cmp "$A/evidence/summary.json" work/check-authoring/verified.json
```
