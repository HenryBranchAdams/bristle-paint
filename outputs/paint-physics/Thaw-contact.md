# Bearing contact and resumed tracks on two Thaw paintings

The benchmark replays *Thaw at Dusk* through revision 133 and *Thaw at Dusk II* through revision 161. Each preparation ends immediately before a fresh blue crossing and two subsequent pulls from a single ochre charge. Both full preparation histories are saved at their native 50 µm pitch. The second painting was kept separate until the gesture was chosen on the first. The crossing stays fixed when testing the two later marks. Each branch carries its own paint into the final pull.

The contact recorder logs each resolved pose in a temporary build. It measures which bristles have support, their geometric approach to the firm bed, and their two paint stores before exchange. It records the actual core and exterior terms of each direct deposit and cross-checks their sum against the ordinary transfer trace. Subtracting signed brush exchange from the change in canvas volume estimates the net pressure contribution in a selected lane with resting flow off. A low gain on painted ground means the prior coat remains visible there. The before-field records its thickness. Quiet repeats matched observed RGB and paint statistics on all branches. [Original painting trace](evidence/bearing-contact/thaw.json) · [Independent painting trace](evidence/bearing-contact/thaw-ii.json)

## Take off one edge earlier

Stock *Thaw at Dusk* had four finite interruptions of at least 0.06 brush widths at standard movement steps. All recovered during the touchdown or lift parts of the gesture. Some hairs still carried several units of core paint when they recontacted late in the first later pull. A long tilt accompanied by easing center pressure opened traces in the body. It cut the two blue prints by 15–20% and gave zero strong resumptions at both samplings. [Long control inputs, support and carry](evidence/bearing-contact/long-tilt.json)

The shorter gesture centers the lean at 34% of traveled distance. It approaches lean −0.90 over a span of 0.68 brush widths and returns to the recorded lean before the end. The center pressure, rotation, timing and handle path are held at the recorded values. Three outboard hairs in the first later *Thaw* pull lost support for 0.34–0.44 widths and recontacted near 0.49 handle pressure. Adjacent hairs continued printing. An extra press after the tilt increased gross deposit by about 17% on that pull without improving the count of strong resumptions with a continuing neighbor. Freeze the shorter tilt without the press for the separate painting and controls. [Short tilt and separate press comparison](evidence/bearing-contact/development-pulses.json)

## Compare the same gaps with pressure flow on and off

![Native details of the ordinary and tilted marks on both Thaw paintings with a matched pressure control](evidence/bearing-contact/Thaw-contact.png)

| Painting and pull | Stock | Short tilt | Short tilt with pressure flow off |
| --- | ---: | ---: | ---: |
| Thaw, first later pull | 0 / 0 | 2 / 2 | 2 / 1 |
| Thaw, second later pull | 0 / 0 | 0 / 0 | 1 / 0 |
| Thaw II, first later pull | 0 / 0 | 0 / 0 | 1 / 1 |
| Thaw II, second later pull | 0 / 0 | 0 / 0 | 1 / 1 |

Entries are strong tracks that break and resume beside a continuing track, at standard and then half movement steps. On the first later *Thaw II* pull the outboard measured hair recontacted near 0.45 handle pressure. In its sampled 7-site lane, the median net addition fell from 17.15 µm in stock to 1.14 µm in the tilt. With the same tilt and pressure flow disabled it was 0 µm. Neighboring hairs put about 0.0014 units in the lane during the interruption with either setting. The estimated net pressure contribution with normal displacement was 0.0116 units. At half steps, no sites in the corresponding 14-site lane gained under 1 µm with pressure active. With displacement disabled, 11 did. On the second later pull all 8 measured sites at standard steps and 12 at half steps had under 1 µm gain in the no-displacement arm. These patches already held a set coat. The paired controls show where a thin dynamic fill matters to the visible interruption. [Same-site original painting measurements](evidence/bearing-contact/thaw-lanes.json) · [Same-site independent painting measurements](evidence/bearing-contact/thaw-ii-lanes.json)

## Carry, cost and adoption

The ordinary wet crossing was exact in the edited arms. The short tilt reduced the two blue prints by about 5% and 8% in the original while keeping both within 1.6% on the independent painting. A separate loaded first draw and wet crossing exercised the same controls at 50 and 25 µm and at half movement steps. In that separate crossing's two clean prints, the first lost at most 2.4% of its blue and the second gained at most 2.2%. The loaded first mark and the crossing kept their ordinary gestures. The overlapping-tip check retains pigment and paint accounting with a blue film, with fresh feed, and from bare ground. [Independent paint controls](evidence/bearing-contact/independent-controls.json) · [Overlapping tips and piles](evidence/bearing-contact/overlap-piles.json)

On this host, combined uninstrumented time for the two edited marks rose from roughly 104 to 118 ms in *Thaw* and from 104 to 112 ms in *Thaw II* at standard movement. These are sums of the per-mark medians from three plain replays of each arm. The receipt includes the timed audit cost and individual quiet runs. The tilt is an experimental gesture. Keep the recommended oil preset. The next material test should limit pressure's short-range filling under a genuinely lifted group and keep the forward pile made by the contacting group. Test the two together at the same native sites.

## Reproduce

Only the first 164 actions of *Thaw II* are needed. Use Python with NumPy and Pillow. Keep tapes locally to inspect every pose and calculate comparisons at the same sites. Each report includes the edited native actions, so a mark can be replayed with the public engine independently of the audit build.

```sh
PYTHONPATH=engine:bench python3 bench/shoreline_contact.py --case thaw --output /path/to/thaw --keep-tapes --arms 'Short tilt' 'Short tilt, no displacement'
PYTHONPATH=engine:bench python3 bench/shoreline_contact.py --case thaw-ii --output /path/to/thaw-ii --keep-tapes --arms 'Short tilt' 'Short tilt, no displacement'
PYTHONPATH=engine:bench python3 bench/shoreline_contact.py --output /path/to/thaw --compare-lanes
PYTHONPATH=engine:bench python3 bench/shoreline_contact.py --output /path/to/thaw-ii --compare-lanes
PYTHONPATH=engine:bench python3 bench/shoreline_contact.py --output /path/to/controls --controls 'Short tilt'
```
