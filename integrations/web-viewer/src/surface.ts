export type Rect = readonly [x: number, y: number, width: number, height: number]
export type Stamp = Readonly<{ sequence: number; revision: number; digest: string; nativeMs: number }>
type Layout = Readonly<{
  source: readonly [engine: string, kernel: string, painting: string, epoch: string]
  canvas: readonly [number, number]
  view: Rect
  capture: Rect
  pitchUm: number
  datumUm: number
}>
type Block = { rect: Rect; rgb: Uint8Array; heights: Float32Array }
type Grounds = { ground?: Float32Array; restoredGround?: Float32Array }
export type Frame = Grounds & { layout: Layout; stamp: Stamp; base?: number; blocks: Block[] }
export type Surface = Grounds & { layout: Layout; stamp: Stamp; rgb: Uint8Array; heights: Float32Array }
export type BinaryFrame = ArrayBuffer | ArrayBufferView
export const standardSites = 4_194_304
export const uhdSites = 3840 * 2160
export const frameByteLimit = (sites: number) => 12 + 262_144 + 15 * sites
export const maxFrameBytes = frameByteLimit(standardSites)
const littleEndian = new Uint8Array(new Uint16Array([1]).buffer)[0] === 1

export class ResyncRequired extends Error {
  override name = 'ResyncRequired'
}

function requireWire(condition: unknown, message: string): asserts condition {
  if (!condition) throw new Error(message)
}

function uint(value: unknown, token: unknown, max = Number.MAX_SAFE_INTEGER): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0 && value <= max
    && typeof token === 'string' && /^(0|[1-9][0-9]*)$/.test(token)
}

function tuple(value: unknown, length: number): value is unknown[] {
  return Array.isArray(value) && value.length === length
}

function metadata(bytes: Uint8Array) {
  requireWire(!bytes.some(byte => byte > 127), 'Metadata must be ASCII')
  const json = new TextDecoder().decode(bytes)
  const value = JSON.parse(json)
  requireWire(value && typeof value === 'object' && !Array.isArray(value), 'Expected metadata object')
  const seen = new Set<string>()
  // Preserve numeric spelling for integer validation and inspect original keys before JSON.parse can hide duplicates.
  const tokens = JSON.parse(json.replace(/"(?:[^"\\]|\\.)*"\s*:?|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/g, token => {
    if (!token.startsWith('"')) return JSON.stringify(token)
    if (token.endsWith(':')) {
      const key = JSON.parse(token.slice(0, -1))
      requireWire(!seen.has(key), 'Duplicate metadata key')
      seen.add(key)
    }
    return token
  }))
  return { value, tokens }
}

function validateHeights(wire: DataView, start: number, end: number, message: string) {
  for (let i = start; i < end; i += 4) {
    if ((wire.getUint32(i, true) & 0x7f800000) === 0x7f800000) throw new Error(message)
  }
}

