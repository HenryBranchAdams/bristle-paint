# Compliant blade convergence

Keep compliant-edge profile version 1. Replacing the moving-front push weight with newly covered area widened the spread of terminal peak heights, weakened the receiver, and reduced pickup during the short reversal. The set-relief spread survived. The experimental rules run in temporary native builds of `knife_contact.inc`; the branch changes only the benchmark and evidence. Release baseline `22d3a12cb9fa5692e81f10e816458cf44620356b`.

## Fixed-bank comparison

The published card prepared the tagged bank and the aged relief at each material pitch, with the same 0.72 movement limit in every run. The wet-bank and set-slope crops have identical starting RGB and float32 height hashes within each pitch. The probe crosses from x20 to x74 in 385 ms, then reverses 8 canvas pixels over 90 ms without lifting. The observation at 385 ms measures the forward pass without splitting the stroke. The receiver uses a separate clean landing. At 100 µm pitch the movement limits of 0.72, 0.54 and 0.36 simulation units correspond to 144, 108 and 72 µm. The 50 µm control doubles canvas and tool pixels at the same physical dimensions, paths and timing. Its bank is separately rasterized.

The released push multiplies the difference in swept coverage at source and destination by its distance-rate term. The trial replaces that product with the positive part of present coverage minus previous coverage, evaluated on the current face. Scrape, release, integer destination reach and ordering stay the same in that trial. Two ablations suppress actual push or actual collection on the compliant probe. Push counts gross displaced pigment and can count a parcel more than once. Held pigment is the tool inventory at the turn, and incremental pickup is the difference between the end and turn counters.

| Pitch | Rule | Step | Forward peak, µm | Front peak x/y | Forward pushed tag | Tag held at turn | Reversal pickup | Receiver tag |
| ---: | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 100 µm | Published | .72 | 1.595 | 81.5 / 69.5 | 21.507 | 34.262 | 0.857 | 24.244 |
| 100 µm | Published | .54 | 0.001 | 80.5 / 69.5 | 19.092 | 27.640 | 0.366 | 21.274 |
| 100 µm | Published | .36 | 1.715 | 81.5 / 69.5 | 19.844 | 18.130 | 0.378 | 16.129 |
| 100 µm | Leading entry | .72 | 8.558 | 81.5 / 69.5 | 33.876 | 21.899 | 0.062 | 17.936 |
| 100 µm | Leading entry | .54 | 1.441 | 81.5 / 69.5 | 35.614 | 18.665 | <0.001 | 16.049 |
| 100 µm | Leading entry | .36 | 1.264 | 81.5 / 88.5 | 31.762 | 12.013 | 0.047 | 11.359 |
| 50 µm | Published | .72 | 3.191 | 81.25 / 69.25 | 22.522 | 36.218 | 0.940 | 25.080 |
| 50 µm | Published | .36 | 1.774 | 81.25 / 85.75 | 22.597 | 21.617 | 0.147 | 18.135 |
| 50 µm | Leading entry | .72 | 14.494 | 81.25 / 69.25 | 52.669 | 29.660 | 0.011 | 21.802 |
| 50 µm | Leading entry | .36 | 10.916 | 80.75 / 69.25 | 37.922 | 16.479 | 0.008 | 14.730 |

Peak positions use cell centers in the original canvas coordinates at both pitches. Transfers are native volumes and the wet bank is fully tagged. The signed relief includes gained and lost volume in the front, two side bands and whole-bank crop for the forward pass, the completed turn and the reversal alone. These regions overlap. In the published 100 µm cases the forward front changed by −0.000080, approximately zero and +0.000568 mm³. Each side lost 0.002960, 0.002480 and 0.001444 mm³ respectively. The front peak was already established at the turn. The return added a local side rise of 0.69–0.84 µm at x73.5/y64.5.

Without push, the front gain disappeared at all three steps. The receiver rose from 34.15 to 37.00 on refinement and the two side bands lost more paint. Without scrape at 0.54, pure displacement still moved 13.49 tagged volume and produced a 0.201 µm front peak. The blade and receiver carried zero. This identifies coupling between redistribution and scrape in the measured sensitivity. It leaves the relative contributions of raster reach, footprint phase and release/collect/push ordering unresolved.

All 14 trials passed the 0.001 native-volume balance threshold and the unloaded set-relief control preserved the initial RGB and height. At each matched step and pitch the loaded spread agreed across rules. At 100 µm, 1,540 sites gained over 1 µm with a mean gain of 6.42–6.50 µm. At 50 µm, 6,160 sites passed the same threshold and mean gain was 6.43–6.50 µm.

![Native blade bank and receiver comparisons](evidence/blade-convergence/native-comparison.png)

Each cell shows the forward bank in raking light, the same bank after reversal, then the receiver in native RGB. The published rake shows narrow crosswise lines even when the front-strip peak nearly disappears. Leading entry leaves sharper isolated bands in the coarse forward sample, with fewer prominent bands and a weaker receiver in the fine sample. Suppressing push largely removes the narrow rake lines and leaves a denser receiver. The aligned looks and signed relief are simulator observations. This panel has no synchronized physical wet-height reference for a real knife mark.

## Public replay and archive

The released public tool captured 59 paired RGB and height samples from the published *Tidal Sill* card study and 55 from the released compliant panel. The compliant journal and study captures matched byte for byte in both manifest and fields. The archived *Tidal Sill* and compliant SQLite journals were read directly and passed integrity checks. The released CLI rejected their historical engine identity with `session belongs to another kernel build; export the gesture document to rerender`. The bundled combined-tool journal captured 38 paired samples through revision 10. [Full measurements and replay hashes](evidence/blade-convergence/measurements.json)

