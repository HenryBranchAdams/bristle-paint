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

1. From the repository root, run `mkdir -p work/tool-discovery/seed`. Save `fixture.setup` from the comparison receipt as `work/tool-discovery/seed/kit.json`. Create the seed with `python3 paint.py serve work/tool-discovery/seed/passage.sqlite --setup work/tool-discovery/seed/kit.json`, send the two `fixture.actions` in order, then send `{"op":"quit"}`. A newly created journal has its own identity. Match the second action's revision digest to `fixture.revision_id` before copying the journal.
2. For each attempt, check out its recorded `code_revision` in the same checkout. Set `attempt=baseline` for the baseline or `attempt=candidate` for the candidate. Run the following commands from the repository root. Each artist gets a fresh copy of the seed, its own image directory beside the journal, and its own session logs. Start at the opening reply and use the shared brief's 30-request, ten-minute budget. [Public session recorder](../../record.py)

   ```sh
   mkdir -p "work/tool-discovery/$attempt/log"
   cp work/tool-discovery/seed/passage.sqlite "work/tool-discovery/$attempt/passage.sqlite"
   BRISTLE_LOG="work/tool-discovery/$attempt/log" BRISTLE_CLI=paint.py python3 evaluation/authoring/record.py serve "work/tool-discovery/$attempt/passage.sqlite"
   ```

3. Read the [baseline transcript](baseline.jsonl) and the [candidate transcript](candidate.jsonl) as one request or reply per line. Each record retains its original UTF-8 byte count, including the line ending. Paths use `$ATTEMPT` and `$CHECKOUT` for the local directories. The receipts include SHA-256 hashes of the original transcripts and the preserved PNGs.
