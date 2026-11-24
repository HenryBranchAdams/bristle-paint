# Four painters in the oil studio

![Four original oils painted from blank journals](gallery.jpg)

Watch a brushmark and a moving-light detail from each painting, or play any journal from its first mark. [18-second relief reel](replay/four-surfaces.mp4) · [Complete replays and lighting comparison](replay/README.md)

Three independent artists painted a rainy street, a split pomegranate and a heron in shallow water on commit `7cbc574`. A fourth painted a threaded needle on an intermediate build with smaller flats and spatial paths. Each artist chose the panel, kit, palette and composition, looked at the native result of a stroke, then decided what to paint next. The gallery shows the versions the artists accepted, with their chosen views.

| Painting | Native panel | Physical size | Accepted strokes | First mark |
| --- | ---: | ---: | ---: | ---: |
| [The Shallow Hour](marsh.png) | 624 × 440 px | 31.2 × 22 mm | 110 | 148 s |
| [The Light over the Sink](rain.png) | 520 × 300 px | 26 × 15 mm | 84 | 161 s |
| [Vespers in Celadon](fruit.png) | 420 × 300 px | 21 × 15 mm | 91 | 167 s |
| [Between Stitches](needle.png) | 440 × 310 px | 22 × 15.5 mm | 35 | 69 s |

The four journals retain **320 strokes**. The public exchanges contain 321 attempted strokes and an image at each stroke’s revision before the next mark. The pomegranate artist rejected the final tabletop stroke at revision 212 and delivered the fork at 209. In the original three sessions all 286 strokes used a separate observe request. In the needle session all 35 stroke replies contained an image and 28 used the new spatial path. Each native still was checked against the returned PNG and the matching relief capture against its journal digest.

## Why a foreground stroke left a dark tab in the street

The street artist called out a straight dark tab at (69, 219) after a foreground stroke, revisions 38–40. The heron artist independently found a step across the upper neck, revisions 48–50 and 55–56. Changing the light left both visible. The street artist spent subsequent strokes trying to paint through the artifact.

Pressure sent a trace of paint beyond the bristles. Where that trace arrived, the old model combined differently colored buried coats. One street pixel with zero bristle exchange gained 0.000412 µm of height while changing from RGB (100, 120, 127) to (77, 95, 106). Keeping the order of the coats held that pixel at its original color. The heron crop had 257 unbrushed pixels with a color jump of at least four levels and at most 0.25 µm of height change. The same count fell to zero with ordered coats, under each of two lamps. The crest mark itself still changed by as much as 144 levels.

![Native wet passages, before and after the same gesture with each rendering mode](wet-edge.png)

