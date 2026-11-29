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