/** Validate a complete frame before copying either field into owned storage. */
export function decodeFrame(input: BinaryFrame, limits?: { maxSites: number; maxTextureSize: number }): Frame {
  let bytes = ArrayBuffer.isView(input)
    ? new Uint8Array(input.buffer, input.byteOffset, input.byteLength)
    : new Uint8Array(input)
  const siteLimit = limits?.maxSites ?? standardSites
  requireWire(Number.isSafeInteger(siteLimit) && siteLimit > 0 && siteLimit <= uhdSites, 'Invalid site budget')
  requireWire(bytes.length >= 13 && bytes.length <= frameByteLimit(siteLimit), 'Invalid frame size')
  // Another worker can change shared input between validation and decoding.
  if (!(bytes.buffer instanceof ArrayBuffer)) bytes = bytes.slice()
  const wire = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  const version = wire.getUint32(4, true)
  requireWire(wire.getUint32(0) === 0x4252534c && (version === 1 || version === 2), 'Unsupported BRSL frame')
  const header = wire.getUint32(8, true)
  requireWire(header > 0 && header <= 262_144 && 12 + header <= bytes.length, 'Invalid metadata size')
  const { value: m, tokens: t } = metadata(bytes.subarray(12, 12 + header))
  const patch = Object.hasOwn(m, 'base') || Object.hasOwn(m, 'tiles')
  const keys = ['source', 'canvas', 'view', 'pitch_um', 'datum_um', 'target', 'phase']
  if (patch) keys.push('base', 'tiles')
  requireWire(version === 1 || !patch, 'Prepared ground requires a full snapshot')
  const restored = version === 2 && Object.hasOwn(m, 'restored_ground')
  if (restored) {
    requireWire(m.restored_ground === true, 'Invalid restored ground')
    keys.push('restored_ground')
  }
  requireWire(Object.keys(m).length === keys.length && keys.every(key => Object.hasOwn(m, key)), 'Invalid metadata keys')
  requireWire(m.phase === 'committed', 'Unsupported phase')
  requireWire(tuple(m.source, 4) && m.source.every((v: unknown) => typeof v === 'string' && /^[A-Za-z0-9._:-]{1,128}$/.test(v)), 'Invalid source')
  requireWire(tuple(m.canvas, 2) && m.canvas.every((v: unknown, i: number) => uint(v, t.canvas[i], 16384) && v > 0), 'Invalid canvas')
  requireWire(tuple(m.view, 4) && m.view.every((v: unknown, i: number) => uint(v, t.view[i], 16384)), 'Invalid view')
  const canvas = m.canvas as unknown as Layout['canvas']
  const view = m.view as unknown as Rect
  const [x, y, width, height] = view
  requireWire(width && height && x + width <= canvas[0] && y + height <= canvas[1], 'View outside canvas')
  requireWire(Number.isFinite(m.pitch_um) && m.pitch_um > 0 && Number.isFinite(m.datum_um), 'Invalid calibration')
  requireWire(tuple(m.target, 4), 'Invalid target')
  const [sequence, revision, digest, nativeMs] = m.target
  requireWire(uint(sequence, t.target[0]) && uint(revision, t.target[1])
    && typeof digest === 'string' && /^[0-9a-f]{64}$/.test(digest)
    && typeof nativeMs === 'number' && Number.isFinite(nativeMs) && nativeMs >= 0, 'Invalid target stamp')

  const left = Math.max(0, x - 1)
  const top = Math.max(0, y - 1)
  const cw = Math.min(canvas[0], x + width + 1) - left
  const ch = Math.min(canvas[1], y + height + 1) - top
  requireWire(cw * ch <= siteLimit && Math.max(cw, ch) <= (limits?.maxTextureSize ?? 16384), 'Capture too large')
  const layout: Layout = { source: m.source as unknown as Layout['source'], canvas, view,
    capture: [left, top, cw, ch], pitchUm: m.pitch_um, datumUm: m.datum_um }
  let rects: Rect[] = [[0, 0, cw, ch]]
  if (patch) {
    requireWire(uint(m.base, t.base) && m.base < sequence, 'Invalid patch base')
    requireWire(Array.isArray(m.tiles) && m.tiles.length <= 16_384, 'Invalid tiles')
    const columns = Math.ceil(cw / 32)
    const count = columns * Math.ceil(ch / 32)
    let previous = -1
    rects = m.tiles.map((index: unknown, i: number): Rect => {
      requireWire(uint(index, t.tiles[i], count - 1) && index > previous, 'Invalid tile order or index')
      previous = index
      const tx = (index % columns) * 32
      const ty = Math.floor(index / columns) * 32
      return [tx, ty, Math.min(32, cw - tx), Math.min(32, ch - ty)]
    })
  }

  const start = 12 + header
  const groundStart = rects.reduce((sum, [, , w, h]) => sum + 7 * w * h, start)
  const groundBytes = version === 2 ? cw * ch * 4 : 0
  requireWire(groundStart + groundBytes * (restored ? 2 : 1) === bytes.length, 'Incorrect payload length')
  let scan = start
  for (const [, , w, h] of rects) {
    const sites = w * h
    validateHeights(wire, scan + 3 * sites, scan + 7 * sites, 'Nonfinite height')
    scan += 7 * sites
  }
  validateHeights(wire, groundStart, bytes.length, 'Nonfinite ground')
  let offset = start
  function readHeights(sites: number) {
    // A wire plane may start on any byte. A copy both aligns and owns it.
    if (littleEndian) {
      const start = offset
      offset += sites * 4
      return new Float32Array(bytes.slice(start, offset).buffer)
    }
    const data = new Float32Array(sites)
    for (let i = 0; i < sites; i++, offset += 4) data[i] = wire.getFloat32(offset, true)
    return data
  }
  const blocks = rects.map(rect => {
    const sites = rect[2] * rect[3]
    const rgb = bytes.slice(offset, offset + 3 * sites)
    offset += 3 * sites
    const heights = readHeights(sites)
    return { rect, rgb, heights }
  })
  const ground = version === 2 ? readHeights(cw * ch) : undefined
  const restoredGround = restored ? readHeights(cw * ch) : undefined
  return { layout, stamp: { sequence, revision, digest, nativeMs }, base: patch ? m.base : undefined, blocks, ground, restoredGround }
}

