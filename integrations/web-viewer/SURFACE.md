# Bristle native surface

Version 1 carries native pigment and combined height. Version 2 is a full snapshot with the same native fields followed by the recorded prepared ground, as one little-endian finite float32 per capture site including the halo. When metadata contains `"restored_ground":true`, a second ground plane follows in the same format. This display substrate comes from a registered replacement for an identified source canvas. Paint thickness is the recorded height minus recorded ground. Both grounds persist across v1 patches and are replaced by each new full snapshot. Use `extract(..., include_ground=True)` to write v2. A v1-only client can continue to request v1. The maximum v2 payload is 15 bytes per capture site plus the prefix and bounded metadata.

The Python reference lives in `engine/native_surface.py`. With `engine/` on
`sys.path`, import `native_surface`. Call `extract` on the owning thread of the
current live engine after commit, with no intervening edits between its reads.
Pass the session identity, revision and digest, plus a publisher-owned epoch and
sequence. The result owns immutable bytes and may be handed to another thread.
Observation reads the current clock and fields and does not replay or edit history,
material or canvas. Mapped ground is required for physical units.

```python
target = extract(session.engine, painting=session.identity, epoch=epoch,
                 sequence=sequence, revision=session.revision, digest=session.digest, crop=crop)
wire = encode(make_update(confirmed_base, target))  # None for an initial or recovery full frame
displayed = apply(displayed, decode(wire))
```

`apply` raises `ResyncRequired` for unapplicable newer frames and leaves
the previous snapshot intact. Pass `replace_epoch=True` only when an
authoritatively selected new epoch delivers its full frame.

## Framing and validation

A message is exactly one frame. Offsets start at byte zero.

| Offset | Type | Meaning |
| --- | --- | --- |
| 0 | 4 bytes | ASCII `BRSL` |
| 4 | uint32 LE | 1 or 2 |
| 8 | uint32 LE | ASCII JSON metadata length H, 1 through 262,144 |
| 12 | H bytes | Metadata object |
| 12 + H | bytes | Full block or zero or more tile blocks |

Metadata keys are required as listed. A patch adds both `base` and `tiles`.
Reject unknown keys and duplicate object keys. JSON numbers must be finite.
Integer fields are nonnegative decimal integers without fractions or exponents
and at most 9,007,199,254,740,991, unless a smaller limit is noted.
Use checked arithmetic and validate before allocating field buffers or applying
data. The ASCII metadata and total frame limits can be enforced before reading
payload bytes. The v1 frame limit is 29,622,284 bytes. The v2 limit is 63,176,716 bytes including both ground planes.

| Key | Value |
| --- | --- |
| `source` | Array of engine build ID, native kernel ID, painting/history identity, and epoch. Each is an ASCII token of 1–128 characters from letters, digits, period, underscore, colon and hyphen. |
| `canvas` | Native `[width,height]`, axes 1 through 16,384 |
| `view` | Native visible `[x,y,width,height]`, nonempty within canvas |
| `pitch_um` | Positive physical pitch in micrometers on both axes |
| `datum_um` | Ground calibration datum in micrometers |
| `target` | `[sequence,revision,digest,native_ms]`. Digest is 64 lowercase hex characters. Time is a nonnegative number. |
| `phase` | String `committed`. Future transient observations require a separately supported phase/schema. |
| `base` | Patch only. Exact base sequence, smaller than target sequence. |
| `tiles` | Patch only. At most 16,384 strictly increasing tile indices. |

The **capture** is the view expanded one sample on every side and clipped to
the canvas. For canvas W×H and view `[x,y,w,h]`, capture edges are
`[max(0,x-1),max(0,y-1),min(W,x+w+1),min(H,y+h+1)]` (exclusive right
and bottom). Capture area must be at most 4,194,304 sites. A full frame has
one block covering capture. For a patch, partition the capture into 32×32
tiles registered to the capture origin. With C = ceil(capture width / 32)
and R = ceil(capture height / 32), index i must be less than C×R. Its
capture-local origin is `[32*(i % C),32*floor(i/C)]` with width and height
clipped to capture. Add capture origin to get the native rectangle.

A block with N sites has exactly 7N bytes. Its first 3N bytes are tightly
packed RGB triplets, then 4N bytes of IEEE 754 binary32 little-endian
heights. Both planes run left to right then top to bottom. In a patch, advance
the offset by 7N for each successive tile. There is no alignment or padding.
Reject short or trailing bytes, any infinity or NaN in heights, invalid
metadata and bounds. Reject unknown versions/phases without changing the
displayed state.

## Registration and physical meaning

Native pixel `(i,j)` has center `((i+0.5)*pitch_um,(j+0.5)*pitch_um)`
with X right and Y down, measured from the top-left canvas edge. The view's
outer edges lie at integer multiples of pitch. RGB is unlit sRGB; use color
conversion only for RGB. Positive height points up from the ground
calibration datum. The native `free_surface_um` already includes ground and
is relative to that datum. Use the stored value directly for displacement.
The datum is provenance and need not be reapplied for rendering. No
per-frame normalization or quantization occurs.

Keep the capture halo for gradients and filtering even when hidden. Compute
central differences where both neighbors exist and one-sided differences at
canvas edges, or a zero slope on a one-site axis. Recompute normals for changed samples and their adjacent
samples, crossing tile boundaries and including any changed halo sites.
Regenerate any more widely affected filter footprints or mip levels.

