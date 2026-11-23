# Early junction authoring trial

[Results and recommendation](RESULTS.md) · [Protocol and decision rule](SPEC.md) · [Exact shared instructions](baseline.txt) · [Only candidate addition](treatment.txt) · [Preflight](PREFLIGHT.md)

## Reproduce a painting

The attempt folder contains the complete ordered native actions, a receipt and a captured final PNG. The common fixture is generated from the pinned pilot fixture. From the repository root:

```sh
D=evaluation/authoring/quality-evidence/early-junction
mkdir -p work/early-junction-replay
python3 "$D/collect.py" recipe "$D/attempts/h4q9" work/early-junction-replay/painting.json
python3 paint.py render work/early-junction-replay/painting.json work/early-junction-replay/painting.png
cmp work/early-junction-replay/painting.png "$D/attempts/h4q9/finish.png"
```

Each attempt receipt records the assigned prompt and brush journal checks. For a material crop, use `paint.py measure` with the crop recorded in that attempt's receipt or in `review-crops.json`. The replay test is an engineering check. It does not assign an artistic score.

## Read the blinded round

Open the individual pair sheets inside `round/review` with the matching brief in `round/review/briefs.json`. The sheets show the whole at 420 × 320 and matched 160 × 120 details enlarged 2× for inspection. Directly rendered raking views show the same crops with azimuth 245°, elevation 22° and ambient 0.58. The round was generated using the repository visual packet maker. Both reviewers used the same packet with no condition labels, author notes or shared ballots. The two reports are model judgments.

The two original ballots are in `round/ballots`. The randomized side mapping in `round/reveal.json` is separate. After review, reproduce the tally with:

```sh
python3 "$D/tally.py" "$D/round" "$D/attempts" work/early-junction-replay/tally.json \
  "$D/round/ballots/reader-1.json" "$D/round/ballots/reader-2.json"
```
