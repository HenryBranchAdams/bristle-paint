# Returning through a fresh oil mark

The artist can lift the flat, touch its own mark again and carry some of that paint onward. The recommended flat now gives the same result when that lift is recorded inside one action or used to divide the gesture into two actions. Previously a short return could pick up zero in the first encoding and a substantial amount in the second.

## One charge, a return and two prints

We loaded opposite halves of the 3 mm flat with tagged blue and red. It moved outward, lifted, returned along the same line and printed at two clean locations without wiping or reloading. The event trace identifies paint taken back from the trail. The blue printed later includes both the original brush load and recovered blue. Material and donor ledgers were checked after the return and each print.

On the effective primed-cotton ground the outward leg measured 1 mm. The pressure reached 0.62 on the outward leg, fell to zero at 240 ms and returned to 0.58. The resting flow solver was disabled to isolate contact. Amounts below are native simulation volume units.

| Return over the 1 mm trail | Gross pickup | Blue picked up | Blue on first print | Blue on second print |
| --- | ---: | ---: | ---: | ---: |
| Previous flat, lift within one action | 0.00 | 0.00 | 63.94 | 55.91 |
| Previous flat, identical lift across two actions | 33.59 | 16.69 | 67.66 | 57.03 |
| Recommended flat, either encoding | 33.59 | 16.69 | 67.66 | 57.03 |
| Recommended flat, turn while still pressed | 0.00 | 0.00 | 64.09 | 55.83 |

The tuft and canvas agreed at the lift in the two encodings. Previously, only the separate action began a new contact and made the last pass accessible. The new `lift_off` setting starts a contact at the recorded release and subsequent landing. It keeps the brush's charge and elapsed time. On the 0.4, 1 and 5 mm trials, both encodings now give identical transfer records, amount and donor fields, RGB channels and two blue receipts on both supports. The 1 mm prepared case included 1,411 sites that received paint from multiple tips before the return. A separate regression runs the recommended leveling solver and checks four ways of dividing an airborne translation and roll. It compares all observed hair states as well as the painting through both prints.

A separate 64 ms hover exposed an airborne sampling error. The tuft had been relaxing once per reported pose. Sending 16 equal hover intervals instead of one changed an RGB channel by as much as 131 levels on the next mark. In the starter the airborne tuft now relaxes over elapsed time, using the existing model's relaxation at its nominal sample interval. The isolated two-color return gave identical pixels across one, two, four, eight and sixteen intervals, with a spread below 0.00003 native units of retained blue. With leveling enabled in the separate single-color regression, six pixels differed by one channel level. The effective airborne recovery time still needs a physical measurement. [Elapsed-time and per-sample controls](evidence/return-contact/hover.json)

The images show the 5 mm return at native pixel size. The columns are a pressed turn, a full lift within one action, and the identical lift divided between two actions. The smooth control is above the prepared proxy.

![Earlier flat on smooth and prepared ground](evidence/return-contact/Return.png)

![Recommended flat with the same gestures](evidence/return-contact/lift-off.png)

The repeated bands and blunt edges are conspicuous in these isolated marks. They can help locate a replay error. Their appearance alone cannot establish the right pickup mass for an oil-loaded flat. [Earlier amounts](evidence/return-contact/baseline.json) · [Current amounts and material differences](evidence/return-contact/lift-off.json)

## What happens without a full lift

The 1 mm pressed return collected zero on both surfaces. A passive probe followed cells that still held paint protected as part of the active pass. It recorded a return with positive pickup footprint after a gap in all the moving hairs' local tip, flank and sheet exchange footprints. Each interval starts at the first absent sample and ends at the last absent sample. Multiple hairs in a sample count as one occupied interval.

| Surface and gesture | Wet sites revisited after more than 60 ms | Same count at half the movement step |
| --- | ---: | ---: |
| Smooth, turn back | 72 | 50 |
| Prepared, turn back | 76 | 42 |
| Smooth, continue straight | 0 | 0 |
| Prepared, continue straight | 0 | 0 |

The short return can reach wet sites that the current travel-distance rule still protects. The counts depend on the numerical sampling. Inter-hair films and pinned wet feet have separate transfer paths, so the probe alone cannot establish complete physical separation. On the lifted prepared return, halving the handle and hair travel steps changed gross pickup from 33.59 to 32.14, about 4.3%. The two encodings continued to agree, including when the return moved sideways by 0.9 mm. [Footprint probe](evidence/return-contact/local-revisits.json) · [Movement sampling](evidence/return-contact/movement-sampling.json)

Next, test whether allowing pickup after a locally vacated wet footprint improves reworking on the pressed reversal. Include pinned films and overlapping hairs, keep the straight continuation as a control, and check the two prints and movement-step sensitivity. The smooth and prepared observations here are simulations. Physical pickup quantities still require the registered oil, load, ground and receiving prints described in the [working-surface experiment](Roadmap.md#the-prepared-canvas-is-part-of-the-contact-model).

## Replay

From the repository root, run the public regression with `python3 paint.py regress --strict-reference`. The research scripts below use the scientific Python environment for the other paint studies.

```sh
python bench/return_contact.py
python bench/return_footprint.py
```

The original lift rule remains available in previously saved configurations. The preceding release's journal was forked and replayed with its revision ID intact and zero changed pixels. [Journal check](evidence/return-contact/prior-journal.json) · [Release checks](evidence/return-contact/verification.json)