## Publication and recovery

The publisher chooses a unique epoch for each surface lifetime. Fork, reset,
canvas replacement, changes to source identity, view or physical layout, and
sequence exhaustion start a new epoch with a full frame. Layout is constant
within an epoch. Only accept a different epoch through an authoritative
selection or reconnect, which must also discard queued data from superseded
streams. Epoch tokens have no ordering. A full frame on the selected epoch
can establish or recover a base without preceding updates.

Sequences increase strictly for published states within an epoch and can
skip values. They are independent of journal revision and native time.
Revision is the committed journal index and digest names that exact state.
Revisions and native time are nondecreasing within the epoch. One revision
keeps its digest. Different revisions can have identical fields or clock
values. The reference uses the engine stats clock, reported to the nearest
microsecond. The publisher can skip a redundant observation or send a zero-tile
patch to advance the stamp while preserving both planes. The advanced stamp
then becomes the next patch base.

After validating a frame, ignore same-epoch sequences at or below the
displayed sequence. A newer patch applies only against its exact base, with
matching epoch and layout. A missing base or incompatible layout/history
requires full resynchronization. Hold the last complete surface until both
planes and the target stamp can be replaced together. Do not apply individual
tiles as independent messages. On reconnect or after dropping an update,
send a current full frame or compute a new patch from a confirmed base.
`make_update` compares paired captured tiles and uses a full frame if the
delta would be at least as large. It needs no native dirty tracking.
`apply` accepts frames from `decode` or trusted local builders.

## Shared fixture

Read `fixtures/ground.brsl`, then `load.brsl`, `brush.brsl`, `knife.brsl`,
and `pad.brsl` in order. The initial file is full, the load advances the
revision without changing either plane, and the three strokes are paired
updates from one journal. The native canvas is 160×150, the view is
`[12,40,110,40]`, and capture is `[11,39,112,42]`. Pitch is 100 µm and
datum is 20 µm. Use the same sequence for the renderer and live bridge.

Regenerate into a separate directory from the repository root:

```sh
output_dir=$(mktemp -d)
python3 integrations/web-viewer/fixtures/generate.py "$output_dir"
```

The script prints wire sizes, hashes and timings. The generated
`fixtures/study.json` also feeds the existing FFrames capture path:

```sh
python3 paint.py relief-replay capture integrations/web-viewer/fixtures/study.json /tmp/bristle-surface-replay --crop 12 40 110 40
```

For an exact comparison with the checked-in wire bytes, pack the
committed states directly. The default still shows the final pad state. This keeps both payload hashes even when different
native platforms regenerate a few float-height bits differently.

```sh
python3 integrations/web-viewer/fixtures/fframes_reference.py work/surface-wire-reference
python3 paint.py relief-replay still work/surface-wire-reference work/surface-rake.png \
  --cpu --long-edge 880 --tilt 12 --camera-azimuth 318 --light 315 32
```

### Fixture receipt

Measured on x86-64 Linux with an Intel Xeon Platinum 8573C and Python
3.12.14. This is one warm run on 4,704 captured sites, with timing in
milliseconds. Action time includes journal commit. Extraction includes
the clock read and both native reads. Comparison includes tile packing,
and encoding includes header and height validation. The timings exclude
fixture file I/O and reference readback.

| Frame | Revision | Native ms | Bytes | Action ms | Extract ms | Compare ms | Encode ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Ground | 0 | 0 | 33,255 | — | 0.293 | 0.001 | 0.436 |
| Load | 1 | 0 | 347 | 2.665 | 0.196 | 0.019 | 0.055 |
| Brush | 2 | 360 | 21,858 | 5.946 | 0.485 | 0.526 | 0.269 |
| Knife | 3 | 750 | 21,858 | 3.447 | 0.604 | 0.190 | 0.372 |
| Pad | 4 | 970 | 18,274 | 2.801 | 0.372 | 0.302 | 0.215 |

The brush deposited 387.70005 native volume units. The knife displaced
7.84382 and picked up 106.02653. The pad picked up 49.14844, reducing
canvas inventory from 281.67352 to 233.40314. Replay capture confirmed
byte-for-byte matching RGB and float32 heights for ground and all three
completed strokes.

The checked-in wire fixture was generated at the x86-64 Linux baseline
`1608da4` with Python 3.12.14 and first published in `78398e1`. It
regenerated byte-for-byte on that Linux build. A separate regeneration
of the same study on Apple Silicon produced identical RGB and seven
different height bytes. The engine and kernel IDs hash source and do
not identify the native compiler or platform.

Use the checked-in files for cross-language conformance. Repacking those
exact files into the FFrames tile archive preserved both payload hashes.
For live validation, compare the decoded and applied frames bit-for-bit
with direct reads from the same host's engine.
After applying all five frames, the SHA-256 of the final capture's RGB
plane followed by its height plane is
`c311a26e04ede1b12c9a69f95bacc904e7483c8eaddfe3de2cfb67f52accbe13`.
Independent Node and Python readers produced this digest.

Run the contract tests with:

```sh
python3 -m unittest discover -s tests -p test_native_surface.py -v
```

The reference compares the whole captured crop and copies the paired
planes on nonempty patch application. This receipt covers a small crop
and committed actions. Larger captures, delivery cadence and renderer
costs require separate measurements.
