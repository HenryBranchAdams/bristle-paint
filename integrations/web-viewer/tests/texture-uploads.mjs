import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { launchChromium } from './chromium.mjs'
import { createServer } from 'vite'

// A nonzero crop origin, a one-site halo and short right/bottom tiles.
const width = 259, height = 191
const columns = Math.ceil(width / 32)
const tileAt = (x, y) => Math.floor(y / 32) * columns + Math.floor(x / 32)

function painting() {
  const rgb = Buffer.alloc(width * height * 3, 180)
  const heights = Buffer.alloc(width * height * 4)
  let sequence = 0
  function encode(tiles, epoch) {
    const full = tiles === undefined
    const json = Buffer.from(JSON.stringify({
      source: ['test', 'kernel', 'painting', epoch], canvas: [300, 220], view: [7, 9, width - 2, height - 2],
      pitch_um: 100, datum_um: 0, target: [sequence, sequence, 'a'.repeat(64), sequence], phase: 'committed',
      ...(full ? {} : { base: sequence - 1, tiles }),
    }))
    const header = Buffer.alloc(12)
    header.write('BRSL')
    header.writeUInt32LE(full ? 2 : 1, 4)
    header.writeUInt32LE(json.length, 8)
    const parts = [header, json]
    if (full) return Buffer.concat([...parts, rgb, heights, Buffer.alloc(heights.length)])
    for (const tile of tiles) {
      const x = tile % columns * 32, y = Math.floor(tile / columns) * 32
      for (const [plane, components] of [[rgb, 3], [heights, 4]]) {
        for (let row = y; row < Math.min(height, y + 32); row++) {
          const start = row * width + x
          parts.push(plane.subarray(start * components, (start + Math.min(width - x, 32)) * components))
        }
      }
    }
    return Buffer.concat(parts)
  }
  return {
    full: (epoch = 'first') => encode(undefined, epoch),
    change(points, epoch = 'first') {
      sequence++
      for (const [x, y, color, relief] of points) {
        const site = y * width + x
        rgb.writeUIntBE(color, site * 3, 3)
        heights.writeFloatLE(relief, site * 4)
      }
      const tiles = [...new Set(points.map(([x, y]) => tileAt(x, y)))].sort((a, b) => a - b)
      return encode(tiles, epoch)
    },
  }
}

