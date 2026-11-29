# Bristle Paint

These terms describe the saved painting and the state an artist resumes.

## Language

**Journal**

The saved history of a painting, from its canvas and tool setup through every accepted **action**. Reopening a journal resumes the canvas and retained tool charge at its latest **revision**.

**Study**

A portable painting document containing the canvas and tool setup and a sequence of **actions**. An export from a **journal** includes actions through the chosen **revision**.

**Action**

A painting operation that changes the canvas or tools, such as wiping a brush, loading paint, or making a stroke. The **journal** records accepted actions, including previewed actions the painter chooses to keep.

**Revision**

A point in a **journal** after a specific number of accepted **actions**. Revision zero is the starting setup. The revision ID identifies the exact history through that point.

**Checkpoint**

A local copy of the canvas material and tool state at a saved **revision** that speeds reopening. The **journal** can recreate the painting by replay when a checkpoint is unavailable.
