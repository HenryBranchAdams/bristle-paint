# Loaded coverage, thin films and the prepared surface

The recommended 3 mm flat now has a stronger color response to deposited paint and a three-brush-width pressure release on its example crossing. The study saves the brush, the sampled prepared ground, the optical setting and the exact gesture together. The ground model is still a rigid, nonabsorbing approximation. [Replay the artist setup](../../studies/artist-oil.json) · [Previous prepared setup](../../studies/prepared-oil-flat.json)

## Does the ground show through because paint is missing?

![Matched loaded, light, wet-overpaint and set-overpaint pulls, each shown on smooth and prepared supports with a detail from the body](evidence/loaded-body/Artist-supports.png)

Eight numerical coupons use the same flat and horizontal path. Each row fixes paint, load, motion and lighting across supports. The loaded, wet-overpaint and set-overpaint rows use a 0.86 red load and the light row uses 0.20. Wet and set blue start with the same relief. Resting flow is disabled for the coupons. The full artist setup enables it. The ground is uniform in color, so the simulated support contributes geometric relief independently of a printed weave pattern. [Coupon protocol, ground provenance and source of the assumed primer profile](Prepared-canvas.md)

| Prepared coupon | Mean total paint in body, µm | Bare area at lift | Backing contrast remaining in body | Brush inventory after pull, native volume |
| --- | ---: | ---: | ---: | ---: |
| Loaded | 19.1 | 0.7% | 11.8% | 1,937.2 |
| Light | 5.6 | 8.9% | 42.0% | 403.5 |
| Red over wet blue | 28.2 | 0.0% | 1.0% | 2,177.5 |
| Red over set blue | 40.3 | 0.7% | 0.4% | 1,921.6 |

Every sampled body site received material. The loaded body retained almost the same backing contrast on both supports (11.8%), yet its final 5th–95th percentile height span was 29.4 µm on smooth and 59.9 µm on prepared ground. Under wet overpainting, portions hiding at least 95% of the backing still followed the ground relief (height correlation 0.86). All eight replays matched the preceding optical setting in material digest, residual brush load, actual bare area and final relief. Film thickness uses the assumed 40 µm per native depth unit. The repeated parallel lines and the rounded end on both supports remain visible. [Per-arm field, contact and optical measurements](evidence/loaded-body/artist-supports.json)

## Does a pale loaded band need more paint?

![Photographed crossing beside three replays with registered native-source details of entry and overlap](evidence/loaded-body/Oil-entry.png)

The original red load in photographed crossing 14 produced an 8.57 µm simulated film in the red-only entry. Filling the brush raised that to 11.24 µm and changed subsequent pickup. Doubling optical attenuation with the original load moved the median red from (255, 131, 79) to (255, 93, 53), against (255, 92, 71) in the photograph. The blue channel overshot. Film thickness, bristle inventory and the 0.24% bare fraction matched exactly between optics arms.

| Five development crossings, mean absolute RGB error | Red entry | Overlap | Downstream red | Exposed blue |
| --- | ---: | ---: | ---: | ---: |
| Original load and optics | 36.3 | 71.4 | 71.1 | 61.6 |
| Full load and original optics | 29.2 | 62.1 | 59.9 | 61.2 |
| Original load and doubled optics | 22.4 | 55.2 | 48.7 | 54.5 |

The scores weight the five marks equally and use RGB code values. The masks follow the original scans, with the red and blue interiors eroded before scoring. The scan-to-material registration uses 0.32 base units per source pixel. Mark 14 used 50 µm simulation cells and the other four used 100 µm cells. All arms of each comparison share the same grid. The brush load and support in the photographs are unknown. These are development comparisons. [Per-mark errors, colors and inventories](evidence/loaded-body/scans.json) · [RealBrush authors and data](https://pixl.cs.princeton.edu/gfx/pubs/Lu_2013_RPW/index.php)

## Lift and the next prints

On six regular and six thick oil marks (04–09 per sheet), the stronger optics improved average body error from 51.6 to 33.4 and 60.3 to 52.5 respectively. The last 9% of the stroke got worse in both groups. A second experiment crossed two optical settings with two pressure-release distances on marks 10, 13 and 16 of each sheet. The timed centerline stayed fixed. On regular oil the stronger optics and earlier release together reduced average body/lift errors from 38.2/43.0 to 25.0/42.0. On thick oil they fell from 66.5/43.7 to 64.1/42.3. These tests establish a usable gesture in the engine. The scans provide no pressure history. [Regular oil](evidence/loaded-body/oil0-lift.json) · [Thick oil](evidence/loaded-body/oil2-lift.json)

In the prepared artist sequence the optics-only edit left 10.77 and 4.49 native units of tagged blue in the two receiver regions. With the earlier pressure release the red crossing picked up less paint, 73.30 units against 127.51, yet the receivers ended with more blue, 15.10 and 5.48 units. Wiping after the crossing left both at zero. A separate quarter-load, four-pull sequence left paint throughout the fourth body even as 84% of it lay within 26 RGB levels of bare ground at the stronger setting. [Artist sequence, wipe control and accounting](evidence/loaded-body/artist-setup.json) · [Depletion](evidence/loaded-body/depleted.json)

## Where the improvement fails

![Sponge-applied blue oil and close-up beside both continuous lavender replays](evidence/loaded-body/oil3-comparison.png)

On the separate oil3 sheet, which the authors identify as oil applied with a sponge, fitting the same estimator to development marks 00–03 selected a pale lavender pigment. Both settings then produced a continuous ribbon on marks 04–09. Body error was 48.1 and 48.2 respectively. In those photographed bodies about 50% of samples were close to the backing and 42% were strongly colored. Dark patches on the development set had median RGB (13, 85, 231). The fixed-deposit follow-up recovered much of the blue in the colored patches while worsening the whole-stroke score. Use this sheet to test inference of pigment color from sparse paint. Use a brush-applied specimen for track and gap behavior. [Source correction and matched trial](Contact-sampling.md) [Frozen settings and individual marks](evidence/loaded-body/oil3.json) · [Color range and sampling](evidence/loaded-body/sparse-color.json)

Known-thickness dry drawdowns also put a limit on the recommendation. In the native two-backing check, a global doubling worsened held-thickness ratio error for four of five formulations. The red enamel RMSE rose from 0.209 to 0.257. Its previously fitted neutral approximation scored 0.022. This test concerns backing ratios of dry films. The starter still needs wet thickness and reflected color from the actual oil lots. [Native drawdown results](evidence/loaded-body/drawdowns.json) · [Original Bureau of Standards measurements](https://nvlpubs.nist.gov/nistpubs/nbstechnologic/nbstechnologicpaperT306.pdf)

## Reproduction

Run from the repository root. The scanned comparisons take the original RealBrush archive as their argument. The other checks use the included data and the analysis dependencies listed in the project README. The optional top-level study field `optical_depth_scale` defaults to 1. The starter specifies 2. The journal fixes this setting before the first stroke.

```sh
python3 paint.py render studies/artist-oil.json artist.png
python3 paint.py regress --strict-reference --output regression.json
python3 bench/oil_body_controls.py --supports
python3 bench/oil_body_controls.py --artist-setup
python3 bench/oil_body_controls.py
python3 bench/drawdown_optics.py
python3 bench/loaded_body.py work/overnight/RealBrush.zip
python3 bench/oil_body_controls.py --archive work/overnight/RealBrush.zip --series oil3
python3 bench/oil_body_controls.py --archive work/overnight/RealBrush.zip --color-audit
```

Use `--series oil0` or `--series oil2` for the regular and thick sheets. Add `--release-sweep` for the three-mark pressure comparison.
