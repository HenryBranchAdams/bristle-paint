# Wet bristle contact on a prepared surface

This archived study preserves its original comparisons. The active oil reference shows the whole physical stroke and native scan detail. [Current engine comparison](../paint-physics/Live-squeeze.md)


A loaded flat can carry some of its fresh paint on the outside of its hairs. A wet coat can reach between thread crowns while a drier tip skips them. Both effects are available in the headless engine. The two settings are independent. The renderer debits every deposit from the brush. The comparison keeps the tube colors, total charge on each brush, paths, pressure, seed, ground, lighting and 2× raster fixed. The published oil scans supply the donor stripe before the crossing and the finished mark. The handle motions in the replay were reconstructed from recorded paths and estimated pressures. [Replay of stroke 14](evidence/film-crossing-14.json) · [RealBrush authors and data](https://gfx.cs.princeton.edu/pubs/Lu_2013_RPW/index.php)

![Scanned wet oil, earlier and revised Bristle Paint, and Bizarro with matched details on two strokes](Wet-blue-carry.png)

| Across 13 scanned oil strokes | Physical scan | Earlier engine | Exterior blue charge alone | Exterior charge and wet contact |
|---|---:|---:|---:|---:|
| Square grid signal in the blue stripe, RMS normalized red channel | 0.0029 | 0.1190 | 0.0818 | 0.0309 |
| Visible blue, ⅛ to 1 brush width beyond the original stripe | 0.401 | 0.307 | 0.406 | 0.415 |
| Visible blue, 1 to 2 widths beyond | 0.333 | 0.169 | 0.254 | 0.261 |
| Pale samples in the last 9% of the red stroke | 11.6% | 16.1% | 16.2% | 16.2% |

The grid measurement isolates the two frequencies built into the procedural canvas. It uses the same eroded blue-stripe interior on every version. Counting paint already laid during the current stroke leaves a grid signal of 0.0805 on the exterior-charge preparation. Letting the exterior film reach the ground gives 0.0309. On those same interiors, visibly pale pixels fall from 8.4% in the earlier brush to 2.9% in the combined revision. The photographed fraction is 0.017%. The simulation still shows too much exposed weave. [Ground interventions and per-mark measurements](evidence/weave.json)

At two widths, the combined revision reduces the pointwise error on nine of thirteen marks. Stroke 14 comes closer. Stroke 23 was already close, and gets too blue. A separate four-mark check also exposes the tradeoff. The unmixed donor-profile RMS improves from 0.202 to 0.188, while the downstream color RMS worsens from 0.147 to 0.200. The 13 regression scans and earlier datasets have been used in prior iterations. This is a replayable preparation option. The actual distribution of blue on the photographed brushes is unknown. [Thirteen registered comparisons](evidence/film-crossings-2x.json) · [Four reserved red passages](evidence/donor-fit.json)

For a filmed lift, Corey D’Augustine crosses and lifts from a wet passage in MoMA’s demonstration at 8:55. It supplies a separate view of bristle motion. The exposure, materials and gesture differ from the red-over-blue scans above. [Watch the real brush lift](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s) · [Source frames and timing](../bristle-paint-v4/evidence/sources.json)

## What the brush carries

The registered trial requests 15% of the blue charge on the outside and leaves the red charge inside. Exterior capacity limits the realized share to about 14.7% on the three traced blue flats. In the first experiment, fitting a *common* fraction for both brushes chose zero. A separate test selected the blue fraction from the blue donor images alone. All four leave-one-mark-out fits chose 15%. Tracing the red brush at the photographed stripe exit and at both downstream stations shows how changing the blue brush and changing the red brush can have opposite effects. [Common-fraction experiment](evidence/fit.json) · [Separate donor selection](bench/donor-design.json) · [Tagged pickup, reprints and residue](evidence/pickup-and-color.json)

On stroke 14 the red brush picks up 519 native units of tagged blue and reprints 506, compared with 365 and 357 before. Farther down the mark its mean blue signal rises from 0.158 to 0.254 against 0.294 in the scan. Replaying the exact final paint distribution with pure-red and pure-blue pigment gives 0.000 and 0.848 respectively. All four stores, transfer-event totals, sampled material depth and tagged depth match across those pigment substitutions. The camera signal measures visible blue. Converting it to a physical pigment mass needs a separate assay. [Fixed-deposit optical controls](evidence/pickup-and-color.json)

## Replay and calibration

We also tested whether the appearance of the red stroke *before touching blue* could prescribe an individual red-brush charge. A five-choice fit using only that entry selected the largest exterior share on 12 of 17 marks. Downstream pointwise error at one to two widths rose from 0.195 to 0.253 across the thirteen scans. This approach overestimated the exterior red charge needed to match the entry. The replay uses the fixed red preparation. A weighed red brush at entry and stripe exit would distinguish the competing explanations for the remaining color error. [Entry measurements and choices](evidence/red-entry-choices.json) · [Downstream test](evidence/red-entry-test.json)

```sh
PAINT=outputs/flat-oil-dip/agent/paint.py
STUDY=outputs/flat-oil-dip/evidence/film-crossing-14.json
python3 "$PAINT" render "$STUDY" crossing.png
python3 "$PAINT" inventory "$STUDY" --at 1 --brush donor
python3 "$PAINT" inventory "$STUDY" --at 4 --brush receiver
```

On a `load` action, `coat_fraction` from 0 to 1 directs that share of the fresh dose to the outside up to each hair's free exterior capacity. Paint remaining in the dose goes to the available tip and belly. `tip_fraction` sets their split. Existing paint keeps its location on a top-up. `wet_exchange: "coated_contact"` enables wet exterior contact and retains the earlier exchange between brush and surface. Existing journals and the three earlier color reference images reproduce exactly. [Loading, fork and replay controls](evidence/loading-controls.json) · [Three matched gestures and close-ups](Three-gestures.png)

Dincau and colleagues measured silicone oil coating a single glass fibre on withdrawal. We digitized 64 experimental symbols in figure 2 and used 53 after excluding the AP100/275 µm series drawn in both panels. The authors' finite-radius thin-film expression has 8.9% median absolute relative error against the marker centers. The slender-fibre expression gives 11.9%. The table includes the annular volume per millimetre of a single wetted fibre. Converting that observation to an exterior fraction for an artist's tuft needs the exposed lengths, oil behavior and a tared total charge. [Primary study and figure](https://sauretlab.umd.edu/publications/2020_Dincau_JFM_ParticleEntrainment_Fibre_DiluteSuspension.pdf) · [Digitized observations](evidence/fiber-figure-2.csv) · [Readout and uncertainty](evidence/fiber-check.json)

The numerical 13.5 mg challenge uses the same preparation on each load. At 2× the straight deposits 0.382 mg and the two clean receiving coupons acquire 0.192 and 0.152 mg of donor. These are predictions. The 1× and 4× straight deposits differ by about 11% of the 1× value. At the same three registered oil marks, far blue is 0.276, 0.280 and 0.278 at 1×, 2× and 4×. Near blue varies from 0.490 to 0.435. Three separately weighed emulsion flats and a four-pull robot experiment also limit transfer of this preparation to other brushes. The robot proxy's fourth-pull contrast falls from 0.294 to 0.153 of its first entry, against measured values of 0.246 and 0.467. [Weighed straight and receiving coupons](evidence/joined/2x/result.json) · [A–F and resolution checks](evidence/validation.json) · [Independent discharge controls](evidence/independent-release.json)

To repeat the comparisons, install NumPy and Pillow and set `BRISTLE_REALBRUSH_ARCHIVE` to the original RealBrush ZIP. Run `bench/fit.py`, `bench/donor_fit.py` and then `bench/crossings.py 2 --mode film` in that order. The benchmark verifies the archive hash, engine build and fit inputs. `bench/audit.py` checks the saved results without the archive. The physical capture plan specifies a weighed dip, timed lifts, registered wet relief and donor-specific assays on the same prepared canvas. [Capture plan](../paint-physics/Registered-capture.md) · [Roadmap](../paint-physics/Roadmap.md)