The integration recognizes the original blade-profile runtime at `e9f62f0`. Both genuine saved journals reopened with their original revision digests. On the same host, the original and current runtimes produced identical final RGB, amount, tracer, ground, free-surface height, workability, and ledgers. The paired capture payloads also matched across 59 card and 19 compliant frames. A fork at the compliant panel's retained charge accepted the original final wipe and reached the original head digest. [Archived journal fixture](../../tests/fixtures/pre-sponge-blade-profiles.sqlite.gz)

![Tidal Sill before and after the card passage, from the public native replay](evidence/blade-convergence/tidal-sill-public-replay.png)

If a later rule clears the wet ridge, reversal and receiver checks, the minimum shipping contract is an explicit saved blade contact version that selects the new rule and any changed sampler, with version 1 retaining its current dispatch and sampling. Replay and continuation should select from that saved configuration. No new configuration is needed for this failed trial.

## Swap push and scrape on the moving edge

The ablations above showed that scrape and push affect each other. This trial keeps the same swept footprint, step, receiver reach and request formula at a given state. At each moving sample it lets the compliant edge push before collecting the requested scrape. Deposition stays first, the scraper keeps its original cell order, and stationary collection follows the released order. The rigid card still prepares each bank. At each pitch both arms begin with identical RGB and float height on the wet bank and set control. The set probe and loaded spread match across orderings.

| Native pitch | Movement limit | Released front peak, µm | Push-first front peak, µm | Released print tag | Push-first print tag |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 µm | 0.72 | 1.595 | 1.595 | 24.244 | 11.062 |
| 100 µm | 0.54 | 0.001 | 4.552 | 21.274 | 4.591 |
| 100 µm | 0.36 | 1.715 | 0.206 | 16.129 | 1.873 |
| 50 µm | 0.72 | 3.191 | 4.048 | 25.080 | 11.860 |
| 50 µm | 0.36 | 1.774 | 0.409 | 18.135 | 1.861 |

The push-first edge retains less pigment before turning and delivers 53–90% less to the clean receiver. At the finest movement step its reversal picks up no additional tag at either pitch. Its 100 µm front peak spans 0.21–4.55 µm across movement steps, compared with 0.00–1.71 µm for the released order. At the fine movement step the alternate bank looks smoother in raking light and the receiver fades to a small patch. The trial confirms the importance of ordering for this bank and shows why moving push earlier fails as a convergence fix. Keep the released order. All ten runs conserved paint and tag within 0.001 native volume units. The released journal and exported study matched at all 27 paired RGB and height samples across the advance, reversal and receiver. [Measurements](evidence/blade-order/measurements.json.gz) · [Forward bank and receiver](evidence/blade-order/forward-and-receiver.png) · [Public replay checks](evidence/blade-order/replay.json)

The independent physical comparison still needs synchronized blade pose and force, wet height ahead of the moving blade and at the sides, and the mass carried into a clean receiver. Scalera and colleagues' robot trials repeat knife angle and height conditions on undiluted black tempera. Their setup offers a template for repeatable poses and visually distinct knife marks. The paper reports no pressure feedback. Use measured oil relief and carry to choose between numerical orders. [Scalera et al., §§5–5.1](https://www.mdpi.com/2218-6581/9/1/15)

Reproduce a matched pair using the repository's isolated benchmark:

```sh
for rule in published push-before-scrape; do
  python bench/blade_profiles.py "work/blade-order/$rule" --profile compliant_edge \
    --refine --movement-step .54 --mechanism "$rule"
done
```

## Reproduce

Run from the release-based topic checkout. The benchmark generates the studies, signed relief and native images. Each trial builds an isolated kernel. Python's compiler selection follows the existing engine setup.

```sh
out=work/blade-convergence
case_run() {
  python bench/blade_profiles.py "$out/$1" --profile compliant_edge --refine \
    --movement-step "$2" --mechanism "$3" --pitch-scale "$4"
}
for pair in '72 .72' '54 .54' '36 .36'; do
  set -- $pair
  case_run "published-$1" "$2" published 1
  case_run "leading-$1" "$2" leading-entry 1
  case_run "no-push-$1" "$2" no-push 1
done
case_run no-scrape-54 .54 no-scrape 1
for pair in '72 .72' '36 .36'; do
  set -- $pair
  case_run "published-50um-$1" "$2" published 2
  case_run "leading-50um-$1" "$2" leading-entry 2
done

art=outputs/paint-physics/evidence/blade-profiles/tidal-sill/card.json
printf '{"op":"quit"}\n' | python paint.py serve "$out/tidal-sill.sqlite" --study "$art"
python paint.py relief-replay capture "$out/tidal-sill.sqlite" "$out/tidal-sill-native" \
  --journal --after 31 --every-ms 45
study="$out/published-72/compliant_edge.json"
printf '{"op":"quit"}\n' | python paint.py serve "$out/compliant.sqlite" --study "$study"
python paint.py relief-replay capture "$out/compliant.sqlite" "$out/compliant-native" \
  --journal --after 17 --every-ms 45
python paint.py relief-replay capture "$study" "$out/compliant-study-native" \
  --after 17 --every-ms 45
for file in manifest.json fields.bin; do
  cmp "$out/compliant-native/$file" "$out/compliant-study-native/$file"
done
gzip -dc tests/fixtures/recent-journals/0f061e6.sqlite.gz > "$out/archived-mixed.sqlite"
python paint.py relief-replay capture "$out/archived-mixed.sqlite" "$out/archived-mixed-native" \
  --journal --every-ms 55
python -m unittest discover -s tests
```
