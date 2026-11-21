# What turns the visible grooves in an oil stroke?

The registered close-up and the recommended flat agree on the main direction of the fourth flick’s grooves to about one degree. The real mark has more texture running across that direction. Changing the handle rotation improves the outline. Strong side lighting reveals more of the simulated ground, but also makes the untouched ground about twenty times more textured than the photographed panel. Keep the recommended brush, support and lighting for new paintings. The underlying source and its lighting are unidentified. [Filmed natural-bristle demonstration](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Artist setup](../../studies/artist-flat.json)

![Filmed oil, the recommended flat, a light matched to the untouched panel and side lighting on prepared and smooth grounds, with matched details.](evidence/flick-sections/Light-and-grooves.png)

## A turn that an agent can control

The replay previously held the flat at one in-plane angle. We preserved the same brush and deposit up to withdrawal. We then added the *change* in the projected shaft direction from the filmed frames to the commanded ferrule angle. A second edit reversed its sign. Neither edit changes position, pressure, duration, color or initial load. A side silhouette cannot identify rotation about the handle’s long axis. These edits test the consequence of the assumption.

| Fourth flick | Fixed | Following shaft change | Opposite change |
| --- | ---: | ---: | ---: |
| Whole-stroke contrast RMS error | .331 | .316 | .344 |
| Mean contrast in the photographed body (1.025 observed) | .710 | .723 | .702 |
| Relative lateral tip travel, RMS pixels | .82 | 1.13 | .85 |
| Fine-profile correlation across 30 rows (.46 in registered close-up) | .889 | .894 | .916 |
| Blue carried out of a prepared wet stripe, native volume | 45.97 | 47.53 | 43.13 |
| Blue on the next two clean prints | 24.87 / 11.19 | 25.71 / 11.59 | 23.55 / 10.56 |

The shaft proxy added up to 12° during the fourth withdrawal. Two alternate silhouette thresholds gave whole-stroke error of .311 and .316. The same rule reduced error on the second and third filmed flicks and increased it slightly on the first (.19435 to .19465). All four are development marks. Both grounds gave two blue prints over fresh paint and zero over the equal-height set control. The recorded tip motions and material ledger cover a simulated brush. [Whole and per-hair changes, four marks and twelve receiving panels](evidence/flick-sections/orientation.json) · [Matched rotation views](evidence/flick-sections/Orientation.png)

## Why more visible weave can be misleading

We measured 390 interior sites between the three previously registered sections. At each site we took the two image derivatives after removing coarse shading and suppressing pixel noise. The smaller eigenvalue of the mean gradient outer product, divided by its trace, gives the fraction of gradient energy off the dominant direction. Perfect parallel bands give zero and equal energy in both directions gives 50%. A synthetic oblique band pattern checks the angle convention. Hair identity, wet height and camera gain cannot be inferred from this statistic.

| Appearance or material at matched sites | Off-axis fraction with 0.75-pixel smoothing | With 1.5-pixel smoothing |
| --- | ---: | ---: |
| Filmed close-up, change along the measured paint color | 10.1% | 12.4% |
| Simulated change, starter light | 2.1% | 1.4% |
| Simulated change, observed shaft turn | 1.4% | 0.8% |
| Simulated change, side light from the left on prepared ground | 5.3% | 5.3% |
| Simulated change, same light on smooth ground | 2.3% | 0.6% |
| Deposited thickness, fixed angle on prepared ground | 1.6% | 1.2% |
| Finished surface height including prepared ground | 40.0% | 39.9% |

The main groove direction measured 41.2° left of image-down in the close-up and 42.2° in the starter at the finer filter. Nine close-up registration offsets out to four pixels per axis gave 4.2–11.8% off-axis energy. The earlier, wider camera view gave 19.4%. Both photographs include compression, lighting and the texture of the materials. The paired heights explain why side lighting changes the appearance so much. [Directional measurements, two image scales and camera shifts](evidence/flick-sections/groove-directions.json)

**Use the bare ground before judging the painted mark.** In two disjoint 36 × 36 camera patches before touchdown, fine luminance-gradient RMS was 0.098% and 0.101% of mean luminance. We rendered the same bare prepared proxy under opposite 25° lamps with a range of uniform fill fractions. Fitting either patch alone selected 95% uniform fill. It predicted 0.114% or 0.106% in the other patch, respectively. Swapping patches flipped the preferred lamp direction. The smooth model had zero bare texture under every candidate. This tests visible contrast at the resolution of this video. Camera blur, compression and the unknown panel prevent an inference of physical roughness.

On the unchanged painted field, those bare-matched views gave 1.9–2.2% off-axis energy in the paint-color change and 3.0–3.7% in raw luminance. The filmed close-up gave 10.1% and 7.3%, respectively. A stronger left side light with 40% fill raised raw luminance’s off-axis fraction to 22.5%, but the untouched ground then gave 2.04% and 2.15% gradient RMS. That light also increased whole-mark contrast error to .339. The two bare-matched views scored .328. A lighting fit to this single panel supplies no general calibration for primed cotton. [All candidate lights, selection and exchanged fit/check patches](evidence/flick-sections/bare-light.json)

## How steady is the feed from each tip?

We kept the actual footprint of each tip on each image row and redistributed only the amount it delivered. For hairs printing on every row from 57 to 123, we held each hair’s share of the row total constant. This preserves the total on each row, the total from each hair across the passage, and the support of every stamp. Intermittent hairs keep their original deposits. This is a diagnostic of direct tip transfer. The modified field does not drive later flow or pickup.

