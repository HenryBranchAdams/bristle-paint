# The final Counterweight passage on accumulated paint

The benchmark uses the original action log for *Counterweight*, a complete 158-stroke painting. Its final highlight, **glint**, begins after 151 strokes and uses the next 22 actions. These include a 12-second modeled wait and seven strokes. The replay holds the original paths, pressure, rotation, timing, loads and palette fixed. It uses the current flat-brush settings and repeats the saved prepared-cotton height map at 50 µm, while retaining the artist's original brush widths, opening time and paper color.

The cropped comparison replays all earlier actions on a 580 × 600 region at the original material pitch. A crop can affect the underpainting when a broad earlier stroke traverses the boundary. Both late-passage arms start in separate child processes from the same live state, including the wet depths, ordered pigment and brush inventories. The resting arm enables the existing solver at the branch clock and registers the wet sites already present. The result measures this passage from a shared fast underpainting. The cost of running resting flow over the whole history remains open.

On Apple silicon, replaying strokes 1–151 took 139.0 s of direct stroke execution and 0.78 s in the earlier waits. The prefix peaked at 238.5 MiB resident. In the 450 × 260 observation window, every cell already held paint, with 56.02 µm mean thickness. The final seven strokes took 0.420 s in fast mode, their preceding 12-second wait took 0.135 s, and inspecting the final crop and four fields took 0.044 s. With resting flow active, all 348,000 cells of the replay region were initially wet under the solver's criterion. The arm hit its 75-second wall deadline inside the same 12-second wait, before the first stroke of the passage. This gives a lower bound on its wait cost. [Prefix receipt](prefix.json) · [Fast receipt](fast.json) · [Resting receipt](resting.json)

![Original Counterweight painting and the replay's same native crop before and after the final seven strokes](painting-context.png)

An independent engine build without the benchmark hook produced the same cropped RGB hashes before and after the fast passage. The whole-canvas comparison remains pending, so the results are specific to this replay region.

## Cost while painting

A second replay put the original pause into the common fast prefix and enabled resting flow only for actions 467–487. With flow enabled, the first six strokes took 58.53 s of direct native execution, and the arm hit its 75-second limit during the seventh stroke. The same six strokes took 0.439 s with flow off, and all seven took 0.461 s. The resting arm peaked at 223.8 MiB across the six completed strokes and their loads. The fast result matched the RGB and material field digests of the first comparison. Resting flow can therefore stall work during the strokes themselves as well as during a wait on this accumulated paint. [After-wait prefix](after-wait/prefix.json) · [Fast strokes](after-wait/fast.json) · [Resting strokes](after-wait/resting.json)

A small prototype reused the lookup for each cell's ordered history while aging its three coats. On the earlier dense fixture the six-second waits were about 5.1 wall seconds in both builds, with exact paint and RGB agreement. The change stayed experimental. Profile a step of the resting solver on developed paint before choosing the next optimization. [Earlier dense and separated-paint timing](../../Field-checkpoint.md#where-resting-leveling-spends-time)

## Reproduce

Run from the repository root on macOS or Linux with NumPy and Pillow.

```sh
python3 bench/counterweight.py "/path/to/Counterweight - Stroke Record.zip" \
  --source-image "/path/to/Counterweight.png" \
  --output /path/to/counterweight-results
```

Run again with `--first 467` in a second output directory to time the strokes after the shared wait. Use `--whole` to keep the original 2400 × 2400 painting boundary. `--deadline` bounds each arm after the common prefix. The timer reports direct native action costs. Cropped inspection records RGB and material planes separately. The benchmark uses a temporary native build with one additional entry point. Journal I/O and reopen costs are outside these measurements.
