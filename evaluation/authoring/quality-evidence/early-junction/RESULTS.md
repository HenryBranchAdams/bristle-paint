# Results

**Adopt provisionally.** Add the early junction check to the default painting guidance. Both blinded model reviewers preferred the candidate in three of the four pairs. It won both breakwater pairs and one glove pair, with all eight paintings completed within budget and no recurring serious loss on the candidate side. The other glove pair went to the baseline. [Frozen decision rule](SPEC.md) · [Raw ballots](round/ballots) · [Tally and reasons](round/results.json)

| Pair | Brief | Reader 1 | Reader 2 | Unanimous result | What drove the overall decisions |
| --- | --- | --- | --- | --- | --- |
| [001](round/review/pair-001.png) | Breakwater 1 | Right | Right | Candidate | The spray spreads around the foot of a weighty stone. The baseline has a strong diagonal, and a break in the candidate's cloud banks drew attention. |
| [002](round/review/pair-002.png) | Glove 1 | Right | Right | Baseline | The rolled cuff and bent fingers hang naturally from the glazed rim in the baseline. The candidate's broad, stepped shadow weakens the contact and competes with the glove. |
| [003](round/review/pair-003.png) | Glove 2 | Left | Left | Candidate | The palm interrupts the rim and carries weight into the hanging fingers. Both reviewers flagged the baseline's hooked cuff and disconnected-looking tips as a serious loss of the glove's gesture. |
| [004](round/review/pair-004.png) | Breakwater 2 | Right | Right | Candidate | The stone's mass and the rising swell read together. One reviewer preferred the baseline's local foam wrap despite choosing the candidate overall. |

The two original ballots report serious loss as side flags with a reason. The tally maps true flags to the corresponding side, and retains the original responses. All four overall decisions were unanimous. There were disagreements on individual dimensions, including edges in pair 004 and defects in pair 001.

## Attempts and effort

All eight attempts closed within the 720-second window. The ceiling was 270 edits and 22 read or preview requests per session. Edit counts below are attempted requests admitted to the engine, and stroke counts are accepted native strokes. Limit denials are shown separately. Two baseline authors reached the cap and recorded an omitted optional accent. Each still submitted a finished painting. There were zero infrastructure retries and zero native protocol errors. Wall time includes model work, tool waits and recorder overhead. Model token costs were unavailable.

| Brief / repeat | Condition | Painting | Edits | Strokes | Reads | Seconds | Limit denials | Replay |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| rail / 1 | Baseline | [Back in the Morning](attempts/h4q9/receipt.json) | 268 | 143 | 12 | 404.9 | 0 | Exact |
| rail / 1 | Candidate | [Back at Six](attempts/m6t2/receipt.json) | 266 | 113 | 13 | 344.6 | 0 | Exact |
| breakwater / 1 | Baseline | [Where the Swell Turns](attempts/w7k3/receipt.json) | 270 | 176 | 9 | 323.5 | 1 | Exact |
| breakwater / 1 | Candidate | [Sounding the End Stone](attempts/f8d5/receipt.json) | 264 | 184 | 15 | 396.0 | 0 | Exact |
| rail / 2 | Baseline | [Where It Was Left](attempts/n3p6/receipt.json) | 270 | 133 | 5 | 299.1 | 1 | Exact |
| rail / 2 | Candidate | [The Next Shift](attempts/v5s8/receipt.json) | 266 | 132 | 16 | 380.4 | 0 | Exact |
| breakwater / 2 | Baseline | [First Stone](attempts/c2j7/receipt.json) | 270 | 164 | 11 | 297.7 | 0 | Exact |
| breakwater / 2 | Candidate | [The First Stone](attempts/r9x4/receipt.json) | 268 | 170 | 9 | 302.2 | 0 | Exact |

The candidate used a median of 14 read requests and 362.5 seconds, compared with 10 read requests and 311.3 seconds in the baseline. The four runs per condition leave substantial variation in effort. The baseline median was 153.5 strokes and 270 edits. The candidate median was 151 strokes and 266 edits.

## Replay and protected regions

Each painting passed the pilot's independent journal reopen versus exported measurement check for RGB, paint amount and free surface. Each portable action recipe also reproduced its captured whole PNG byte for byte on the study build while making the reviewer views. All eight staged prompts, briefs and common tool cards matched their declared hashes. Every author recorded an observed block-in. Each candidate recorded matched whole and crop views across an early pass of four or five strokes.

| Candidate | Early pass | Strokes | Immediate changed guard cells, RGB / amount / height | Changed after later painting, RGB / amount / height |
| --- | --- | ---: | ---: | ---: |
| Back at Six | 106 → 121 | 5 | 663 / 717 / 714 | 2646 / 2757 / 2758 |
| Sounding the End Stone | 44 → 56 | 4 | 0 / 0 / 0 | 3716 / 3724 / 3724 |
| The Next Shift | 79 → 93 | 5 | 761 / 884 / 883 | 2584 / 2585 / 2585 |
| The First Stone | 56 → 67 | 5 | 125 / 200 / 200 | 2775 / 2775 / 2775 |

Only *Sounding the End Stone* kept its nominated guard pixel-exact during the early pass. Later painting changed all four guards. These counts register the affected cells and do not establish visible damage. The baseline had no required early guard. The protected check and the artistic vote answer different questions.

## Limits

Eight fresh Codex author contexts and two fresh Codex reviewer contexts used the shared workspace. Author sessions had the same inherited model and reasoning settings, with no overrides. The interface does not expose token usage, exact serving snapshots or sampling seeds. Separation depended on the prompt and staged directories. The reviewers were models and no human ballot is represented. The two briefs, small canvas, one kit and four pairs limit transfer to other subjects or working scales.

Authors chose independent compositions and gestures. The comparison tests the instruction as a workflow, which includes its cost and effect on author decisions. It cannot isolate the effect of the individual correction from those decisions. The baseline already asks authors to inspect overlaps and compare final corrections. The treatment adds an explicit wrong reading, a single visual cue, a bounded test and a matched early recheck. The results support adding that small step to the guide. They do not establish general superiority or a target for paint thickness.