function same(a: readonly unknown[], b: readonly unknown[]) {
  return a.every((value, i) => value === b[i])
}

/** Reconstruct a complete state from a validated frame. Stale frames return the existing object. */
export function reconstruct(current: Surface | undefined, frame: Frame, replaceEpoch = false): Surface {
  return reconstructSurface(current, frame, replaceEpoch, false)
}

/** The viewer may reuse its private RGB and height planes after decodeFrame
 * validates every block and the history checks below confirm the exact base. */
export function reconstructSurface(current: Surface | undefined, frame: Frame, replaceEpoch: boolean,
  reuseOwnedPlanes: boolean): Surface {
  const { layout, stamp, base, blocks } = frame
  if (current && current.layout.source[3] === layout.source[3]) {
    if (stamp.sequence <= current.stamp.sequence) return current
    const old = current.layout
    if (!same(old.source, layout.source) || !same(old.canvas, layout.canvas) || !same(old.view, layout.view)
      || old.pitchUm !== layout.pitchUm || old.datumUm !== layout.datumUm
      || stamp.revision < current.stamp.revision || stamp.nativeMs < current.stamp.nativeMs
      || (stamp.revision === current.stamp.revision && stamp.digest !== current.stamp.digest)) {
      throw new ResyncRequired('Incompatible surface layout or history')
    }
  } else if (current && (base !== undefined || !replaceEpoch)) {
    throw new ResyncRequired('Unexpected surface epoch')
  }
  if (base === undefined) return { layout, stamp, rgb: blocks[0].rgb, heights: blocks[0].heights,
    ground: frame.ground, restoredGround: frame.restoredGround }
  if (!current || base !== current.stamp.sequence) throw new ResyncRequired('Missing exact base sequence')
  const copyPlanes = blocks.length > 0 && !reuseOwnedPlanes
  const rgb = copyPlanes ? current.rgb.slice() : current.rgb
  const heights = copyPlanes ? current.heights.slice() : current.heights
  const stride = layout.capture[2]
  for (const block of blocks) {
    const [x, y, w, h] = block.rect
    for (let row = 0; row < h; row++) {
      const dest = (y + row) * stride + x
      rgb.set(block.rgb.subarray(row * w * 3, (row + 1) * w * 3), dest * 3)
      heights.set(block.heights.subarray(row * w, (row + 1) * w), dest)
    }
  }
  return { layout, stamp, rgb, heights, ground: current.ground, restoredGround: current.restoredGround }
}
