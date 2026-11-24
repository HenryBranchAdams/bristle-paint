# Bristle Paint

## Repository skills

Read the matching skill before starting the task. Use only the relevant workflow; the linked guides remain the detailed source of truth.

| Task | Skill |
| --- | --- |
| Create or continue a painting from a brief | [bristle-paint](.agents/skills/bristle-paint/SKILL.md) |
| Critique, finish, repair, or compare a painted passage | [bristle-finish](.agents/skills/bristle-finish/SKILL.md) |
| Render a stroke replay, video, or lit native surface | [bristle-replay](.agents/skills/bristle-replay/SKILL.md) |
| Compare engine, renderer, tool, or authoring changes | [bristle-evaluate](.agents/skills/bristle-evaluate/SKILL.md) |

The skills live in `.agents/skills/` and can be invoked by name, such as `$bristle-paint`. If the host does not discover repository skills, open the matching `SKILL.md` directly. For implementation work, read the skill for the affected workflow and use `bristle-evaluate` when the change needs comparative evidence. Load another skill only when the task reaches that stage.

## Painting defaults

For an original painting, [start from the brief and paint from imagination](Agent-guide.md#paint-from-imagination). Use reference artwork or photographs when the user requests a reference-led study. The [native swatch sheet](Swatch-sheet.md) shows how the tools handle paint.

Make each consequential stroke a choice about form, light or paint. Open the actual block-in before planning detail. Use `python3 paint.py capabilities` with the journal path to see its tools. Apply the [finish workflow](Finish-a-painting.md) to the whole painting and a selected native detail. Compare a correction at matched scale and light.

When the background carries the brief, [plan its main value masses](Agent-guide.md#paint-the-background-in-value-masses) before placing detail.
