# When an oil painting looks muted

Judge the paintings before opening a single crop. Use Daniel Ibañez’s portrait in physical oil and Rebelle 8 as the artistic reference Henry chose. Show the candidate paintings at the same ordinary viewing size, with names hidden, each in its own intended finish. Ask where the eye lands, which edge turns the face, and whether the lightest stroke feels like loaded paint. Record the choice, tie or uncertainty and the location before revealing settings. The artist painted the portrait twice. The two versions give us an artistic target, while the controlled comparisons below can identify a cause. [Ibañez’s three-part demonstration](https://community.wacom.com/en-cl/digital-vs-traditional-painting-with-daniel-ibanez/) · [Bristle’s anonymous review and holdouts](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/evaluation/VISUAL.md)

## Six comparisons on one small panel

Use a split light/dark ground, an opaque blue–yellow series with a white tint, a thin colored coat, a broken scumble and one thick light beside dark paint. Save the bare paper first. Keep the original native-size Rebelle beauty image with its paper, chosen environment and settings intact. Work from a frozen copy for each display change. Use the same crop, camera, exposure and native-pixel scale across a pair. For cross-application gestures, match visible stroke width within 15% and physical scale within 5% where known. Keep both default passes and allow the same three logged tuning attempts per application. [Matched-paint protocol](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/evaluation/PAINT_COMPARISON.md)

| Question | Change one thing | Observation that distinguishes the cause |
| --- | --- | --- |
| **Does the opaque mixture have the right color?** | Compare clean, thoroughly premixed interiors at five proportions between the same measured tube endpoints. Repeat with white. Compare Rebelle Pigments on/off in otherwise identical, separately prepared layers. Use uniform color and verify the thick patch gives the same reading over both grounds. | A wrong hue or lightness trajectory here implicates premixing. Record CIEDE2000 color difference (ΔE₀₀) under D65 daylight and the CIE 2° observer. In a wet crossing, transferred proportions and incomplete mixing also affect appearance. [Pigments layer controls](https://www.escapemotions.com/products/rebelle/manual/8.4/starting-painting/pigments/) · [Physical swatch measurements](https://library.imaging.org/admin/apis/public/api/ist/website/downloadArticle/ei/32/5/art00007) |
| **Does a thin coat let the right amount of underpaint through?** | Apply the same formulation and three film thicknesses across both grounds. Include a zero-paint control. Compare a uniform thin coat with a broken scumble, and swap the order of two different coats at fixed amounts. In Bristle, use the same saved coat stack in deposited, reversed and premixed order. | For a hiding paint, the light/dark backing difference should narrow as a continuous coat thickens. A glaze changes color even at occupied sites. A scumble can expose the unaltered base in gaps. Measure backing contrast in covered sites and the fraction of bare sites separately. The Delft oil drawdowns supply real black/white backing data. Their 200 µm applicator setting leaves final local thickness unknown. [Delft preparation and scans](https://github.com/rubenwiersma/painting_tools#faq) · [Bristle ordered-coat experiment](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/outputs/flat-oil-layers/README.md) |
| **Is there a ridge to light?** | Take registered transects through the body and lift. Render the saved surface at two oblique light directions with the camera stationary. In Bristle repeat with geometry flattened and with unlit color. | Report peak location, ridge spacing divided by stroke width, and continuity into the tail. A raised ridge retains its field location as bright and dark flanks change with the lamp. If a stripe survives flattening, check unlit color and a uniform-finish control before assigning it to pigment. A missing peak in the native height field calls for a deposition investigation. [Bristle native surface and datum](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/integrations/web-viewer/SURFACE.md) · [Matched rake and flat controls](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/integrations/fframes/README.md) |
| **Is the problem the light or finish?** | First reproduce the vendor’s red-impasto pair with **RealShader on in both**, SoftShadows off/on. Inspect the white support immediately outside the stroke. Then fix shadows and swap Environment 2, Environment 1 and Legacy. Finally hold the environment fixed and vary Gloss alone. Use a Bristle fresh-oil Studio pass and a rake of the same revision. | A soft dark edge cast onto the support can appear with an unchanged ridge. An environment or gloss change can move or broaden a reflection, wash out dark paint or clip a pale accent. Record shadow reach and highlight width in native pixels and as fractions of stroke width, plus the fraction of clipped pixels. Require the underlying color and height to repeat. The manual describes Environment 1 as the most reflective and 2 as the subtler default. [Vendor’s shadow-only image](https://www.escapemotions.com/blog/rebelle-8-realistic-oil-shader-with-soft-shadows) · [Visual Settings](https://www.escapemotions.com/products/rebelle/manual/8.4/interface/panel-visual-settings/) |
| **Did enlargement supply the detail?** | Fix RealShader, environment, shadows, framing and paper. Toggle NanoPixel on/off. Compare the same source rectangle at 1:1 and at 4× against an ordinary enlargement using a named filter. Repeat on the blank paper. | If a repeated pattern appears on the enhanced blank, or a supposed groove appears only in the enlarged composite, classify it as presentation detail. Check the per-layer color and native bump for a counterpart. A Rebelle developer places NanoPixel after native brush interaction. In Motion IO its switch applies to saves of the rendered canvas. [Developer’s account](https://www.escapemotions.com/community/forum/t/44581/pixelation-artifacts-with-oil-acrylic-brush-image-design) · [Export switch](https://www.escapemotions.com/products/rebelle/motionio_doc/reference/json_events_reference/#set_engine_params) |
| **Does the gain survive delivery?** | Return to the full passage in a fresh subject. Show both intact finished views at the agreed normal size, then at phone size with equal framing, output profile, sampling and viewing distance. For a movie, compare decoded frames to their stills and look at the moving light. | Record whether the focal turn, lost edge and thick accent still read, and whether quiet paint acquires flicker or sparkle. A preference confined to the 4× crop supports a close-up benefit. A color change confined to the encoded delivery points to its filtering, transfer or codec. Bristle provides an exact native RGB proof alongside an antialiased relit still and an encoded movie. [Color and delivery contract](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/outputs/paint-physics/Output-fidelity.md) |

**Keep the fields interpretable.** Rebelle Pro’s 16-bit EXR heightmap omits paper and color. Its GUI recipe for matching color sets Impasto Depth to zero, disables SoftShadows, and optionally removes paper texture. Label that view *least shaded*. Motion IO exposes layer RGBA and separate bump fields. Its rendered `rgba_canvas` includes paper, shadows and highlights. Bump has a 16-bit code range of 0–65,535, with about 0–10,000 usual. Record actual file type and range, alpha handling, and any color transform. RGBA EXR export defaults from sRGB to linear. On Bristle, unlit RGB8 sRGB already includes visible backing. Subtract registered ground from float32 free-surface height to get paint thickness in µm. Preserve each application’s scale. A common renderer needs an explicit displacement scale and can only support cross-application height in µm once Rebelle’s scale is calibrated. [Rebelle GUI export](https://www.escapemotions.com/products/rebelle/manual/8.4/creating-opening-saving/#heightmap-export-pro) · [Motion IO fields](https://www.escapemotions.com/products/rebelle/motionio_doc/reference/import_export_data/) · [Precision limits](https://www.escapemotions.com/products/rebelle/motionio_doc/reference/bit/) · [Bristle field contract](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/integrations/web-viewer/SURFACE.md)

## A physical check on opaque mixing

Sochorová and Jamriška’s 2021 method encodes arbitrary RGB as four pigment concentrations plus an RGB residual, averages the latent values and decodes the mixture. Section 5 explicitly limits the model to homogeneous opaque paint and leaves translucent layer compositing to future work. Rebelle 8.4 credits the authors and applies its Pigments switch both within the selected layer and against layers below. This establishes the lineage. To learn which implementation is in a particular Rebelle build, measure that build. Bristle’s ordinary path mixes three optical densities and separately computes coating over the backing. It also has an optional calibrated two-tube opaque readout and a separate finite-layer renderer. [Authors’ paper, §§3 and 5](https://dcgi.fel.cvut.cz/wp-content/wpallimport-dist/publications/pdf/publications-2021-sochorova-tog-pigments-paper.pdf) · [Rebelle credits](https://www.escapemotions.com/products/rebelle/manual/8.4/copyright-credits/) · [Native pigment and coating](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/src/bristle.cpp#L64-L115) · [Opaque readout](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/oil_mixture.py) · [Finite-layer renderer](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/finite_film.py)

I compared the authors’ public Mixbox 2.0 implementation with Asadi Shahmirzadi, Babaei and Seidel’s 286 weighed Old Holland oil swatches, and reproduced the existing Bristle results. The physical specimens were knife-mixed, dried and measured at 31 wavelengths from 400 to 700 nm with specular reflection excluded. All methods used the same daylight color target. Calibration used eight pure tubes and seven equal-mass tints with white. The 271 other measured recipes were held out. [Physical methods](https://library.imaging.org/admin/apis/public/api/ist/website/downloadArticle/ei/32/5/art00007) · [Author’s numeric data](https://www.azadehasadi.net/paintdatasets.html) · [Pinned public Mixbox implementation](https://github.com/scrtwpns/mixbox/blob/a1bdb75a668f638ba066aa74bfd32809ed7fef45/python/mixbox.py)

| Prediction | Mean ΔE₀₀ on 271 reserved recipes, lower is closer |
| --- | ---: |
| Bristle ordinary opaque mixture, with tube mass fractions used as volume fractions | 14.72 |
| Public Mixbox 2.0, with tube mass fractions used as mixing weights | 16.26 |
| Public Mixbox 2.0, one relative strength per tube fitted to its white tint | 12.46 |
| Bristle’s offline 31-band fit to the same eight pure spectra and seven tint spectra | 3.74 |

The 1:1 lemon yellow–French ultramarine sample makes the difference visible. Its measured daylight chip is `#185440`. Ordinary Bristle gives `#69640e`, public Mixbox gives `#5c7a2c` with the original weights, and the fitted spectrum gives `#1b5241`. Even granting Mixbox its best of 4,097 mixing weights **separately for each** of the 50 two-color recipes without white, its mean error is 5.54. The spectral fit uses the declared recipes and averages 4.00, winning 34 of the 50. This is an advantage for known tube identities and measured spectra. The public library results provide a reproducible comparison, while Rebelle’s complete painting pipeline still needs its own test. [Reproduce the spectral fit](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/outputs/paint-physics/bench/oil_mixtures.py#L102-L143) · [Daylight integration and color difference](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/outputs/paint-physics/bench/colorimetry.py) · [Author’s swatch archive](https://www.azadehasadi.net/publication_files/spectralDatasets.zip)

To reproduce, normalize each row of `oilmixtureportions.txt` by its sum and pair it with the same row of `oilspectra.txt`. Convert the pure spectra to D65/2° sRGB8 using the linked colorimetry. For Mixbox, average `rgb_to_latent` vectors by recipe weight and score `latent_to_rgb` output against the original measured Lab. For the tuned comparison, scan fractions from 0 to 1 in steps of 1/4096 against each equal-mass white tint, set the tube’s strength to the best fraction divided by one minus that fraction, keep white at one, and renormalize the weighted recipe. Use 0.01 wavelength smoothing for the spectral fit. Missing wet densities affect mass-to-volume comparisons. The dried spectra constrain diffuse color only. [Public library and examples](https://github.com/scrtwpns/mixbox/tree/a1bdb75a668f638ba066aa74bfd32809ed7fef45/python) · [Swatch authors’ methods](https://library.imaging.org/admin/apis/public/api/ist/website/downloadArticle/ei/32/5/art00007)

## A falsifiable way to exceed Rebelle

Test whether a named two-tube Bristle recipe can predict the color of a new oil mixture more closely than Rebelle 8 Pro at the same working cost. Supply both operators the same tube identities, measured endpoints, tint references and spectra, and the same calibration time. Seal a new batch of at least three binary families, including lemon–ultramarine and a warm pair. Weigh duplicate opaque mixes, let them dry for the same interval, and measure them with specular reflection excluded. Keep the recipes available to both operators and the intermediate mixtures’ measured answers hidden. Record both applications’ ordinary and tuned results. If a Rebelle control has no known mapping to tube proportions, sample its full mixing curve with fixed endpoints and give it its closest sampled chip per target as an additional, deliberately favorable comparison. Record the sampling interval and check the best neighborhood more finely. [Oil swatch methods](https://library.imaging.org/admin/apis/public/api/ist/website/downloadArticle/ei/32/5/art00007) · [Rebelle’s documented pigment controls](https://www.escapemotions.com/products/rebelle/manual/8.4/starting-painting/pigments/)

Predeclare mean paired ΔE₀₀ as the physical endpoint and use duplicate swatches to estimate measurement and preparation variation. Count a physical win only if Bristle beats the best sampled Rebelle curve by more than that variation on the reserved batch and improves at least two families. Then put those mixtures into a new painted passage and repeat the blind whole-painting ballot at delivery size. Report a color-prediction win separately if Henry sees a tie. Reject a rendering-only explanation whenever the opaque chip, covered-site backing contrast or native ridge profile is already wrong. A favorable highlight under one environment cannot repair any of those three measurements. [Bristle blind ballot](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/evaluation/VISUAL.md)

<details>
<summary>Reproduce the public Mixbox comparison from the two original downloads</summary>

From Bristle Paint commit `dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8`, save this block outside the checkout and run `python compare_optics.py /path/to/spectralDatasets.zip /path/to/mixbox.py`. Use NumPy 2, Pillow and pdfplumber for the repository’s existing benchmark module. The two SHA-256 checks fix the inputs. The two-color search grants a separate best weight to each held-out target. [Original swatch ZIP](https://www.azadehasadi.net/publication_files/spectralDatasets.zip) · [Exact Python source](https://raw.githubusercontent.com/scrtwpns/mixbox/a1bdb75a668f638ba066aa74bfd32809ed7fef45/python/mixbox.py)

```python
import hashlib
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

archive, source = map(Path, sys.argv[1:])
assert hashlib.sha256(archive.read_bytes()).hexdigest() == "cda35e5ab968bb18a05127c1b9fb0b2bd3c4a4bb88d4bf4ae1e4b2bb5de07538"
assert hashlib.sha256(source.read_bytes()).hexdigest() == "2e361d95e2233e45721d33e65cf55e3a7d953df4c1d47c9b66dbd43da34a18b0"
sys.path[:0] = [str(source.resolve().parent), str(Path.cwd() / "outputs/paint-physics/bench")]
import mixbox
import colorimetry as cie
import oil_mixtures as oil

with ZipFile(archive) as data:
    with data.open("oilmixtureportions.txt") as recipes, data.open("oilspectra.txt") as scans:
        portions, spectra = np.loadtxt(recipes), np.loadtxt(scans)
mass = portions / portions.sum(axis=1, keepdims=True)
count = (mass > 0).sum(axis=1)
tints = (count == 2) & (mass[:, -1] == 0.5)
train = (count == 1) | tints
binary = (count == 2) & (mass[:, -1] == 0)
assert (sum(train), sum(~train), sum(binary)) == (15, 271, 50)
oil.NAMES, oil.WAVE = range(8), np.arange(400, 701, 10)
weights = cie.daylight(oil.WAVE).T
target = cie.lab(spectra @ weights)
tubes = np.rint(255 * np.clip(cie.srgb(spectra[np.argmax(mass, axis=0)] @ weights), 0, 1)).astype(int)
latent = np.array([mixbox.rgb_to_latent(tuple(rgb)) for rgb in tubes])

def mixed_lab(vectors):
    rgb = np.array([mixbox.latent_to_rgb(tuple(vector)) for vector in vectors]) / 255
    return cie.lab(cie.srgb_to_xyz(rgb))

plain = cie.delta_e00(target, mixed_lab(mass @ latent))
steps = np.linspace(0, 1, 4097)[:, None]
strength = np.ones(8)
for paint in range(7):
    row = np.flatnonzero(tints & (mass[:, paint] > 0))[0]
    candidates = mixed_lab((1 - steps) * latent[-1] + steps * latent[paint])
    share = steps[np.argmin(cie.delta_e00(target[row], candidates)), 0]
    strength[paint] = share / (1 - share)
weighted = mass * strength
tuned = cie.delta_e00(target, mixed_lab((weighted / weighted.sum(axis=1, keepdims=True)) @ latent))
k, s = oil.calibrate(mass[train], spectra[train], smooth=0.01)
fitted = cie.delta_e00(target, cie.lab(oil.predict(mass, k, s) @ weights))
best = []
for row in np.flatnonzero(binary):
    first, second = np.flatnonzero(mass[row])
    curve = mixed_lab((1 - steps) * latent[first] + steps * latent[second])
    best.append(cie.delta_e00(target[row], curve).min())
print(plain[~train].mean(), tuned[~train].mean(), fitted[~train].mean())
print(np.mean(best), fitted[binary].mean(), sum(fitted[binary] < best))
```

The expected rounded outputs are `16.26, 12.46, 3.74` and `5.54, 4.00, 34`. For the ordinary Bristle comparison, compile the repository’s opaque-reservoir wrapper against `engine/src/bristle.cpp` at the pinned revision. Give its paint store the sRGB8 tube endpoints above and their normalized mass fractions as volume shares, then evaluate `optics.coat` over white at amount 100. This produced 14.72 mean ΔE₀₀ across the same 271 targets. [C++ wrapper body](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/outputs/paint-physics/bench/opaque_reservoir.cpp) · [Pinned native mixer](https://github.com/HenryBranchAdams/bristle-paint/blob/dbd0049bd2d9aa16ca97b08ee42d2a1de1c1f9e8/engine/src/bristle.cpp)

</details>
