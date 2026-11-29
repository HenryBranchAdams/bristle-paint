# Making a guarded lift from the opening reply

Two fresh painting agents received the same copy of a 120 × 86 pixel wet passage at revision 2. Each agent had one public `serve` session, 30 requests and ten minutes. The brief named a working crop and a protected neighbor and required one deliberately rejected direct pad load. Both agents reported zero source lookups. The exact brief, setup, two seed actions, starting journal hash and independent readbacks are in the [comparison receipt](comparison.json).

| Attempt | Requests | Rejections | Discovery calls | Discovery reply bytes | All reply bytes | Source lookups | Unintended revisions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 23 | 3 | 11 | 5,317 | 21,985 | 0 | 0 |
| Candidate | 15 | 1 | 5 | 40,519 | 53,581 | 0 | 0 |

Both agents previewed a measurable lift, kept one stroke and received the same revision on retry. Independent readback confirmed the pad charge and the reduction in paint volume inside the requested passage. The brief's protected crop started with zero paint and kept byte-identical RGB, paint amount and free-surface height. Repeating each agent's rejected load on the seed painting preserved both its head and its inventory.

A separate replay of the candidate's blot protected an already-painted part of the same wet band at `[32,36,10,12]`. It retained 9.12984 native volume units. The RGB, amount and free-surface height arrays each matched byte for byte after the stroke was kept.

| Attempt | Before | Chosen preview | Retained native paint volume |
| --- | --- | --- | ---: |
| Baseline | <img src="baseline-before.png" width="152" alt="Target before the lift"> | <img src="baseline-after.png" width="152" alt="Target after the lift"> | 2.79068 |
| Candidate | <img src="candidate-before.png" width="152" alt="Target before the lift"> | <img src="candidate-after.png" width="152" alt="Target after the lift"> | 1.02472 |

The baseline agent previewed the full 120 × 86 panel. The candidate previewed the 38 × 29 working crop. The painting agents' individual observations and any guesses are recorded under `artist_report` in the comparison receipt. Each version had one independent attempt. The counts describe these two sessions.

## Reproduce and inspect

1. Check out the appropriate `code_revision` from the comparison receipt. For a fresh journal, save `fixture.setup` as JSON and run `python3 paint.py serve passage.sqlite --setup kit.json`. Send the two `fixture.actions` in order, then send `{"op":"quit"}`.
2. Copy the resulting journal for each attempt. To retain the wire exchange from the repository root, run `mkdir -p work/trial-log`, then `BRISTLE_LOG=work/trial-log BRISTLE_CLI=paint.py python3 evaluation/authoring/record.py serve passage.sqlite`. Start at the opening reply and use the shared brief's 30-request, ten-minute budget. The recorded fixture gives the expected opening digest. [Public session recorder](../../record.py)
3. Read the [baseline transcript](baseline.jsonl) and the [candidate transcript](candidate.jsonl) as one request or reply per line. Each record retains its original UTF-8 byte count, including the line ending. Paths use `$ATTEMPT` and `$CHECKOUT` for the local directories. The receipts include SHA-256 hashes of the original transcripts and the preserved PNGs.
