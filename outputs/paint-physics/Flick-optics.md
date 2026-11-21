# Thin oil on gray ground and measured oil tints

The pale center of the simulated flick has an optical cause as well as a deposit problem. Changing the optical law on the same material moved its loaded center from near-neutral RGB (181, 182, 174) to warm (203, 187, 176), against (218, 188, 175) in the footage. More of the thin margin became visible. Combining a pigment-specific response with the narrower moving fan improved central color and reduced excess margin coverage. The long, broken tracks at lift still differ from the real mark. The general artist preset keeps its existing response. [Recommended flat](../../studies/contact-clock-flat.json) · [Earlier transfer and surface controls](Flick-body.md)

![Filmed oil with native details beside four matched experiments in changing fan width and the pale pigment's response. Top row is light load, lower row heavy.](evidence/flick-optics/Fan-and-pigment.png)

## Changing the light response of the same deposit

The filmed-flick fixture uses the artist contact settings with a 50-pixel flat. Within each load and support, all branches replay the same sampled pigment and ground colors, contact clock, motion and lighting. The comparison verifies identical hashes of the paint, mobile and bound material, tagged pigment, surface relief and brush inventory. Paint and tracer ledgers also match through two subsequent clean prints. Replaying from the bare ground applies each optical rule even to color folded into the backing during the stroke. The fitted-pink views of the ordinary fan reproduce through the public renderer. The 25% narrowing is the same timed movement experiment used previously. Both fan branches share their material state through the hold. [Optics and equal-contrast trials](evidence/flick-optics/optics.json) · [Combined color and fan trials](evidence/flick-optics/combined.json)

| 86% loaded flat on prepared proxy | Dense-body RGB error | Visible sites in photographed margin | Faint / strong width error, px | Broken tail length, px |
| --- | ---: | ---: | ---: | ---: |
| Recommended flat | 17.6 | 1,569 | 22.1 / 10.3 | 18 |
| Same deposit, fitted pink | 10.7 | 1,814 | 26.5 / 15.6 | 16 |
| Narrower fan, current optics | 17.9 | 1,081 | 16.7 / 9.4 | 17 |
| Narrower fan, fitted pink | 11.2 | 1,254 | 20.6 / 12.0 | 18 |
| Filmed oil | — | — | — | 44 |

RGB errors are mean absolute display-code differences in the fixed dense region. The widths count sites above the fixed color thresholds in each row. The tail length uses the last contiguous broad row and the last row meeting the faint-site criterion. The fitted narrow brush delivered 99.04 and 90.57 native volume units to its clean prints. The ordinary fan delivered 98.65 and 90.39. Both optical views read exactly the same deposits on each branch.

The current law uses the pigment's three display-channel densities to set how quickly the ground disappears in each channel. Weak red absorption in a pale pink lets too much gray persist in red. Two controls use equal extinction in all three display channels or a finite Kubelka–Munk film in linear light with equal scattering and channel-specific absorption. The latter takes the sampled pigment as its opaque limit. At equal nominal optical length, that two-flux film reduced the loaded body's error from 17.6 to 9.9 and increased the excess margin count to 1,901. Matching average central contrast to the original isolates hue from simply increasing opacity. The RMS error perpendicular to the ground-to-paint color axis was 12.2 codes for the current law, 4.1 for equal extinction and 6.9 for equal scattering. Matching this one contrast does not determine physical thickness. [Matched whole strokes and crops](evidence/flick-optics/Frozen-flick.png)

## Reading the filmed color independently of handle motion

In three flicks from Nic Thurman's demonstration, the change in green between bare ground and the final frame selects a position on a thin-film color curve. Red and blue can then be predicted without assuming a local pressure or deposited depth. Bins cover 20–80% of the green change. Previously painted sites and their two-pixel fringes are excluded. Mean errors weight the six green bins equally within each mark. The RGB pigment endpoint is sampled once from the first flick. Each mark uses its own observed bare ground and corrects a frame-wide background shift. These are three gestures from one filmed session. The other two were previously inspected for stroke shape. Unresolved area coverage, camera processing and optical thickness can all influence the color curve. [Original footage](https://video.wixstatic.com/video/11ea1a_aeecef7542dc4d3187c85dac3ccd08a8/720p/mp4/file.mp4) · [Native regions and errors by bin](evidence/flick-optics/filmed-color-path.json)

| Mean absolute red / blue error, display codes | First flick | Second flick | Third flick |
| --- | ---: | ---: | ---: |
| Current law | 25.9 / 7.1 | 20.4 / 8.4 | 25.5 / 10.6 |
| Equal extinction | 7.1 / 3.5 | 5.3 / 4.8 | 9.5 / 7.5 |
| Two flux, equal scattering | 14.1 / 4.6 | 9.8 / 6.1 | 15.0 / 8.6 |
| Two flux, relative scattering fitted on first flick | 5.8 / 3.2 | 5.7 / 4.1 | 8.4 / 6.8 |

The fitted relative red, green and blue scattering rates are 1.85, 1.00 and 0.73. Green's absolute rate was chosen to retain the current renderer's half-green point over the sampled gray. They are effective RGB coefficients for this appearance. The paint lot, physical thickness and camera response in the footage are unknown. [Replayable fitted-pink palette](evidence/flick-optics/flick-pink.json)

## Testing the optical assumptions on measured oils

Delft's measured dried oil drawdowns supply black- and white-backed regions of named pigments in boiled linseed oil. Across ten pure paints, fit each generic model's three-component opaque color and one optical length to the white-backed sample and one black-backed channel. Predict the two remaining black-backed channels and cycle which channel is supplied. The mean held-channel absolute error was 11.7 codes for the current law, 16.2 for equal extinction and 14.2 for equal scattering. Several hiding paints have poorly constrained optical lengths. In a separate cochineal-over-vermilion preview, a fit to nominal 10 and 100 µm layers predicted red 165.5, 167.5 and 165.2 for the 50 µm glaze, respectively, versus 160.5 observed. These data favor distinguishing specific material preparations. [Delft source and recovered card regions](../flat-oil-layers/README.md) · [Cochineal measurements and photographic limitations](../flat-oil-layers/evidence/held-glaze.json) · [Numerical slab and specimen checks](../../bench/flick_optics.py)

**One measured tint materially improved prediction.** Fit independent absorption and scattering in three linear-light bands using each pure paint over both measured backings. The 17 eligible white tints on two backings gave mean ΔE₀₀ of 13.2, against 15.8 for a fitted native model and 12.5 for simple interpolation of measured reflectances. Treating a below-noise backing difference as one half to twice the measured local variation moved the band-specific result from 13.8 to 12.3. A single nominal thickness cannot identify an opaque paint's absolute attenuation precisely. The nominal 200 µm drawbar gap supplies neither a local wet nor a local dry thickness.

Eight paints also have both a one-third tint and a separate near-half tint. Use the one-third measurement and the pure pigment as the two endpoints, then interpolate coefficients to predict the near-half specimen on its local white and black backings. The mean ΔE₀₀ fell from 15.5 with pure endpoints to **3.2**, improving all 16 readings. Interpolating measured reflectances between those closer endpoints gave 4.0. For the near-half red lake on black, the pure fit predicted RGB (214, 193, 175), the nearby-tint fit predicted (203, 137, 147) and the measurement was (210, 128, 144). These held mixtures were excluded from the fit. They come from an existing research collection already used for evaluation. The interpolation assumes that paint mass fractions approximate volume fractions. [All predictions, backings and sensitivity](evidence/flick-optics/held-tints.json)

![Measured near-half tints and predictions from pure paints or a measured one-third tint, on black and white cards](evidence/flick-optics/Held-tints.png)

## Using the measured-paint study

The experimental study loads lapis, lays a stripe, wipes, and crosses it with the measured one-third red-lake and titanium-white tint. The same flat delivers 20.51 and 7.49 units of tagged lapis to the two subsequent prints. The eight-action recipe retains the artist support, its scale and the contact settings. The optical palette uses the directly measured premix and lapis endpoints. It applies 0.2 nominal drawdowns per native depth unit by assuming 40 µm of simulated paint corresponds to one fifth of the nominal applicator gap. The alternative scales 0.05 and 1.0 illustrate the uncertainty in visible coverage. Each view preserves the full brush inventory, pigment balance and last-stroke transfer. [Scale sensitivity on the same crossing and receiver prints](evidence/flick-optics/Measured-oil.png) · [Study](../../studies/delft-lapis-lake.json) · [Palette and source](evidence/flick-optics/lapis-and-lake.json)

Render it from the repository root.

```sh
python3 paint.py render studies/delft-lapis-lake.json lapis-lake.png --film-palette outputs/paint-physics/evidence/flick-optics/lapis-and-lake.json
```

**Next comparison.** The loaded band's color and the shape of its faint boundary can now be tested independently. Use one documented light oil, measure a tinted intermediate as well as its constituents, and register local thickness on black, white and the actual primed ground. For motion, freeze the fitted pink and inspect where the last few contacting hairs depart from the filmed tail. Check those contacts and deposited depth against new flat-brush observations before adopting a different fan law.
