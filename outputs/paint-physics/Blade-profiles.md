# Blade profiles

Issue [#4](https://github.com/HenryBranchAdams/bristle-paint/issues/4) · branch `tools/blade-profiles` · base `0e5252cf3bade37b58910f03823953a48f0dafdd`

Keep both profiles. Use **card** when a wide, straight face should lay a continuous band over a set, uneven painting. Use **compliant_edge** for a thinner coat across that relief or to move a greater share of a wet bank along the canvas. Use the ordinary **knife** when stronger pickup or a broken mark across existing height is useful. A flat brush remains useful for the sky, water, and shadow value masses, where long soft joins matter more than a loaded edge.

## Matched native panel

![Matched knife, card, and compliant edge in native color and raking light](evidence/blade-profiles/panel/comparison.png)

The upper lane compares a loaded pull on the same flat ground with four overlapping paint deposits. The deposits cured between passes, then set for 52 seconds before testing, beyond the supported 48-second cutoff at `open_seconds:4`. Transverse row means run from 21.4 to 42.3 µm. A clean high-pressure probe transferred zero paint and left the same RGB and height hashes on all three arms.

The test blades use width 34, depth 14 and capacity 200. The slope pull uses 170 volume of tagged paint, pressure .90, and lean .12 for each blade. All coverage figures use the same 1,540-site interior crop and require more than 1 µm of new paint. The lower lane starts with the same separately charged wet beds with mean depths of 12.40 and 20.68 µm before the pass. The clean blade advances at .99 pressure and -.85 lean, then reverses eight saved pixels at that same pressure and lean within the same stroke. The right coupon receives paint from that stroke with no reload.

| Native measure | Knife | Card | Compliant edge |
| --- | ---: | ---: | ---: |
| Loaded slope, sites above 1 µm | 683 | 1,540 | 1,540 |
| Loaded slope, mean new film in µm | 3.73 | 11.93 | 6.42 |
| Loaded slope, range of transverse row means in µm | 2.0–8.8 | 9.8–14.9 | 6.0–6.4 |
| Forward thin / thick residual mean in µm | 10.61 / 16.34 | 10.70 / 16.57 | 10.43 / 15.47 |
| Forward displacement in native volume | 8.21 | 7.10 | 21.51 |
| Forward pickup in native volume | 37.26 | 29.14 | 35.25 |
| Additional pickup during pressed return | 0.78 | 0.53 | 0.86 |
| Tagged volume delivered to receiver | 34.05 | 23.59 | 24.24 |

Reducing pressure from .90 to .58 at the same lean lowered mean film from 11.93 to 8.71 µm for the card and from 6.42 to 0.94 µm for the compliant edge. Increasing lean from .12 to .86 at the original pressure narrowed contact in the direction of travel and lowered means to 4.46 and 1.98 µm respectively.

Reducing the measured blade's maximum movement subdivision from .72 to .54 simulation units preserved the starting RGB and height hashes for the prepared coupons. The coverage counts stayed fixed and mean films changed by at most 0.05 µm. The compliant edge still moved the most paint, at 19.09 volume versus 9.45 for the knife and 6.65 for the card. Its thick-bank mean residual stayed below the card's (16.49 versus 17.18 µm), while the refined knife left the thinnest residual at 14.87 µm. All three still carried tagged material to the receiver.

A forward ridge was visible locally at the original step. The compliant terminal band's peak height gain dropped from 1.60 µm to 0.001 µm on refinement. Its pickup also dropped from 35.25 to 28.58. A continuous return recovered little additional paint in both runs. The supported choices are the compliant edge's thin, even spread on the set slope and greater gross wet displacement. Predictable terminal ridge height and robust incremental pickup on a short return remain open.

Total and tagged ledgers at each measured checkpoint record supplied, retained, canvas, and discarded volumes. Errors on the main and refined panels were below 0.000008 native volume against a 0.001 test tolerance. Each retained load stayed within its declared capacity, and the final wipe emptied the test blade. [Native panel data](evidence/blade-profiles/panel/measurements.json) · [Finer-step data](evidence/blade-profiles/panel/refined-measurements.json)

### Three-step ridge check

The same bank replayed with identical RGB and height at movement limits of 0.72, 0.54 and 0.36 simulation units. The compliant edge gave the following results after the continuous return. Gained and lost volume are the positive and negative sums of height change in the wet-bank crop, converted using the saved 100 µm cell pitch. The front strip is a separate region.

| Movement limit | Front strip peak gain, µm | Front strip net change, mm³ | Wet-bank gained / lost, mm³ | Wet-bank gain peak, canvas x/y | Receiver, tagged native volume |
| ---: | ---: | ---: | ---: | :--- | ---: |
| 0.72 | 1.595 | −0.000131 | +0.001930 / −0.058303 | 76 / 93 | 24.24 |
| 0.54 | 0.001 | +0.00000013 | +0.001486 / −0.046477 | 77 / 64 | 21.27 |
| 0.36 | 1.715 | +0.000381 | +0.001724 / −0.031489 | 81 / 66 | 16.13 |

The front peak reappeared at the finest step, and the receiver lost a third of its tagged paint between the coarsest and finest runs. A smaller step alone does not stabilize this gesture. Keep the published blade settings. A follow-up can isolate the moving front from scraping by measuring the same samples before the return and recording paint pushed ahead separately from paint removed onto the blade.

## Tidal Sill

![Tidal Sill with card and matched ordinary-knife control at native scale](evidence/blade-profiles/tidal-sill/comparison.png)

The sky and water open toward the right of a dark headland. After setting the [flat-brush block-in](evidence/blade-profiles/tidal-sill/card-block-in.png), a single loaded card pull paints the lighter shelf in the foreground water. Slight changes in edge orientation follow the shelf. The identical rigid-knife gesture leaves barely any warm color in the deep foreground. At the end of that gesture the canvas held 109.61 tagged volume over 2,742 sites above 0.01 native tracer depth for the card, and 0.30 over 49 sites for the knife. The comparison pairs native 236 × 146 RGB and raking light at normal scale. [Card ledger](evidence/blade-profiles/tidal-sill/card-balance.json) · [Knife ledger](evidence/blade-profiles/tidal-sill/knife-balance.json)

## Journal and rendering handoff

| Replay | Journal | Paired native capture | Revisions | Samples |
| --- | --- | --- | ---: | ---: |
| Tidal Sill | [card.sqlite](https://github.com/HenryBranchAdams/bristle-paint/blob/e9f62f0/outputs/paint-physics/evidence/blade-profiles/tidal-sill/card.sqlite) | [manifest](https://github.com/HenryBranchAdams/bristle-paint/blob/e9f62f0/outputs/paint-physics/evidence/blade-profiles/tidal-sill/native/manifest.json) · [fields](https://github.com/HenryBranchAdams/bristle-paint/blob/e9f62f0/outputs/paint-physics/evidence/blade-profiles/tidal-sill/native/fields.bin) | 31–46 | 59 |
| Compliant panel | [compliant-edge.sqlite](https://github.com/HenryBranchAdams/bristle-paint/blob/e9f62f0/outputs/paint-physics/evidence/blade-profiles/panel/compliant-edge.sqlite) | [manifest](https://github.com/HenryBranchAdams/bristle-paint/blob/e9f62f0/outputs/paint-physics/evidence/blade-profiles/panel/native/manifest.json) · [fields](https://github.com/HenryBranchAdams/bristle-paint/blob/e9f62f0/outputs/paint-physics/evidence/blade-profiles/panel/native/fields.bin) | 17–28 | 55 |

Both captures pair native RGB and ground-inclusive float32 height at 100 µm pitch. Study replay reproduces the saved-journal manifests and payloads byte for byte. The cloud host has FFmpeg but lacks Cargo and the pinned Rust toolchain. The FFrames render command stopped at its prerequisites check. The local FFrames runtime rendered both captures at their saved physical scale. [Tidal Sill, 3.80 s](evidence/blade-profiles/tidal-sill/tidal-sill.mp4) · [Compliant panel, 4.00 s](evidence/blade-profiles/panel/compliant-edge.mp4)

- Engine `e9a6e830bfeb968b991b04809c7631c6c1e77ff7fd029abce8ee8b327b88ef2d`, kernel `6b3c84b85ae82d7e`.
- Isolated finer-step engine `6e1fac2ef2703e713442de09bdf0e40a5449ce2a04f4a2116827498acf51c31a`, kernel `c78a3f2853415816`.

```sh
out=work/blade-profiles
python bench/blade_profiles.py "$out/panel"
python bench/blade_profiles.py --refine "$out/refined"
python bench/blade_profiles.py --refine --movement-step .36 "$out/refined-036"
python bench/blade_profile_passage.py "$out/tidal-sill"
printf '{"op":"quit"}\n' | python paint.py serve "$out/tidal-sill/card.sqlite" --study "$out/tidal-sill/card.json"
python paint.py relief-replay capture "$out/tidal-sill/card.sqlite" "$out/tidal-sill/native" --journal --after 31 --every-ms 45
printf '{"op":"quit"}\n' | python paint.py serve "$out/panel/compliant-edge.sqlite" --study "$out/panel/compliant_edge.json"
python paint.py relief-replay capture "$out/panel/compliant-edge.sqlite" "$out/panel/native" --journal --after 17 --every-ms 45
python paint.py relief-replay render "$out/tidal-sill/native" "$out/tidal-sill/replay.mp4" \
  --cpu --long-edge 944 --fps 30 --light 315 23 --hold 1
```

## Contact, compatibility, and integration

Use `kind: "knife"` and optionally `profile: "card"` or `profile: "compliant_edge"`. The journal stores geometry, capacity, profile version 1, the version's fixed flex limit, and timed actions. The card shifts its plane to a midpoint datum from the ground plus time-aware firm paint height, with no local flex. It has straighter ends and retains a broad face as lean increases. The compliant edge follows local changes in that support within ±45 µm at full pressure, proportionally less at lighter pressure. It has a narrower face, a smaller coating gap, and favors direct displacement. Both use the same existing release, collect, and push helpers and the same retained mixture. Width and depth remain limited to 1–256 simulation units each. The raster contact has a half-cell floor on depth, clips at the canvas edge, and a push whose destination falls outside the canvas leaves the source alone. The coefficients are qualitative.

A raised-underpaint control compares a 52-second explicit wait with a 52-second zero-pressure stroke at the same timestamp. Both profiles now use the engine's time-aware firm surface, including paint that aged untouched. The card deposited 170.00 native volume in both runs, with a maximum slope-crop height difference of 0.0000039 µm. The compliant edge deposited 97.10886 in both runs with identical heights. This preserves the profile selection results. All plates and captures use the corrected kernel.

Omitting profile metadata uses the old rigid contact calculation, including its original clearance. The exact base journal identity is accepted only for tool specifications without profile metadata. A journal made on the base kernel replayed to identical 14-sample RGB and height payloads and retained its original revision chain. The old and new native knife panel RGB and rake PNGs matched on this host. The brush and rigid-knife fixture checks passed, as did the 13-test native unit suite. Three legacy brush images matched the archived renderer on the same cloud host. The stored wet-crossing reference showed the previously documented seven one-channel, one-level pixel differences. Existing older compatibility entries and the retained-mixture checkpoint format are unchanged.

The combined build reconciles the blade profile and flex values with the sponge seed, and preserves the width-only brush path. It verified the archived mixed journal, retained-knife continuation and 51-action *Cutbank at Dusk* against the original solver. Use the source studies to create a journal on the combined kernel. The linked archived journals retain the blade branch’s engine identity. [Combined release verification](Tool-development.md#tool-family-release)