On a separate eight-action swatch, a tagged green stroke crossed three wet coats. Outside bristle contact, the maximum color jump fell from 57 levels to two. Inside the stroke it stayed at 110. Seven full-frame material fields matched byte for byte on the two paintings, including tracer, mobile paint and free-surface height. The original settings regenerated the archived views. New standard studios now keep buried coats in order. The separate resting-leveling recipe retains its existing model. Ordered coats cost roughly 12–14 MiB of peak memory on these two replays. An earlier 1440 × 1440 overpainting measured 1,414 MiB against 1,031 MiB with aggregate coats. [Large-painting measurements](../../evaluation/authoring/Quality-trials.md#measure-ordered-coats-on-a-larger-passage)

## What happened at the easel

All three original artists created a disposable stock journal, exported its cotton scan, then built their actual study. All three hit the same 8 px minimum when they chose fine flats. The pomegranate painter also hit an unexpected 4 px minimum knife depth. The heron and fruit painters each wrote a local curve-and-timing helper. All three routinely disabled the native stroke image and issued a separate observe to see the mark. The first committed strokes came 148–167 seconds after the artists' first CLI calls, including paint planning and compute.

Across the four accepted journals, the artists made 324 loads. Every load used replacement and only 26 of the 320 strokes reused an implement following its previous stroke without reloading it. Several artists intentionally layered two colors across different parts of the ferrule. Many more strokes started with a fresh color. The load card now says explicitly how to carry the remaining mixture into a second mark and how a top-up differs from replacement. Whether that improves feather or rind variation needs a fresh painting.

The public studio now creates a custom toned panel and named kit in one command. Its stroke card includes a cubic or polyline with pressure along the path, and its ordinary stroke reply supplies the picture. The fourth painter created a 440 × 310 panel with six named flats, including a 2.2 px detail flat, on the first journal attempt. Its first image arrived in 69 seconds. The timings include differences in subject and artist. Both the fruit and needle artists initially tried `preview:false` on a load. The shipped studio accepts preview controls on every direct edit. [Start a painting](../../README.md#start-with-the-oil-flat) · [Panel and tool setup](../../Tool-capabilities.md#choose-a-panel-and-tools-before-painting)

![Same highlight placed on a wet pomegranate aril with four fine flat sizes](glint.png)

Simply relaxing the old width check produced a 19 px visible swath from a nominal 2 px flat. The new small flats carry fewer, finer hairs, hold less paint and integrate the tip footprint across cells. On the same wet red aril, the same short warm highlight changed 360 pixels at 8 px width, 104 at 4 px, 47 at 2.5 px and 28 at 2 px, using a threshold of 16 RGB levels. Lightly charged fine flats can still leave faint marks.

The fruit artist changed their local helper at revision 101. After reopening, a view took 51.99 seconds. On an isolated copy, the same full observation took 35.79 seconds cold and 0.27 seconds from a restart file. Saving cost 0.75 seconds and 22.8 MiB. The recovered image, brush stores and next four actions matched. Ordinary sessions now save one local file, capped at 64 MiB, when a clean close follows at least 10 seconds of uncached paint or replay work.

## What I would change next

In the street, the small gold knife strokes break the reflected window across the road. Elsewhere a reflected wall stands up like a post until the painter crosses it with road color. In the still life the chipped rim and two loose arils give the fruit weight, but the front rind is built from concentric, similarly spaced pulls. The heron’s planted shin disappears at a ripple while the raised toes stay clear of it. Its long wing feathers are much more uniform than the neck, feet and water. An independent reader saw the three finished images without the briefs or implementation. They chose the pomegranate to send to a customer, particularly for the dark contact under its belly and the pale membranes between the wet seeds. On seeing the fourth painting they praised the open silver eye, and found that the long shaft highlight and even shading made the needle and red thread look digitally drawn.

**My next experiment is the last millimetre of a stroke.** The needle painter’s revision 25 ended the 4.6 px flat at (139,145) with pressure 0.56. The saturated red ended about seven pixels short. At the final sample the nine bristles were still touching, with their centers averaging (135.23,138.88). The target received 0.00245 µm of new red, compared with 4.06 µm on the visible end. Wet-color pickup and pressure displacement were both zero. This gives us a way to distinguish a bristle tip trailing the handle from color being mixed away. A 120 ms hold at the same final position and pressure reduced the mean lag to 1.67 px and deposited 2.70 µm of red at the target. A physical reference is still needed to judge the correct lag for this 0.23 mm flat. The pomegranate’s square heel and the heron’s blunt nostril are separate recorded examples for the next comparison.

I would film a real loaded detail flat drawing a thread, pausing, then lifting from a toned panel. Track the ferrule, the tip and the last visible pigment against a ruler. Replay those poses at two material resolutions and judge the ending under a second light. The artists’ panels here are only 21–31.2 mm wide. A 2400 px image can magnify the marks already there. Repeating the passage on a hand-sized panel with the same physical brush would test whether the uniform feathers and large-looking bristle tracks are partly effects of working in miniature. The studio now reports physical panel dimensions in its capability map and context.

## Read or replay the commissions

The archive contains the accepted SQLite journals, native color and height captures, each artist’s notes, and the timestamped public CLI requests and replies, including failed launches and edits. The logs identify every stroke by revision and include the returned image paths. `sessions.json` gives the final image hashes, paint ledger, load and wipe counts, and timing. The `experiments/` folder contains the controlled wet-edge and glint studies and native replay measurements. [Download the painting records](painting-records.zip)

Extract the records into a new directory. From the repository root, open the selected journal to continue painting, or render the captured physical surface. The example renders the pomegranate with a standard comparison lamp. Its finished native PNG above uses the artist’s own light.

```sh
mkdir -p work/commissions
unzip paintings/studio-commissions/painting-records.zip -d work/commissions
python3 paint.py serve work/commissions/fruit/vespers.sqlite --context
python3 paint.py relief-replay still work/commissions/fruit/surface work/commissions/vespers-2400.png --cpu --long-edge 2400 --light 215 32 --output-profile srgb-still-v1
```

The artists worked in separate fresh threads of one cloud workspace. The standalone Codex Cloud dispatcher returned HTTP 403. During the audit two diagnostic readers briefly held the street and heron journals open and delayed their writers. Both painters verified their saved heads and retried successfully. Subsequent analysis used private snapshots reconstructed from the recorded protocol. Those lock delays belong to this audit.
