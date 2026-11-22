# Last Tack

![Native painting](painting.png)

600 × 300 material pixels at 50 µm. A rust-colored sail crosses the pale slot between a violet headland and the water. The sky and sea were laid with a broad flat. The main sail carries thicker overlapping pulls toward its foot, with thinner broken contact along its left edge. All color in the painting comes from the native ground and native brush actions. The thumbnail and two native patches of the block-in were inspected before the boat was added. The soft hull edge was strengthened after viewing the whole painting.

[Native crop](detail.png) · [Paired passage views](passage.png) · [Action 30 and journal head](context.json) · [Measured wet carry](carry.json) · [Replay verification](verification.json)

## Revision handles

| Revision | Mark |
|---|---|
| 10 | Headland slopes down toward open water |
| 22 | First climbing pull along the leech |
| 29 | Gold charge on the 28 px flat |
| 30 | Wet crossing up the belly of the sail. Revise its pressure or terminal turn to change the light on the sail. |
| 31, 32 | Two successive pulls along the foot and clew from that same charge |
| 41 | Hull sweeps up into a low-pressure edge at the bow |
| 51 | Lower hull plane ties the bow to the stern |
| 57 | Short turned edge on the sunlit leech |
| 59–61 | Wake and reflected water, one load |

The bounded carry measurement marked the paint already in the 98 × 62 passage at revision 29. Revision 30 picked up 38.63 native volume units of that paint. Revisions 31 and 32 deposited 3.57 and 1.98 units from the marked region. They also touched wet paint themselves.

## Reopen, replay and capture

Run from the topic checkout root, with fresh destination filenames. The first command restores the exact SQLite journal including its revision chain. The second group imports the exported actions into a new journal.

```sh
d=paintings/last-tack
gzip -dc "$d/original.sqlite.gz" > original.sqlite
python3 paint.py context original.sqlite --action 30
printf '%s\n' '{"op":"observe","paint_summary":true}' '{"op":"quit"}' | python3 paint.py serve original.sqlite --context

gzip -dc "$d/study.json.gz" > study.json
printf '%s\n' '{"op":"quit"}' | python3 paint.py serve imported.sqlite --study study.json --context
python3 paint.py render study.json replay.png

python3 paint.py relief-replay capture original.sqlite passage-new --journal --after 29 --at 32 --crop 300 140 98 62 --every-ms 85
python3 paint.py relief-replay still passage-new passage-lit.png
python3 paint.py relief-replay capture original.sqlite full-check --journal --after 60 --at 61 --every-ms 10000
```

The published passage includes nine native samples over 318 ms. The evidence panel shows unlit RGB and ground-inclusive height at the opening and each stroke end. All four height views share a linear grayscale from −25 to 190 µm. The full-precision source fields are in `passage/`.

## Run receipt

The mounted checkout was cc4fbcce. A clean HTTPS checkout verified that the requested e5e7748cfe4fad1531e25797adde2fd8bec6afc4 is an ancestor of remote main, which had advanced to 4202e189. The topic branch starts at the requested commit. The ground was exported from a fresh oil-fast session and given a warm paper tone and extra flat widths. Pressure routing and the mapped support were retained. Runtime identity and the finished head digest are in context.json.

Elapsed from topic checkout to finished painting was 3 min 03 s. The bounded native relief capture took 13.4 s. A read-only workspace mount required a temporary checkout. The engine rejected a proposed 5 px liner, so the smallest flat used was 8 px. Observe returned a PNG path, requiring the live driver to reopen at the saved block-in. The raw inspect request returned a request-ID error. Inspection used context, observe, carry and native captures. Serve required decompression of the exported study before import. Cargo and fframes-cargo were absent, so the lit still command above is supplied for a machine with the documented FFrames toolchain.
