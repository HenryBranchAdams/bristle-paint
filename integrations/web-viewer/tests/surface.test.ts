import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import { createGeometry, refreshRelief } from '../src/mesh'
import { heightTexture, reliefQuad, writeReliefTexture } from '../src/texture-relief'

import { oilRoughnessByte } from '../src/appearance'
import { decodeFrame, reconstruct, reconstructSurface, ResyncRequired } from '../src/surface'

const folder = mkdtempSync(join(tmpdir(), 'bristle-surface-'))
test.after(() => rmSync(folder, { recursive: true, force: true }))
const generate = fileURLToPath(new URL('../../../tests/fixtures/wire_sample.py', import.meta.url))
const { stdout } = await promisify(execFile)(process.env.PYTHON || 'python3', [generate, folder])
const native = JSON.parse(stdout)
const fixture = (name: string) => readFileSync(join(folder, `${name}.brsl`))
const messages = ['ground', 'load', 'brush', 'knife', 'pad'].map(name => decodeFrame(fixture(name)))

test('registered ground survives the patches, including the crop halo; old full frames retain their shape', () => {
  const frame = decodeFrame(fixture('ground-prepared'))
  let surface = reconstruct(undefined, frame)
  assert.deepEqual(surface.ground, surface.heights)
  for (const patch of messages.slice(1)) surface = reconstruct(surface, patch)
  assert.equal(surface.ground, frame.ground)
  assert.equal(oilRoughnessByte(0), 217)
  assert.equal(oilRoughnessByte(100), 82)
  assert.ok(surface.heights.some((h, i) => oilRoughnessByte(h - surface.ground![i]) < 217))
  const old = reconstruct(undefined, messages[0])
  assert.equal(old.ground, undefined)
  assert.deepEqual(createGeometry(old, false, 'fresh-oil-v2').getAttribute('position').array,
    createGeometry(old, false).getAttribute('position').array)
  const raw = fixture('ground-prepared')
  assert.throws(() => decodeFrame(raw.subarray(0, -4)), /payload length/)
  raw.writeFloatLE(NaN, raw.length - 4)
  assert.throws(() => decodeFrame(raw), /Nonfinite ground/)
})

test('reconstructs all five paired states from the current engine', () => {
  const [ground, load, ...patches] = messages
  let state = reconstruct(undefined, ground)
  assert.deepEqual(state.layout.view, [12, 40, 110, 40])
  assert.deepEqual(state.layout.capture, [11, 39, 112, 42])
  const loaded = reconstruct(state, load)
  assert.equal(loaded.rgb, state.rgb)
  assert.equal(loaded.heights, state.heights)
  state = loaded
  for (const patch of patches) state = reconstruct(state, patch)
  assert.equal(state.stamp.revision, 4)
  assert.equal(state.stamp.nativeMs, 970)
  const heightBytes = Buffer.alloc(state.heights.length * 4)
  state.heights.forEach((height, i) => heightBytes.writeFloatLE(height, i * 4))
  assert.equal(createHash('sha256').update(state.rgb).digest('hex'), native[4].rgb_sha256)
  assert.equal(createHash('sha256').update(heightBytes).digest('hex'), native[4].height_sha256)
})

test('decoded inputs and retained reconstruction reads stay independent across edits', () => {
  const baselineBytes = fixture('ground-prepared')
  const shared = new Uint8Array(new SharedArrayBuffer(baselineBytes.length))
  shared.set(baselineBytes)
  const baseline = reconstruct(undefined, decodeFrame(shared))
  const rgb = baseline.rgb.slice(), heights = baseline.heights.slice()
  const loaded = reconstruct(baseline, messages[1])
  const paintBytes = fixture('brush')
  const painted = reconstruct(loaded, decodeFrame(paintBytes))
  shared.fill(0)
  paintBytes.fill(0)
  assert.deepEqual(baseline.rgb, rgb)
  assert.deepEqual(baseline.heights, heights)
  assert.notDeepEqual(painted.rgb, rgb)
  assert.notDeepEqual(painted.heights, heights)
  assert.equal(createHash('sha256').update(painted.rgb).digest('hex'), native[2].rgb_sha256)
})

