# Swept clearance on a pressed brush return

Keep oil-fast for general painting. Local re-entry is reproducible on a short pressed reversal, and accounting for the wet footprint matters on an oblique turn. The experiment uses a trial-only kernel. The physical amount of trail paint a real flat should recover and the clearance that makes it available still need measurement.

The release kernel at `22d3a12cb9fa5692e81f10e816458cf44620356b` changed the private layer-promotion signature and added a native include. The harness now compiles that source with its dependencies and preserves the existing layer-order argument. It enables experimental re-entry only after the turn. Within each support, gesture, paint state and movement grid, all rules reached the turn with identical bristle state, RGB and height fields. The passive tracer marked the active pass already on the canvas at the turn. It left the visible material and brush inventory unchanged. The two receivers started clean and used the same charge. Tagged pickup is gross and can count repeated exchanges. Held and printed quantities record the net result. [Previous split-load and clearance controls](Pressed-return.md) · [Matched runs and accounting](evidence/local-return/swept-clearance/results.json)

## What clears during the turn

The endpoint guard expands the tip and wet-foot disks and the spans between linked bristles to twice their radii, then adds cell padding. The swept guard extends each tip disk along its resolved path to the next pose and includes attached feet before and after that interval. An exchange can promote the active coat only after at least one intervening sampled pose in which the site was untouched. Tip, flank, sheet and film exchanges contribute to contact history. Pressure-driven parcel arrivals continue to use the release handling. Fine sampling halves both the handle step and bristle travel step.

| 1 mm pressed reversal, bare prepared ground | Tagged pickup | Tagged paint held | First clean print | Second clean print |
| --- | ---: | ---: | ---: | ---: |
| Starter | 0.00 | 0.00 | 0.00 | 0.00 |
| Endpoint with 60 ms absence at the same guard radius | 12.66 | 11.49 | 7.40 | 2.57 |
| Geometric endpoint | 15.52 | 13.96 | 8.80 | 3.13 |
| Swept tips and attached wet footprint | 15.20 | 13.69 | 8.64 | 3.08 |
| Swept tips and attached wet footprint, fine | 14.87 | 13.36 | 8.45 | 3.00 |
| Starter, full lift | 33.05 | 28.16 | 16.79 | 6.38 |

Quantities are native volume units. Adding the swept segments reduced pickup by 0.32 units compared with endpoint clearance at the nominal step and by 0.14 at the fine step. The straight continuation gave zero pickup and zero receipts for every rule at both steps. Its nominal tip-only comparison still promoted 24 sites, with zero promotions when the bridges and feet were included. The complete swept guard promoted six sites on the fine straight continuation. It changed zero RGB pixels and zero measured height there. The complete guard changed lifted-return pickup by less than 0.002 units at both steps.

The separate oblique return on smooth ground stays at positive pressure through a lean change, with lower pressure late in the turn. Starter pickup was 2.12 nominal and 1.81 fine. Tip-only clearance recovered 9.27 and 8.90. Adding the attached wet footprint reduced those to 8.57 and 8.16 and reduced both clean receipts. Isolating components reproduced the reduction with pinned feet alone at both steps. The modeled inter-bristle spans alone left pickup unchanged from the swept-tip result. The guard rows record exchange-evaluation counts by bit mask. Bits 0 through 3 indicate overlapping tips in the resolved interval, a covering foot, a bridge span and armed clearance, respectively. An armed evaluation can have overlapping contact on its return. These counts include repeats. They measure simulated footprint occupancy across each resolved interval. [Straight, lifted and lean comparisons](evidence/local-return/swept-clearance/results.json) · [Component isolation](evidence/local-return/swept-clearance/diagnostics.json)

## Color and relief

On bare prepared ground the complete guard leaves a more pronounced orange wedge where the return crosses blue, and the first red-side print carries visibly more blue. In the native turn crop, 1,640 of 3,055 RGB pixels changed against the starter. Mean absolute height change there was 3.16 µm, with a largest local reduction of 49.50 µm. At the fine step, the corresponding values were 1,608 pixels, 3.07 µm and a 52.51 µm reduction. Across the whole return panel, the nominal mean absolute changes were 0.57 per RGB channel and 0.52 µm. The full-resolution crops use the actual native RGB and free-surface height above the local ground. [Bare prepared marks and two prints](evidence/local-return/swept-clearance/reverse-bare.png) · [Oblique return](evidence/local-return/swept-clearance/lean-bare.png)

A perpendicular olive stroke introduces a nearby boundary. At the nominal step the complete guard recovered 15.23 units of active-pass tag next to fresh paint and 15.21 next to set paint, compared with 15.20 on bare ground. The fresh and set plates show the boundary, whole mixed stroke and receiving bands. Pickup geographically inside the olive footprint can include the new trail, so a separate run tags the olive load from the start. The complete guard recovered 1.12 units of fresh olive versus 1.14 in the starter, and both recovered zero set olive. The fresh olive receipts changed from 0.62 and 0.28 to 0.60 and 0.27. Those patterns persisted at the finer step. [Fresh boundary](evidence/local-return/swept-clearance/reverse-fresh.png) · [Set boundary](evidence/local-return/swept-clearance/reverse-set.png) · [Separate pigment and contact controls](evidence/local-return/swept-clearance/diagnostics.json)

## Reproduce

From the repository root, with NumPy, Pillow and a C++17 compiler:

```sh
python3 bench/pressed_clearance.py
python3 bench/pressed_clearance.py --diagnostics
```

The first command runs 60 matched trials and verifies fresh, set and archived split-load starter journals through public `serve` and `export`. Each rendered stroke agrees pixel for pixel with direct native replay on this release. The archived split-load requests replay on the current release with a different revision and final RGB digest from the historical receipt. The historical files are preserved. The benchmark plates use the temporary kernel and release-derived study setup. The public journals use the release's `--oil` starter and are independent of the benchmark hooks. To replay them separately, start with new database paths:

```sh
python3 paint.py serve /tmp/pressed-fresh.sqlite --oil < outputs/paint-physics/evidence/local-return/swept-clearance/public-fresh.jsonl
python3 paint.py serve /tmp/pressed-set.sqlite --oil < outputs/paint-physics/evidence/local-return/swept-clearance/public-set.jsonl
```

The pressed, straight and full-lift tests share an identical outward prefix through 240 ms. The two-radius guard and linear interpolation over each resolved tip segment are modeling choices. A no-contact sample can still miss an unmodeled liquid connection. Registered underside views and measured receiver pigment from a held-down reversal would constrain the clearance and rule out a too-eager pickup. The local thinning and both prints should be checked together on a measured support.
