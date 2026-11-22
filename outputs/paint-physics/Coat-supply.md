# What the outer coat can deliver on later pulls

I tested whether a contacting bristle can use the paint in its tip to replenish a thin outside coat. The trial reserves half the existing skin capacity for this exchange. It approaches a shared fractional fill while the tip bears on the surface, with less flow during unloading. One arm uses the current interior recharge time and another uses one quarter of that time. A further arm counts paint held in the sheltered pocket toward the exterior stock. The trial moves the original paint and pigment between stores. It adds no paint to the brush. These settings test the route rather than calibrate it for a particular oil.

## A firmer wipe gains body across three pulls

| Third pull, prepared proxy at 50 µm | Oil-fast | Coat refill | Rapid refill | Count sheltered coat |
| --- | ---: | ---: | ---: | ---: |
| Firm edge wipe, gross deposit in native units | 69.59 | 87.38 | 95.87 | 84.89 |
| Firm edge wipe, mean wet body thickness | 3.74 µm | 4.71 µm | 4.84 µm | 4.56 µm |
| Firm edge wipe, remaining backing contrast | 63.4% | 59.3% | 59.6% | 60.3% |
| Light even wipe, mean wet body thickness | 0.53 µm | 0.60 µm | 0.60 µm | 0.57 µm |
| Light even wipe, remaining backing contrast | 91.0% | 89.9% | 89.9% | 90.4% |

Each set uses one charge for three pulls. The two-backing test changes only the support color and checks that the paint and brush states remain identical. The light third body contains paint at every site and shows roughly 90% of the original backing contrast. At 25 µm it still contains a continuous film. The increase in the firmer pull survives finer movement steps and the 25 µm material grid on both supports. The regular refill lowers its transverse color correlation from 0.808 to 0.777 at one third of a brush width. No thick track in that body meets the break-and-resumption criterion. The first loaded pull also gains paint. [Successive-pull measurements](evidence/coat-supply/clean.json) · [Two-backing measurements](evidence/coat-supply/backings.json)

![Three firmer pulls from one charge on prepared ground. Columns show oil-fast and three trial refill rules.](evidence/coat-supply/Prepared-pulls.png)

## A weaker print can leave more donor in the brush

Counting sheltered paint on the standard wet crossing leaves 34.09 units of blue on the brush at lift, up from 33.35 with oil-fast. The exposed coat holds 28.94 units of blue in 93.40 units of paint, down from 29.20 in 80.37. The first print gives up 18.86 units of blue, down from 20.51. The second gives up 7.27, down from 7.37. When the extra refill is used only for the prints after an ordinary crossing, the first and second give up 19.22 and 7.00 units. That comparison starts the first print from exactly the original brush and canvas state. Both the crossing and the receiving stroke contribute to the early blue deficit. The pressure-driven volume during the crossing is within 1.1% under this arm at all three samplings. [Crossing and receiver measurements](evidence/coat-supply/wet.json) · [Switched rule and brush-store accounting](evidence/coat-supply/switched-wet.json)

The three archived late water marks in *Thaw at Dusk II* follow earlier pulls from the same charge over accumulated paint. Ordinary refill raises gross delivery on each pass. Long tracks remain in the native crop. Counting sheltered paint reduces the effect to less than 0.4% per pass at both movement samplings. It preserves the existing appearance there and leaves almost all of the stronger body confined to the clean coupon. Keep refill experimental. [Held-out painted passage](evidence/coat-supply/Painted-water.png) · [Native readings](evidence/coat-supply/painting.json)

## Wet ridges contribute little to the direct grain gate in these marks

A separate test takes freshly laid relief out of the direct tip's grain calculation. A second arm uses the firm surface there. Both keep the current free-surface geometry for overlap and pickup and keep the current flank and lift rules. They test whether the direct grain calculation rewards a track simply because that track has just been painted.

On the wipe controls, changing to firm relief alters gross delivery by less than 0.8%. Strong late tracks remain continuous in both arms. On three later water marks from *The Last Light on the Sound*, the maximum RGB change is three codes at either movement sampling. [Successive pulls](evidence/coat-supply/film-clean.json) · [Tagged crossing](evidence/coat-supply/film-wet.json) · [Held-out painting readings](evidence/coat-supply/film-painting.json)

The loaded, light, wet and set passes were also matched on smooth and modeled primed ground and four measured patches of solid oil on canvas paper. Each support uses the same paint and gesture at 50 and 25 µm. The grain change begins on the final pass so that the wet and set arms start from the same underpaint in both replays. Across the 48 matched conditions, mean deposited thickness changes by at most 0.070 µm and mean backing contrast by at most 0.68 percentage points. The largest visible response is on a light pass at 25 µm over the fourth measured patch, where 7,891 of 114,688 pixels change by at least five RGB codes. Some groove details shift and the long tracks and rounded ending persist. Keep the current grain rule in oil-fast. [Measured support provenance](Measured-underpaint.md) · [Matched surface measurements](evidence/coat-supply/surfaces.json)

![The most responsive measured patch at its 25 µm material pitch.](evidence/coat-supply/Surface-detail.png)

## Reproduce

Run from the repository root with NumPy, Pillow and the native compiler. The controls build temporary kernels from the current source. The two prototype mechanisms leave the released model on its existing settings.

```sh
PYTHONPATH=engine:bench python3 bench/tip_to_coat.py clean work/coat-clean --fine
PYTHONPATH=engine:bench python3 bench/tip_to_coat.py backings work/coat-backings
PYTHONPATH=engine:bench python3 bench/tip_to_coat.py wet work/coat-wet --fine
PYTHONPATH=engine:bench python3 bench/tip_to_coat.py switched-wet work/coat-phase --fine
PYTHONPATH=engine:bench python3 bench/tip_to_coat.py painting work/coat-painting
PYTHONPATH=engine:bench python3 bench/film_as_tooth.py clean work/grain-clean --fine
PYTHONPATH=engine:bench python3 bench/film_as_tooth.py wet work/grain-wet --fine
PYTHONPATH=engine:bench python3 bench/film_as_tooth.py painting work/grain-painting
PYTHONPATH=engine:bench:outputs/paint-physics/bench python3 bench/film_as_tooth.py surfaces work/grain-surfaces
PYTHONPATH=engine:bench:outputs/paint-physics/bench python3 bench/film_as_tooth.py surfaces work/grain-detail --detail
```

For physical validation, weigh a light and a firmer print from the same documented charge, record the local wet thickness and the backing response, then measure donor left on the brush after the crossing and after each receiver. Those readings can distinguish a lack of paint in the transferable film from a full film whose paint stays on the brush.