test('all three height planes own exact floats at every input alignment', () => {
  const raw = fixture('ground-prepared')
  const meta = JSON.parse(raw.toString('ascii', 12, 12 + raw.readUInt32LE(8)))
  const json = Buffer.from(JSON.stringify({ ...meta, canvas: [2, 1], view: [0, 0, 2, 1], restored_ground: true }))
  const header = raw.subarray(0, 12)
  header.writeUInt32LE(json.length, 8)
  const planes = Buffer.alloc(24)
  const values = [-0, 2 ** -149, -14.25, 250.5, 2 ** 127, -1]
  values.forEach((value, i) => planes.writeFloatLE(value, i * 4))
  for (let prefix = 0; prefix < 4; prefix++) {
    const bytes = Buffer.concat([Buffer.alloc(prefix), header, json, Buffer.alloc(6), planes]).subarray(prefix)
    const surface = reconstruct(undefined, decodeFrame(bytes))
    bytes.writeFloatLE(-Infinity, bytes.length - 4)
    assert.throws(() => decodeFrame(bytes), /Nonfinite ground/)
    bytes.fill(0)
    assert.deepEqual([...surface.heights, ...surface.ground!, ...surface.restoredGround!], values)
  }
})

test('private planes are reused only after the exact patch base is confirmed', () => {
  const state = reconstruct(undefined, decodeFrame(fixture('ground-prepared')))
  const [load, brush] = messages.slice(1)
  const before = { rgb: state.rgb.slice(), heights: state.heights.slice() }
  assert.throws(() => reconstructSurface(state, brush, false, true), ResyncRequired)
  assert.deepEqual(state.rgb, before.rgb)
  assert.deepEqual(state.heights, before.heights)
  const loaded = reconstructSurface(state, load, false, true)
  const expected = reconstruct(loaded, brush)
  const painted = reconstructSurface(loaded, brush, false, true)
  assert.equal(painted.rgb, state.rgb)
  assert.equal(painted.heights, state.heights)
  assert.deepEqual(painted, expected)
})

test('Fresh Oil scales only registered ground and keeps the entire painted deposit at every update', () => {
  const frame = decodeFrame(fixture('ground-prepared'))
  for (const restored of [false, true]) {
    let state = reconstruct(undefined, frame)
    const ground = state.ground!
    const display = restored ? ground.map((h, i) => h * 2 + i % 3) : ground
    if (restored) state = { ...state, restoredGround: display }
    const geometry = createGeometry(state, false, 'fresh-oil-v2')
    // The first interior vertex corresponds to the first view cell after the capture halo.
    const site = state.layout.capture[2] + 1
    const vertex = state.layout.view[2] + 3
    const metres = (um: number) => Math.fround(Math.fround(um) * 1e-6)
    const height = () => geometry.getAttribute('position').getY(vertex)
    assert.equal(height(), metres(.04 * display[site]))
    assert.equal(createGeometry(state, false, 'fresh-oil-v1').getAttribute('position').getY(vertex),
      metres(display[site]))
    assert.equal(createGeometry(state, false, 'profile').getAttribute('position').getY(vertex),
      metres(ground[site]))
    for (const patch of messages.slice(1)) {
      state = reconstruct(state, patch)
      for (const { rect } of patch.blocks) refreshRelief(geometry, state, false, rect, 'fresh-oil-v2')
      const expected = state.heights.map((h, i) => (h - ground[i]) + .04 * display[i])
      const direct = createGeometry({ ...state, heights: expected }, false)
      for (const key of ['position', 'normal']) {
        assert.deepEqual(geometry.getAttribute(key).array, direct.getAttribute(key).array)
      }
    }
    assert.ok(state.heights.some((h, i) => h - ground[i] > 30))
  }
})

