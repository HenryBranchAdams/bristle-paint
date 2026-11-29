# What makes the depleted tail look pale?

The third pull's pale parallel bands persist in the unlit native color and in the flat FFrames still. Surface shading changes the appearance of the prepared ground and the contrast of the bands, but it is unnecessary for the bands to appear. Inside the fixed tail region, 89.84% of sites hold positive paint thinner than 1 µm and 5.93% are bare. The first pull retains almost twice the tail volume in the corresponding region. This comparison rules out 3D lighting and relief as the sole source of the pattern on this case. It cannot separate the causes of the native deposition pattern or establish how the simulator's film optics compare to a physical paint sample. [Agreed scope](https://github.com/HenryBranchAdams/bristle-paint/issues/24#issuecomment-7250204565)

## Frozen case and region

Use the prepared-support light/gentle 50 µm case at ordinary movement sampling with zero added pause, one 0.20 charge of tagged blue and a 0.20 peak command. The first pull is the loaded control from that same charge. Revisions 2 and 4 are the first and third stroke ends. The public replay's decoded full RGB matches the archived 0 ms case at all sites despite the kernel ID change. [Successive-pull study](Successive-pull-pause.md) · [Capture and measurement receipt](evidence/depleted-tail/receipt.json)

The region was fixed from the recorded path before viewing the results. It takes the final brush width of travel before the lift endpoint at x=268, with the historical 41-site body band centered on the gesture. Rectangles are top-left x, y, width, height, with right and bottom bounds exclusive. The terminal pressure release starts at x=254.716. The earlier ~93% positive submicron figure refers to the stroke **body** at x in [76, 208), which stops before this tail ROI.

| Native sites | First pull (208, 30, 60, 41) | Third pull (208, 230, 60, 41) |
| --- | ---: | ---: |
| Bare | 157 (6.38%) | 146 (5.93%) |
| Positive, below 1 µm | 1,952 (79.35%) | 2,210 (89.84%) |
| At least 1 µm | 351 (14.27%) | 104 (4.23%) |
| Mean / peak depth (µm) | 0.430 / 6.264 | 0.230 / 3.081 |
| Net retained volume (native units) | 1.653192 | 0.882596 |
| Net retained volume (mm³) | 0.00264511 | 0.00141215 |
| Brush stock after pull, total / tip (native units) | 524.088 / 78.865 | 513.147 / 65.159 |

Both regions were bare immediately before their respective pulls. Bins use native paint amount × 40 µm per depth unit. Independently subtracting the colocated ground from the free surface agrees within 0.000004 µm. Net volume sums the before-to-after difference over 0.05 × 0.05 mm sites. The tracer plane confirms all net paint in each ROI is tagged, and the retained brush inventory is tagged. There is no separate receiver print in this selected history, and the common tag cannot distinguish paint briefly picked back up from paint carried in the initial charge.

## Same-site color and relief

Compare each native RGB site to its own unpainted value in revision 0. All 146 truly bare third-pull sites match the ground exactly. Of the 2,210 positive submicron sites, 436 also match the ground exactly at 8-bit precision. The median largest RGB channel change is five codes in this bin and 41 codes for the sites at or above 1 µm. Brightness alone would miss some of the paint. Every ROI column has some paint, but the maps show bare sites near the lift and stronger tracks within the submicron film.

The FFrames pair uses the same revision-4 sample, top-down camera, raking profile, 315° azimuth, 23° elevation and 464 × 400 output from canvas crop (184, 200, 116, 100). The direct visual check shows the pale bands in both stills. The relief toggle changes 93,624 of 185,600 output sites by at least three RGB codes in one channel across the whole still. It flattens both the support and paint, so that delta includes prepared-ground relief. The corresponding first-pull crop is (184, 0, 116, 100). Native detail images are nearest-neighbor enlargements of unlit RGB at the same crop. Coverage maps show just the measured ROI, with beige for bare, blue for positive below 1 µm and navy for at least 1 µm. The scalar thickness maps use a linear beige-to-navy ramp from 0 to 3 µm and clip above that range for display.

The stills, native details, maps, measurement bundles, journal, and packed capture are regenerated under ignored `work/tail24/`. The receipt records their fingerprints for the reviewed run.

## Reproduce from the repository root

Use Python 3.13 with NumPy, Pillow and jsonschema, the native C++ build, and the [FFrames relief adapter](../../integrations/fframes/README.md). Activate that Python environment first. Use a fresh output folder. This runs the existing public measurement, inventory, render and relief entry points on one case. The receipt reducer only reads their saved artifacts.

```sh
mkdir -p work/tail24
d=work/tail24
PYTHONPATH=engine:bench python3 - <<'PY'
from pathlib import Path
from successive_pull_pause import CHARGE_AND_PRESSURE, SAMPLINGS, gesture, oil_fast, regrid, study, write_study

charge, pressure = CHARGE_AND_PRESSURE["light"]
doc, _ = study(charge, "prepared")
oil_fast(doc)
doc["actions"] = [doc["actions"][0], *(gesture(a, pressure) for a in doc["actions"][1:4])]
write_study(Path("work/tail24/study.json"), regrid(doc, SAMPLINGS["50um"][0]))
PY
cat > "$d/roi.json" <<'EOF_ROI'
{"tail_xywh":[208,230,60,41],"first_pull_xywh":[208,30,60,41],"basis":"Last brush width of recorded centerline travel, from lift endpoint x=268 back 60 native sites, with the historical body band translated to each centerline (y=250/50 +/-20). Right bound exclusive. The pressure release starts at x=254.716. The earlier ~93% was measured in x=[76,208), not here."}
EOF_ROI
shasum -a 256 "$d/study.json" "$d/roi.json" > "$d/preflight.sha256"

python3 paint.py measure "$d/study.json" "$d/bare.zip" --at 0
python3 paint.py measure "$d/study.json" "$d/first.zip" --at 2
python3 paint.py measure "$d/study.json" "$d/before-third.zip" --at 3
python3 paint.py measure "$d/study.json" "$d/final.zip" --at 4
python3 paint.py inventory "$d/study.json" --brush flat --at 2 > "$d/first-stock.json"
python3 paint.py inventory "$d/study.json" --brush flat --at 4 > "$d/final-stock.json"
python3 paint.py render "$d/study.json" "$d/full.png"
printf '%s\n' '{"op":"quit"}' | python3 paint.py serve "$d/study.sqlite" --study "$d/study.json" > "$d/journal.jsonl"
python3 paint.py relief-replay capture "$d/study.json" "$d/capture" --at 4 --crop 184 0 116 300 --every-ms 100
python3 paint.py relief-replay capture "$d/study.sqlite" "$d/journal-capture" --journal --at 4 --crop 184 0 116 300 --every-ms 100
cmp "$d/capture/manifest.json" "$d/journal-capture/manifest.json"
cmp "$d/capture/fields.bin" "$d/journal-capture/fields.bin"
shasum -a 256 -c "$d/preflight.sha256"

still() {
  output=$1
  shift
  python3 paint.py relief-replay still "$d/capture" "$d/$output.png" \
    --long-edge 464 --cpu --profile raking-v1 --light 315 23 --tilt 0 "$@" > "$d/$output.json"
}
still tail-relief --at 4 --crop 0 200 116 100
still tail-flat --at 4 --crop 0 200 116 100 --flat
still first-relief --at 2 --crop 0 0 116 100
PYTHONPATH=tests python3 outputs/paint-physics/evidence/depleted-tail/reduce.py "$d"
```

Compare `work/tail24/receipt.json` with the committed receipt. The SQLite file hash identifies the actual local journal, and may vary across environments. The revision chain and native image and height fields are the replay checks. The reducer checks the stored sample hashes, equality of the two captures, agreement of captured heights with the measurement planes, same-site ground registration, and matching FFrames settings.

## Local validation

A fresh rerun of the reproduction block matched every reported measurement and every recorded hash except the SQLite container. The manifest, fields, measurement ZIPs, and stills matched byte-for-byte. The seven native-surface tests and eleven agent-link tests passed. The existing relief replay registration test passed. Its separate video round-trip test reached the decode step, where the local FFmpeg lacks `zscale`. This diagnostic uses PNG stills.

## Can thin-film pressure make a useful broken tail?

Keep oil-fast. On the fixed third pull, retaining 1 µm of wet paint in each source column before pressure redistribution exposes real gaps and removes much of the dot pattern. It leaves a run of pale parallel tracks. The same rule barely affects a saved painting passage and changes how much the loaded control can push. The registered scumble option adds a few taller peaks on prepared cotton, but combining the two does not restore substantial interrupted tracks. This is a bench result for [#24](https://github.com/HenryBranchAdams/bristle-paint/issues/24).

The first two pulls remain unchanged. On the third, compare stock pressure and transfer, the existing scumble transfer, the 1 µm source-film floor, and both together. Each arm starts with matching native RGB and material/height planes, the complete statistics dictionary, and identical hair and brush inventories. The floor caps an outgoing pressure parcel at the wet depth present above 1 µm. It leaves direct brush demand and pickup rules in place. The 1 µm value comes from the earlier retained-film trial. It is an empirical bound. [Pressure source control](Track-takeover.md#count-where-pressure-moves-the-paint) · [Scumble transfer](Wipe-delivery.md#let-the-lightly-supplied-tip-print-on-local-rises)

| Third-pull region | Sampling | Bare, stock → floor | At least 1 µm, stock → floor | Net paint, stock → floor (mm³) |
| --- | --- | ---: | ---: | ---: |
| Prepared straight lift | 50 µm | 5.93% → 38.94% | 4.23% → 5.81% | 0.001412 → 0.001445 |
| Prepared straight lift | Half movement step | 1.10% → 39.80% | 2.97% → 5.89% | 0.001381 → 0.001445 |
| Prepared straight lift | 25 µm | 14.59% → 40.01% | 5.07% → 5.60% | 0.001419 → 0.001429 |
| Smooth curved lift | 50 µm | 23.99% → 53.70% | 3.43% → 3.88% | 0.001479 → 0.001535 |
| Smooth curved lift | Half movement step | 4.67% → 35.98% | 2.72% → 3.34% | 0.001440 → 0.001509 |
| Smooth curved lift | 25 µm | 42.23% → 53.67% | 4.02% → 4.45% | 0.001499 → 0.001542 |

The smooth control uses a different finishing arc, roll and small lean. The measured regions are fixed rectangles in the native field and scaled with the material grid. In the prepared tail, the standard arm moves enough paint into lower sites to leave a positive submicron film across 89.84% of the sampled region. The floor leaves 55.24% in that interval. Gross tagged paint printed by the whole third pull stays within 0.25% of stock across all three samplings. Within the fixed 50 µm tail region, net paint rises from 0.001412 to 0.001445 mm³ (+2.33%). Neither arm reaches 5 µm inside the measured tail at any sampling. Scumble with the floor reaches 5 µm on 0.20–0.33% of the prepared sites. Those sites raise the observed local peak to 11.91–15.26 µm and the whole band still looks pale. The difference in bare area between the two samplings of the smooth turn shows that gap counts remain sampling-sensitive. [Prepared tail, unlit above 18° native rake](evidence/depleted-tail/transport-prepared.png) · [Smooth turn at matched scale](evidence/depleted-tail/transport-smooth.png)

The loaded first pull retains complete 1 µm body coverage. With the floor its gross pressure displacement falls from 58.05 to 41.79 native units at 50 µm. At 25 µm the highest rise in the loaded crop falls from 96.83 to 85.17 µm. For the archived wet crossing, tagged blue on the next two prints changes from 20.289 / 7.259 to 20.295 / 7.256 units at 50 µm. Across all three samplings, the floor alone changes tagged pickup at the crossing and tagged paint printed on each receiver by less than 0.07%. This comparison measures the pigment delivered. Gross pressure redistribution still changes. The set copy has zero tagged pickup, deposit and displacement. The bench checks total and tagged ledgers after each measured action.

Three saved reflections in *Last Tack* use one charge and include a reversal. Their whole 600 × 300 finish was pixel-identical with the floor on the measured passage at either movement step. The combined arm changed six whole-image sites by at least five codes at ordinary movement and five at half steps in the unlit native view. The area near the boat and its reflection reads the same at painting size, and no new substantial track appears in the native crops. The current stop rule requires that a candidate help the painting passage; the additional uncovered area on two coupons does not clear that gate. A narrower next test should hold loaded behavior fixed and isolate a very light finish. In the saved *Buffer Beam* journal, a 94% wipe and a 0.26 dark-grey load precede three pulls at peak command pressures 0.32, 0.24 and 0.17. At the third pull, revision 7515, the saved brush reports an incoming fill of 0.179806. A trial selecting the 1 µm floor once at entry, only for peak command pressure at most 0.20 and incoming fill at most 0.25, preserves the preceding two pulls. It also keeps a loaded action on ordinary behavior through its exit ramp. That short finish explicitly disables pressure displacement. It serves as a control for preserving the artist's setting. Use a saved later pull with measured pressure ejection when testing the floor's effect. A registered physical test could measure contact, wet film and appearance at the same sites on a good broken mark. This comparison isolates part of the loss of bare area, and it does not establish how pressure should distribute in a calibrated oil film. [Held-out whole and native crop](evidence/depleted-tail/transport-last-tack.png) · [Saved Buffer Beam studio](../../paintings/the-buffer-beam/README.md)

Run the focused bench using Python with NumPy and Pillow.

```sh
PYTHONPATH=engine:bench python3 bench/depleted_tail_transport.py work/depleted-tail-transport
python3 evaluation/evaluate.py oil work/depleted-tail-oil
```

The [summary receipt](evidence/depleted-tail/transport.json) records the audited base, selected measurements and retained image hashes. The bench freezes each input and records its hash, native color and height, brush state, physical measurements and paired PNGs. It verifies that the ordinary-step instrumented stock arm matches the same fixture replayed by the released engine, including full RGB, free-surface height, amount, tracer, hair state and complete statistics. The four-arm images retain a matched native rake. The separate baseline FFrames pair above isolates presentation; this follow-up changes the native deposit within a temporary build. No human visual ballot or physical calibration was collected for this follow-up.

## Put the break at a deliberate release

In *Salt on the Jamb*, two short pressure releases turn the continuous ochre highlight along the worn door jamb into three glints. The original painting was authored and frozen with the stock oil flat before the comparison. The raised shoulder, its two recesses and the later two chips were already present. Revision 183 loads the flat once. Revision 186 is the third pull of that charge, and revisions 187 and 188 use what remains.

The transport controls were applied only to revision 186. Suppressing pressure displacement, holding back a 1 µm source film, and the set-underpaint control changed native paint distribution. The highlight still joined through both recesses at 50 µm with either movement step. In the authored comparison, six pressure values change around two complete releases at y=173 and y=206. The original poses, timing, angles, lean, pressure-displacement setting and later action bodies are held fixed. The 600 × 300 whole and matched standard and raking crops show the breaks, with the broad paint around the jamb intact. The guarded neighboring crop at (345, 135, 67, 85) matches exactly in RGB, paint amount and free-surface height. [Whole and matched crops](evidence/depleted-tail/salt-on-the-jamb-comparison.png)

| Sampling | Mean added height at first recess, stock → edit | Mean added height at second recess, stock → edit |
| --- | ---: | ---: |
| 50 µm, ordinary movement | 15.78 → 0.62 µm | 10.40 → 0.60 µm |
| 50 µm, half movement step | 16.43 → 0.84 µm | 10.46 → 0.80 µm |
| 25 µm, ordinary movement | 15.84 → 0.71 µm | 10.49 → 0.67 µm |

Recess measurements use the same physical bands within the crop. They cover x in [306, 323) and y in [169, 173) and [201, 205) at 50 µm. The mean deposited height falls in both bands at every sampling. At the ordinary 50 µm setting, every row in each four-row band has a maximum unlit red-channel gain below 15 codes against the shared entry. At half movement that holds for one and three rows respectively. At 25 µm, five of the eight finer rows in each band meet that threshold. The exact boundary of the glint depends on sampling. Both recesses retain a small positive mean added thickness, so the comparison shows a thin film through the breaks. The maximum total thickness in the wider target crop rises by 21.34 µm at 50 µm even as both recesses become thinner.

At ordinary 50 µm sampling the focal pull deposits 25.399 → 19.128 native volume units. The two later prints deposit 4.112 → 4.595 and 7.936 → 8.581. They stay distinct, with a little more paint available from the same charge. The instrumented copy tags the common load and checks total and tagged conservation after each measured pull, including retained brush stores. The earlier loaded, wet-crossing and set controls establish the scope of the rejected transport change. Use the public pressure edit when the boundaries of a mark are intentional. The evidence supports this gesture-level control on a separate painting, with the standard brush and oil behavior still in use. [Native measurements and fingerprints](evidence/depleted-tail/salt-on-the-jamb-release.json)

Reproduce the guarded edit from the repository root in a fresh output directory.

```sh
d=work/jamb-release
e=outputs/paint-physics/evidence/depleted-tail
mkdir -p "$d"
printf '%s\n' '{"op":"quit"}' |
  python3 paint.py serve "$d/source.sqlite" --study "$e/salt-on-the-jamb.study.json.gz" --context > "$d/opening.json"
source_head=$(python3 -c 'import json, sys; print(json.loads(sys.stdin.readline())["revision_id"])' < "$d/opening.json")
python3 paint.py revise-strokes "$d/source.sqlite" "$d/edited" \
  --edits-file "$e/salt-on-the-jamb.edits.json" \
  --crop 291 135 49 96 --guard-crop 345 135 67 85 --full \
  --if-revision-id "$source_head"
```

Revision IDs include the engine identity of the newly created journal. The native receipt records the original run’s source and edited IDs and the RGB and material results to compare across compatible builds. Use `paint.py measure` on the original and revised study at revisions 185, 186 and 188 to examine the amount and free-surface fields. Export the edited journal with `paint.py export "$d/edited/revised.sqlite" "$d/revised.study.json.gz"`. The alternate samplings use the existing `engine/material_grid.py` regrid and `bench/pressure_cadence.py` instrumentation on the last three measured pulls. The same six authored pressures are used at every sampling.
