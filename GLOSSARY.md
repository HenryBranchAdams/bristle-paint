# Bristle Paint

These terms describe the saved painting, the state an artist resumes, and the surface seen in a replay.

## Language

**Journal**

The saved history of a painting, from its canvas and tool setup through every accepted **action**. Reopening a journal resumes the canvas and retained tool charge at its latest **revision**.

**Study**

A portable painting document containing the canvas and tool setup and a sequence of **actions**. An export from a **journal** includes actions through the chosen **revision**.

**Action**

A painting operation such as wiping a brush, loading paint, making a stroke, or waiting. The **journal** records accepted actions, including previewed actions the painter chooses to keep.

**Revision**

A point in a **journal** after a specific number of accepted **actions**. Revision zero is the starting setup. The revision ID identifies the exact history through that point.

**Checkpoint**

A local copy of the canvas material and tool state at a saved **revision** that speeds reopening. The **journal** can recreate the painting by replay when a checkpoint is unavailable.

## Painting surface

**Prepared ground**

The surface that receives the first paint. On primed cotton, its relief includes the weave that shows through the primer.

**Paint thickness**

The depth of deposited paint above the **prepared ground** at a particular place, measured perpendicular to the canvas plane.

**Free surface**

The outer surface of the painting at a **revision**. It follows the top of the paint where paint is present and the **prepared ground** where it is exposed.

**Surface finish**

The way the exposed material reflects light at the **free surface**. A glossy passage gives a tighter reflection of the same light source than a matte passage.

**Restored replay**

A view of an existing painting with a corrected **prepared ground** beneath the recorded pigment and **paint thickness** of each **revision**.
