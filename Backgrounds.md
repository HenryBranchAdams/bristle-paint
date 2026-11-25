# Paint the space around the subject

Look for a place where the background does some drawing. The wedge of wall inside a cup handle, the gap between branches and the bank that cuts off a reflection each give a mark a place to stop. A toned ground can already supply the value of the wall. An uninterrupted sky can call for a broad passage. Carry the idea into your own composition and palette.

## Learn from painters at work

When studying a new film, pause before the brush lands and again after it leaves. Find the shape that changed and a neighboring passage the painter kept. Use edited footage to read the order of the work. Take drying time, brush load and pressure from the painter’s account when those details matter.

- **Start with the figure when it gives you a useful edge.** In Susan Delgado’s horned portrait, the face and shoulder already read while much of the left margin is still patchy. As she works up that margin, a small bird and pale ivy leaves emerge beside the connected brown shape. Try bringing the local wall color up to one side of a shoulder or into a handle opening. Where the subject and wall share a value, let the edge disappear. Delgado works in oil and acrylic. This clip shows the order and placement of the shapes. [Portrait film, 0:36–0:55](https://sdelgado.com/img/11d1c921-e778-4edd-a6ff-f7c7304257d9.mp4#t=36,55) · [Her account of underpainting](https://sdelgado.com/about.html)
- **Pull light out of a painted field.** Gwak Minji’s *Blueprints* clip opens on blue. A cluster of lights appears at the lower right, then diagonal lights open on the left, leaving a connected dark shape between them. Gwak describes removing blue oil paint to expose the gesso. In Bristle, try a clean pad on a small part of a wet veil over a lighter ground. Inspect the light you recovered before extending it. With a flat alone, you can leave that shape open as you lay in the dark. [Studio time-lapse, 0:05–0:12](https://meenj04.com/img/works/fine-art/blueprint-studies-2024/process.mp4#t=5,12) · [Film file](https://raw.githubusercontent.com/st4rain/meenj04/ec69ee72d277375d842325a770cfffee941571e9/public/img/works/fine-art/blueprint-studies-2024/process.mp4) · [Artist’s note](https://github.com/st4rain/meenj04/blob/ec69ee72d277375d842325a770cfffee941571e9/app/works/fine-art/page.tsx#L261)
- **Spend the next mark where a form needs it.** In Oleksandr Nazarchuk’s courtyard footage, he returns from the palette to the small red structure. The brush works across a crosspiece. The large pink shapes and orange sky beside it stay as they were through the shot. On a roofline or a bank, place the few marks that establish the overlap and look again before touching the open sky. [Courtyard film, 0:09–0:14](https://www.nazarchukart.com/images/fineart/Paintings/sashko-courtyard-web.m4v#t=9,14)
- **Let a sweep earn its ending.** In MoMA’s oil demonstration, Corey D’Augustine takes blue across a yellow passage. The slower turning lift leaves a dark lip. A quicker crossing fades at the end. For a long fold or reflection, decide where that accent should collect or disappear and lift there. [MoMA demonstration, 8:55–9:02](https://www.youtube.com/watch?v=r7sJ_WNiSrs&t=535s) · [The two filmed releases beside the Bristle replays](outputs/bristle-paint-v4/Release-edge-replay.mp4)

## Try it on a cup handle

Leave the green-gray wall as toned ground. Place the cast shadow, then block the cup and handle as one piece of clay. Wipe a small flat, load the wall color and cut the opening into the handle with two overlapping marks. Compare the two thumbnails. Can you see where a finger would pass through? The opening picks up a little clay color along its edge. The wall outside the cup needs no further stroke.

![Two native Bristle block-ins. A solid clay projection becomes a handle when green-gray wall color is painted into its center.](paintings/handle-opening/block-in.png)

Replay both stages in a fresh journal. Each `observe` returns the image for that stage. [Panel and brushes](paintings/handle-opening/kit.json) · [Painting gestures](paintings/handle-opening/gestures.jsonl)

```sh
python3 paint.py serve work/handle-opening.sqlite --setup paintings/handle-opening/kit.json < paintings/handle-opening/gestures.jsonl
```

## Match the marks to the space

| Background | First paint to put down | Where to spend the visible brushwork |
| --- | --- | --- |
| Open sky or distant air | A broad field of light, a cooler shadow mass and any major opening in the clouds. Let some ground color show through if it supports the atmosphere. | Follow the underside or turn of a cloud in a few places. Soften the join where it dissolves into the surrounding air. |
| Wall, cloth or dark interior | A low-contrast shadow plane and the patch of light that relates to the subject. | Vary the direction at a fold or plane change. Keep a quiet wall broad, and carry the local background color up to selected subject edges to soften the silhouette. |
| Receding clay, soil or stone | The lit and shaded parts of the plane, with the cast shadow considered from the start. | Let deposits follow changes in plane or surface. Build broken accent marks near the focal contact or in the foreground. Reduce their contrast and size with distance. |
| Still water | The large shapes of the reflected light, bank and shadow. | Use horizontal marks for actual ripples and reflections. Group them where the reflected form breaks, and let quiet stretches connect shapes. Turn the strokes where current or a bank changes their direction. |

## What the oil paintings show

- In Jan Siberechts's *View of a House and its Estate in Belsize*, Tate's examination identified a light underpaint for sky and distant hills and broad opaque color areas blocked in wet-on-wet before detail. Give distant air and foreground different first paint when they need different optical support. [Tate technical study](https://www.tate.org.uk/about-us/projects/tudor-stuart-technical-research/entries/view-house-and-its-estate-belsize)
- In *Nocturne: Black and Gold – The Fire Wheel*, cross-sections and imaging show local mid-blue and warm gray underpainting. Fluid dark blues and grays above them merge along the spreading smoke. Start with a few color masses tied to the scene so the transitions describe the atmosphere. [Tate's examination of Whistler's paint layers](https://www.tate.org.uk/research/tate-papers/39/illuminating-whistlers-nocturne-black-and-gold-the-fire-wheel)
- In *Girl with a Pearl Earring*, Vermeer's overlapping dark underpaint varies in thickness. The translucent upper glaze leveled into a smoother surface, while folds were modeled on the right and the left stayed quieter. A background can use varied paint application and still read as one low-contrast space. [Vandivere et al., microscopy and imaging of the background](https://heritagesciencejournal.springeropen.com/articles/10.1186/s40494-019-0311-9)
- The V&A's examination of Constable's oil sketches found colored grounds showing through thin paint. His sketches also show wet colors mixing on the surface. Let the chosen ground and the degree of mixing contribute to the atmosphere. [V&A conservators' examination](https://www.vam.ac.uk/blog/caring-for-our-collections/constable-sketches-up-close-and-personal)

## Work that way in Bristle Paint

Try the broad stroke on a scratch patch of the same support if its coverage is uncertain. Start with a broad face where you need body, and ease off where the film should thin. Use `inventory` to see whether a loaded flat can carry a related color into the next mark. Wipe or top up the relevant part of the brush as the passage changes. A continuous thin film can show the layer underneath through its thickness. A light, dry scumble can skip the depressions and catch the raised paint. Use that broken texture where the surface calls for it. [National Gallery on scumbling](https://www.nationalgallery.org.uk/paintings/glossary/scumble) · [Matched light pulls from a partially wiped flat](outputs/paint-physics/Feed-retention.md#wiping-to-the-same-load)

Inspect the native color first. On a mapped support, use `"light":{"azimuth_deg":240,"elevation_deg":45,"ambient":1}` for a view without directional shading. Then check an oblique light if the thickness or ridges matter. If the background reads as bands in native color, choose a different path or rework the wet joins. If rows become prominent mainly in relief, inspect the deposited height and adjust the charge or overlap. Use the same light when comparing the revision. Check whether shorter strokes have introduced an equally regular pattern of endings.

When a quiet painted field will leave some ground visible, consider tinting the prepared support toward that field in the fresh study's `canvas.paper`. Compare a few actual lay-in strokes before committing the background. In a matched blue-gray field, a neighboring ground color took the glare out of the bristle gaps while leaving the simulated relief exactly the same. A later wiped-brush join moved the paint and introduced faint new ridges. Use oblique light to decide whether the surface still carries too much texture for the passage. [Matched ground colors and wet joins](evaluation/authoring/Quality-trials.md#quiet-painted-fields)
