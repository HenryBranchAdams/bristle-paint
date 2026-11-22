# A cold-start painting and stroke revision

A fresh artist agent received the [agent guide](../../Agent-guide.md) and public CLI. It chose a subject and planned its own gestures. *The Last Light on the Sound* is a 600 × 300 dusk seascape with a passing sail. The journal contains 131 actions and 91 native strokes. The agent exercised a charged flat across several passes, then used a turned lift and wet pickup to form three connected reflections.

## Give the artist one note

The copper reflection read like one solid flare. The feedback asked to keep the bright entrance by the sail and make the final third narrow and fade into the teal water. The agent retrieved stroke 129 with `context`. It kept the path, timing, lean and early poses and supplied revised poses to turn the flat toward its edge and ease off pressure toward the end.

The guarded `revise-stroke` command branched from revision 128 and replayed through revision 131. It saved native comparisons immediately after the changed stroke and after both later pulls. The tail thinned at its lower right. More teal showed through while the copper entrance stayed bright. The change was subtle at whole-painting size.

| Measurement in native volume units | Original | Revised |
| --- | ---: | ---: |
| Ultramarine picked up during the crossing | 84.05 | 81.72 |
| Paint deposited by the lift film | 88.31 | 56.24 |
| Ultramarine printed on the first later pull | 31.48 | 32.82 |
| Ultramarine printed on the second later pull | 10.94 | 11.35 |

Both later marks use the same saved gestures and the brush charge left by the crossing. The branch retains the settings and the exact first 128 event rows, and only stroke 129 has a different action. Independent renders matched the full images and the paired native crops. The source journal stayed byte-for-byte intact.

## What the artist needed

The effective width of the nominal 60-pixel flat depended on rotation, pressure and the partial charge. The agent made a small native sail probe before committing the shape. The guide now explains that test. The agent also flagged abrupt band joins in the background, which remained visible in the finished scene.

The new command handled the fork, replay, crops and material comparison together. The agent could write custom poses when it wanted to combine a turn and a lift. It reported that the command was quiet during the replay and used a separate export and render for the full-size painting. The comparison is sized by the requested crop, and the edited journal is available as soon as the comparison directory is complete.

## Review the whole painting during revision

In a second blind tool test, the same agent received the guide, *Thaw at Dusk II* and a note to make the lifted end of an ochre mark recede sooner into the water. Using `context` and one guarded `revise-stroke --full --progress` invocation, it edited stroke 164 and saved both finished 1000 × 660 images, two matched native crops and the revised journal. Each replay reported its progress through 376 actions on stderr. The receipt remained one JSON object on stdout.

The taper was easier to see in the crop after the chosen stroke. A small cooler fade survived beneath later pale accents in the finished painting. The rest of the gestures and the saved settings matched. The original full image matched the archived PNG byte for byte, and the revised image matched a separate render from the revised journal's export. The agent chose crop margins and taper strength from the saved pose coordinates.

## Close the painting and continue from the same charge

Using the guide and public interface, the blind tester reopened a copy of the 376-action *Thaw at Dusk II* journal. An ordinary rebuild took 81.4 s to report the edge brush's inventory. The saved 46.7 MiB checkpoint took 1.29 s to write, and reopening it took 0.280 s to report the same inventory. The agent used the pale gray already on the edge brush to add a single ice fleck. The stroke deposited 8.13 native units and took another 0.014 s. The original journal's checksum matched.

The guide led the agent through saving, quitting and reopening. The first replay gave no progress for its full duration, and the agent had to choose a disk budget without an example. The guide now gives measured sizing examples and a progress option. [Resume a long painting](../../Agent-guide.md#resume-a-long-painting) · [Full-canvas disk benchmark](evidence/counterweight/README.md#resume-the-full-painting-from-a-disk-checkpoint)

## Reproduce the operation

Use the crossing in the guide for a small repeatable trial. The regression suite also exercises a genuinely older journal, verifies the selected parent and later actions, and compares native crops against a separate replay. It covers stale guards, an invalid edit and a destination that already exists.

```sh
python3 paint.py regress --strict-reference
```