test('rejects malformed frames before reconstructing', () => {
  const raw = fixture('ground')
  const header = raw.readUInt32LE(8)
  function edit(rewrite: (json: string) => string) {
    const json = Buffer.from(rewrite(raw.toString('ascii', 12, 12 + header)))
    const prefix = Buffer.from(raw.subarray(0, 12))
    prefix.writeUInt32LE(json.length, 8)
    return Buffer.concat([prefix, json, raw.subarray(12 + header)])
  }
  assert.throws(() => decodeFrame(raw.subarray(0, -1)), /payload length/)
  assert.throws(() => decodeFrame(Buffer.concat([raw, Buffer.alloc(1)])), /payload length/)
  assert.throws(() => decodeFrame(edit(json => json.replace('"canvas":[160,150]', '"canvas":[16e1,150]'))), /Invalid canvas/)
  assert.throws(() => decodeFrame(edit(json => json.replace('"target":[0,', '"target":[-0,'))), /Invalid target stamp/)
  assert.throws(() => decodeFrame(edit(json => json.replace('"phase":', '"phase":"committed","ph\\u0061se":'))), /Duplicate/)
  assert.throws(() => decodeFrame(edit(json => json.replace('"phase":', '"extra":0,"phase":'))), /Invalid metadata keys/)
  const badHeight = Buffer.from(raw)
  badHeight.writeUInt32LE(0x7fc00000, badHeight.length - 4)
  assert.throws(() => decodeFrame(badHeight), /Nonfinite height/)
  const badVersion = Buffer.from(raw)
  badVersion.writeUInt32LE(3, 4)
  assert.throws(() => decodeFrame(badVersion), /Unsupported/)
})

test('ignores stale delivery and requires an exact base or a selected replacement', () => {
  const [ground, load, brush] = messages
  const state = reconstruct(undefined, ground)
  assert.equal(reconstruct(state, ground), state)
  assert.throws(() => reconstruct(state, brush), ResyncRequired)
  assert.throws(() => reconstruct(undefined, load), ResyncRequired)
  const replacement = { ...ground, layout: { ...ground.layout, source: ['engine', 'kernel', 'painting', 'new'] as const } }
  assert.throws(() => reconstruct(state, replacement), ResyncRequired)
  assert.equal(reconstruct(state, replacement, true).layout.source[3], 'new')
  assert.throws(() => reconstruct(state, { ...load, stamp: { ...load.stamp, revision: 0 } }), ResyncRequired)
})

test('registers native centers and extents, uses the capture halo, and retains albedo UVs when flat', () => {
  const ground = reconstruct(undefined, messages[0])
  const heights = ground.heights.map((_, i) => (i % 112) * 25 + Math.floor(i / 112) * 50)
  const surface = { ...ground, heights }
  const geometry = createGeometry(surface, false)
  const position = geometry.getAttribute('position')
  const normal = geometry.getAttribute('normal')
  const uv = geometry.getAttribute('uv')
  const center = 113
  const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-7)
  near(position.getX(0), -0.0055)
  near(position.getZ(0), -0.002)
  near(position.getX(center), -0.00545)
  near(position.getZ(center), -0.00195)
  near(position.getY(center), 75e-6)
  near(uv.getX(center), 1.5 / 112)
  near(uv.getY(center), 1.5 / 42)
  near(normal.getX(center), -0.25 / Math.hypot(0.25, 1, 0.5))
  near(normal.getZ(center), -0.50 / Math.hypot(0.25, 1, 0.5))
  heights[112] += 100 // Change only an invisible left halo sample.
  const before = normal.getX(center)
  refreshRelief(geometry, surface, false, [0, 1, 1, 1])
  assert.notEqual(normal.getX(center), before)
  assert.equal(normal.getX(center - 1), normal.getX(center))
  refreshRelief(geometry, surface, true, [0, 0, 112, 42])
  assert.equal(position.getY(center), 0)
  assert.deepEqual([normal.getX(center), normal.getY(center), normal.getZ(center)].map(v => v + 0), [0, 1, 0])
  near(uv.getX(center), 1.5 / 112)
})