test('UHD tile batches use bounded WebGL uploads and match a prepared full snapshot', { timeout: 60000 }, async t => {
  const root = fileURLToPath(new URL('../', import.meta.url))
  const server = await createServer({ root, logLevel: 'error', server: { host: '127.0.0.1', port: 0 } })
  await server.listen()
  t.after(() => server.close())
  const browser = await launchChromium()
  t.after(() => browser.close())
  const packets = new Map()
  const errors = []
  async function open(profile) {
    const page = await browser.newPage({ viewport: { width: 640, height: 480 } })
    page.on('pageerror', error => errors.push(String(error)))
    await page.route('**/fixture', route => route.fulfill({ contentType: 'text/html',
      body: '<body style="margin:0"><main style="width:100vw;height:100vh"></main></body>' }))
    await page.route('**/packet/*', route => route.fulfill({ body: packets.get(new URL(route.request().url()).pathname) }))
    await page.goto(server.resolvedUrls.local[0] + 'fixture')
    await page.evaluate(async profile => {
      const { createViewer } = await import('/src/index.ts')
      window.viewer = createViewer(document.querySelector('main'), { captureProfile: profile, reliefGeometry: 'texture' })
      window.viewer.setSessionAppearance({ preset: 'soft-light' })
      const gl = document.querySelector('canvas').getContext('webgl2')
      window.calls = []
      const upload = gl.texSubImage2D.bind(gl)
      gl.texSubImage2D = (...args) => {
        window.calls.push({ rect: args.slice(2, 6), format: args[6], type: args[7] })
        return upload(...args)
      }
      const mipmap = gl.generateMipmap.bind(gl)
      gl.generateMipmap = (...args) => { window.calls.push('mipmap'); return mipmap(...args) }
    }, profile)
    return page
  }
  const actual = await open('uhd'), oracle = await open('standard')
  async function apply(page, frames) {
    const paths = frames.map((frame, index) => {
      const path = '/packet/' + index
      packets.set(path, frame)
      return path
    })
    return page.evaluate(async paths => {
      const frames = await Promise.all(paths.map(async path => (await fetch(path)).arrayBuffer()))
      window.calls.length = 0
      for (const frame of frames) window.viewer.applyUpdate(frame, { replaceEpoch: true })
      window.viewer.render()
      const gl = document.querySelector('canvas').getContext('webgl2')
      const error = gl.isContextLost() ? gl.NO_ERROR : gl.getError()
      if (error !== gl.NO_ERROR) throw new Error('WebGL error during texture refresh: ' + error)
      return window.calls
    }, paths)
  }
  async function pixels(label) {
    const [a, b] = await Promise.all([actual, oracle].map(page => page.locator('canvas').screenshot()))
    assert.ok(a.equals(b), label + ' must match the full snapshot pixel for pixel')
    return a
  }
  const paint = painting()
  async function batch(name, frames, epoch) {
    const calls = await apply(actual, frames)
    await apply(oracle, [paint.full(epoch)])
    return { calls, image: await pixels(name) }
  }
  function expectUpload(calls, rect) {
    assert.equal(calls.filter(c => c === 'mipmap').length, 2)
    const uploads = calls.filter(c => c !== 'mipmap')
    assert.deepEqual(uploads.map(c => [c.format, c.type]).sort(), [[6403, 5126], [6408, 5121], [6408, 5121]])
    assert.deepEqual(uploads.map(c => c.rect), [rect, rect, rect])
  }

  const initial = await batch('initial', [paint.full()])
  const across = paint.change([[31, 32, 0xb35119, 160], [32, 32, 0x134393, 310], [33, 63, 0x1a7099, 70]])
  const invalid = Buffer.from(across)
  invalid.writeFloatLE(NaN, invalid.length - 4)
  // The invalid height is in the last tile. A later relight rereads both
  // backing planes, making any earlier partial write visible.
  await assert.rejects(apply(actual, [invalid]), /Nonfinite height/)
  const relight = { preset: 'custom', name: 'Check baseline', reliefFraction: 0.8,
    azimuth: 315, elevation: 20, key: 1.4, fill: 1.1, environmentStrength: 0.5, specularIntensity: 0.4, roughnessScale: 1.2 }
  for (const page of [actual, oracle]) {
    await page.evaluate(look => { window.viewer.setSessionAppearance(look); window.viewer.render() }, relight)
  }
  await pixels('relit baseline after invalid last tile')
  for (const page of [actual, oracle]) {
    await page.evaluate(() => { window.viewer.setSessionAppearance({ preset: 'soft-light' }); window.viewer.render() })
  }
  // Count payload bytes cloned by typed-array slice during the first edit.
  // The wire decoder also slices tile RGB, which fits inside the wire budget.
  packets.set('/packet/local', across)
  const local = await actual.evaluate(async () => {
    const input = await (await fetch('/packet/local')).arrayBuffer()
    const proto = Object.getPrototypeOf(Uint8Array.prototype)
    const original = proto.slice
    let bytes = 0
    proto.slice = function (...args) {
      const result = original.apply(this, args)
      bytes += result.byteLength
      return result
    }
    window.calls.length = 0
    try { window.viewer.applyUpdate(input) } finally { proto.slice = original }
    window.viewer.render()
    return { bytes, calls: window.calls }
  })
  assert.ok(local.bytes <= across.length, `local update sliced ${local.bytes} bytes for a ${across.length}-byte patch`)
  await apply(oracle, [paint.full()])
  const boundary = { image: await pixels('across a tile boundary'), calls: local.calls }
  assert.ok(!initial.image.equals(boundary.image))
  expectUpload(boundary.calls, [0, 32, 64, 32])
  const overlap = await batch('coalesced and overlapping updates', [
    paint.change([[34, 48, 0xeeac12, 80], [64, 63, 0x4623b4, 600]]),
    paint.change([[34, 48, 0x234512, 410], [65, 64, 0x19324c, 220]]),
  ])
  expectUpload(overlap.calls, [32, 32, 64, 64])
  const edge = await batch('clipped last tiles and halo slope', [
    paint.change([[257, 189, 0x214593, 800], [258, 189, 0x432b91, 400], [257, 190, 0x193a91, 500]]),
  ])
  expectUpload(edge.calls, [256, 160, 3, 31])
  assert.ok(!edge.image.equals(overlap.image))
  const empty = paint.change([])
  const unchanged = await batch('empty and repeated delivery', [empty, empty])
  assert.deepEqual(unchanged.calls, [])
  assert.ok(unchanged.image.equals(edge.image))

  const scattered = await batch('widely separated tiles', [paint.change([[4, 4, 0x429123, 160], [250, 183, 0x128476, 120]])])
  assert.equal(scattered.calls.filter(c => c === 'mipmap').length, 2)
  const rects = scattered.calls.filter(c => c !== 'mipmap').map(c => c.rect)
  assert.deepEqual(rects, Array.from({ length: 3 }, () => [[0, 0, 32, 32], [224, 160, 32, 31]]).flat())

  const capped = await batch('five widely separated tiles exceed the batch limit', [paint.change(
    [[2, 2], [98, 2], [194, 2], [2, 130], [194, 130]].map(([x, y]) => [x, y, 0xac1284, 420]),
  )])
  expectUpload(capped.calls, [0, 0, width, height])
  const epoch = 'replacement'
  const queued = paint.change([[100, 100, 0x158823, 310]])
  const fresh = paint.full(epoch)
  const post = paint.change([[100, 100, 0x174591, 20]], epoch)
  const replaced = await batch('replace queued tiles and patch before first draw', [queued, fresh, post], epoch)
  expectUpload(replaced.calls, [0, 0, width, height])

  for (const page of [actual, oracle]) {
    await page.setViewportSize({ width: 709, height: 505 })
    await page.evaluate(() => {
      window.viewer.setLight({ azimuth: 61, elevation: 18 })
      window.viewer.setCamera({ zoom: 1.2, tilt: 25 })
      window.viewer.render()
    })
  }
  await pixels('resized and relit')
  // Accept another edit while the context is lost. Restoration must redraw the
  // latest pixels and lighting even if no subsequent patch arrives.
  await actual.evaluate(async () => {
    const canvas = document.querySelector('canvas')
    const gl = canvas.getContext('webgl2')
    window.loss = gl.getExtension('WEBGL_lose_context')
    if (!window.loss) throw new Error('This test requires WEBGL_lose_context')
    const lost = new Promise(ok => canvas.addEventListener('webglcontextlost', ok, { once: true }))
    window.loss.loseContext()
    await lost
  })
  await apply(actual, [paint.change([[103, 98, 0xa16113, 533]], epoch)])
  await apply(oracle, [paint.full(epoch)])
  await actual.evaluate(async () => {
    const canvas = document.querySelector('canvas')
    const restored = new Promise(ok => canvas.addEventListener('webglcontextrestored', ok, { once: true }))
    window.loss.restoreContext()
    await restored
    await new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)))
  })
  await pixels('restored context')
  const resumed = await batch('sparse update after restoration', [paint.change([[104, 99, 0xa19640, 380]], epoch)], epoch)
  expectUpload(resumed.calls, [96, 96, 32, 32])
  const rebuilt = await batch('full replacement after context recovery', [paint.full('third')], 'third')
  expectUpload(rebuilt.calls, [0, 0, width, height])
  // Relighting can invalidate entire material planes while a sparse edit is
  // pending. The full invalidation must take precedence over that edit's box.
  const custom = { preset: 'custom', name: 'Grazing', azimuth: 51, elevation: 15, key: 1.4,
    fill: 1.1, environmentStrength: 0.5, specularIntensity: 0.4, reliefFraction: 0.9, roughnessScale: 1.3 }
  const edit = paint.change([[32, 41, 0x345216, 100]], 'third')
  packets.set('/packet/relight', edit)
  await actual.evaluate(async look => {
    const frame = await (await fetch('/packet/relight')).arrayBuffer()
    window.viewer.applyUpdate(frame)
    window.viewer.setSessionAppearance(look)
    window.viewer.render()
  }, custom)
  await oracle.evaluate(look => window.viewer.setSessionAppearance(look), custom)
  await apply(oracle, [paint.full('third')])
  await pixels('material change with pending tiles')
  assert.equal(await actual.evaluate(() => document.querySelector('canvas').getContext('webgl2').getError()), 0)
  assert.deepEqual(errors, [])
})