| Support and charge | Tip volume redistributed | Local RMS change relative to the original tip field | Off-axis energy in direct tip deposit, actual → steady shares |
| --- | ---: | ---: | ---: |
| Prepared, heavily loaded | 4.5% | 3.3% | 0.51% → 0.43% |
| Smooth, heavily loaded | 4.4% | 3.6% | 0.51% → 0.42% |
| Prepared, lightly loaded | 11.1% | 20.2% | 6.56% → 2.06% |
| Smooth, lightly loaded | 4.4% | 3.7% | 0.22% → 0.15% |

On the prepared panel all 23 light tips and 22 of 23 loaded tips printed in every row. The latter supplied 96.3% of the direct tip volume. The light brush already varies individual deposits appreciably as it travels over the ground. The loaded brush supplies a much steadier band. This narrows the engineering question to the transition from light to loaded delivery. [Per-hair redistribution controls](evidence/flick-sections/groove-directions.json)

We then combined the observed footprint of each heavy tip with the light run’s *relative share of delivery on each row*, or exchanged the footprints alone. All four reconstructions use the heavy run’s row totals, and all sampled tip volume came from hairs represented in both runs at those rows. On prepared ground, keeping heavy footprints and substituting light delivery shares raised the off-axis fraction from 0.51% to **4.41%**. Keeping heavy shares and substituting light footprints gave **0.41%**. With the light shares and footprints together it was 3.76%. The actual light deposit also has a different longitudinal mass profile and gave 6.56%. On smooth ground all four reconstructions stayed below 0.52%. These calculations operate on the recorded direct deposit. The later paint exchange in the two full runs is reported separately. [Five loads, two prints each and the four combinations](evidence/flick-sections/dose-sections.json)

The sharpest loss of direct tip variation on the prepared ground was between charges .20 and .32, where it fell from 6.56% to 0.95%. To locate the cause, we ran three temporary changes to the contact calculation while the brush made this one stroke. Removing belly fullness from the tooth threshold raised the .32 result to 3.76%, but the photographed body became paler (.515 to .479 relative contrast). Disabling the exterior coating’s ability to span the grain gave 2.39% at .32 and almost no change at .86. Holding the threshold at its dry value weakened the .86 body from .710 to .665. Every arm retained its own remaining charge and used the same baseline rule for its next two prints. None of these changes gave a fuller, varied loaded band. [Contact ablations, appearance and subsequent deposits](evidence/flick-sections/tooth-gate.json)

The raw-cotton A–F integration also finished at all three pitches. The revised tip’s finer grid retained more paint in the depletion tail and released more blue on its second print. The 60-second top-surface span fell at each pitch. [Resolution, rest and material accounting](Wet-tip-width.md#resolution-of-the-standard-gestures)

## A physical check on changing the lamp

De Keyser and colleagues published each sleeve of Van Ruytenburch’s costume in visible and raking light. We extracted the original Figure 2 raster from their open-access paper, matched panels a/b and d/e using broad features outside the measurement squares, and read six patches. On the middle left-sleeve patch the dominant luminance texture swung from 3° to −80° from image-down. Its off-axis fraction rose from 16.3% to 35.6%. Shifting the raking sample by up to four published pixels per axis gave 30.9–36.9%. The shift in the fraction went the other way in two right-sleeve patches at the fine filter. These are display-image gradients on aged, layered oil, including pigment, relief and cracks. The published panels have different sampling from the separate 5 µm detail in Figure 2j. [De Keyser et al., Figure 2](https://doi.org/10.1038/s40494-025-01874-w) · [Patch coordinates, registration and both scales](evidence/flick-sections/sleeve-light.json)

![Paired visible and raking views of six regions of the two painted sleeves, from De Keyser et al.](evidence/flick-sections/Sleeve-light.png)

Figure crops are adapted from De Keyser et al. (2025), Figure 2, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The second view in each pair is registered to the first and both are enlarged 2×.

**Next physical comparison.** Mark the ferrule so a second camera can distinguish shaft direction from axial rotation. Record the wetted footprint, the paint uncovered by the tuft, and the bare and painted coupon under the same two lights. For the smooth control a through-plate camera can recover the footprint outline. Lo and colleagues demonstrated this with a calligraphy brush, including a slow 30° rotation. Their image sequence measures the footprint as a whole. Identifying which oil-loaded hairs slip or stop printing requires sufficient spatial and temporal resolution at the contact. For the loaded passage, the next comparison should distinguish pigment variation and thickness variation along the same streak. Pair wet-height profiles with diffuse color and compare one uniformly mixed charge to a brush carrying the same total masses of partially mixed colors. Keep movement and brush charge fixed, then follow the color onto two fresh prints. [Lo et al., Figures 4–6](https://group-iris.com/wp-content/uploads/2024/06/2006-Brush-Footprint-Acquisition-and-Preliminary-Analysis-for-Chinese-Calligraphy-using-a-Robot-Drawing-Platform.pdf)

Reproduce from the repository root using the benchmark Python environment and Poppler’s `pdfimages`. The archived reports retain the native kernel identity and the source PDF and Figure 2 hashes. [Institutional copy used for the figure extraction](https://research-portal.uu.nl/ws/portalfiles/portal/270747973/s40494-025-01874-w.pdf)

```sh
python3 bench/flick_orientation.py /path/to/thurman.mp4 --export /tmp/flick-with-turn.json
python3 paint.py render /tmp/flick-with-turn.json /tmp/flick-with-turn.png
python3 bench/flick_groove_direction.py /path/to/thurman.mp4
python3 bench/flick_tip_fields.py /path/to/thurman.mp4
python3 bench/flick_tooth_gate.py /path/to/thurman.mp4
python3 bench/paired_sleeve_light.py /path/to/s40494-025-01874-w.pdf
```