test('incremental displacement and normals exactly match each complete mesh rebuild', () => {
  let state = reconstruct(undefined, messages[0])
  const geometry = createGeometry(state, false)
  for (const frame of messages.slice(1)) {
    state = reconstruct(state, frame)
    for (const { rect } of frame.blocks) refreshRelief(geometry, state, false, rect)
    const rebuilt = createGeometry(state, false)
    assert.deepEqual(geometry.getAttribute('position').array, rebuilt.getAttribute('position').array)
    assert.deepEqual(geometry.getAttribute('normal').array, rebuilt.getAttribute('normal').array)
  }
})

test('mesh upload ranges cover batched edits, normal halos and a pending full refresh', () => {
  const state = reconstruct(undefined, decodeFrame(fixture('ground')))
  const [, , w, h] = state.layout.capture
  const geometry = createGeometry(state, false)
  const buffers = ['position', 'normal'].map(key => {
    const attribute = geometry.getAttribute(key)
    assert.ok('updateRanges' in attribute)
    return { attribute, uploaded: attribute.array.slice() }
  })
  function flush(full: boolean) {
    for (const { attribute, uploaded } of buffers) {
      assert.equal(attribute.updateRanges.length, 1)
      const [{ start, count }] = attribute.updateRanges
      assert.equal(count === uploaded.length, full)
      uploaded.set(attribute.array.subarray(start, start + count), start)
      assert.deepEqual(uploaded, attribute.array)
      attribute.clearUpdateRanges()
    }
  }
  function touch(x: number, y: number) {
    state.heights[y * w + x] += 100
    refreshRelief(geometry, state, false, [x, y, 1, 1])
  }
  touch(52, 24)
  touch(0, 10)
  touch(92, 26)
  flush(false)
  touch(w - 1, h - 2)
  flush(false)
  touch(52, 24)
  refreshRelief(geometry, state, true, [0, 0, w, h])
  flush(true)
})

test('normals use a one-sided slope at a canvas edge and zero on a one-site axis', () => {
  const sample = reconstruct(undefined, messages[0])
  const surface = {
    ...sample,
    layout: { ...sample.layout, canvas: [2, 1] as const, view: [0, 0, 2, 1] as const,
      capture: [0, 0, 2, 1] as const, pitchUm: 100, datumUm: 500 },
    heights: new Float32Array([-25, 75]),
    rgb: new Uint8Array(6),
  }
  const geometry = createGeometry(surface, false)
  const position = geometry.getAttribute('position')
  const normal = geometry.getAttribute('normal')
  for (const [index, height] of [[5, -25e-6], [6, 75e-6]]) {
    assert.ok(Math.abs(position.getY(index) - height) < 1e-10)
    assert.ok(Math.abs(normal.getX(index) + Math.SQRT1_2) < 1e-7)
    assert.ok(Math.abs(normal.getY(index) - Math.SQRT1_2) < 1e-7)
    assert.equal(Math.abs(normal.getZ(index)), 0)
  }
})

test('overview uses two triangles and uploads the same finish height as the dense mesh', () => {
  const surface = reconstruct(undefined, decodeFrame(fixture('ground-prepared')))
  const [cx, cy, cw, ch] = surface.layout.capture
  const [x, y, w, h] = surface.layout.view
  const quad = reliefQuad(surface)
  assert.equal(quad.getIndex()?.count, 6)
  assert.equal(quad.getAttribute('position').count, 4)
  const tex = heightTexture(cw, ch)
  for (const finish of ['profile', 'fresh-oil-v1', 'fresh-oil-v2', 'soft-oil-v1'] as const) {
    writeReliefTexture(tex, surface, [0, 0, cw, ch], finish)
    const mesh = createGeometry(surface, false, finish)
    for (let row = 0; row < h; row++) {
      for (let col = 0; col < w; col++) {
        const actual = mesh.getAttribute('position').getY((row + 1) * (w + 2) + col + 1)
        const expected = (tex.image.data as Float32Array)[(row+y-cy)*cw+col+x-cx] * 1e-6
        assert.ok(Math.abs(actual - expected) < 1e-9)
      }
    }
    mesh.dispose()
  }
  tex.dispose()
  quad.dispose()
})
