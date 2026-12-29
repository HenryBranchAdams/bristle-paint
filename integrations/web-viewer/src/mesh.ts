import { BufferAttribute, BufferGeometry, DynamicDrawUsage } from 'three'
import { displayOilThickness, freshOil, type Finish } from './appearance'
import type { Rect, Surface } from './surface'

// Keep one contiguous range per attribute until the next draw. Three uploads
// the whole array on creation, then clears ranges after each buffer update.
function markUpdated(attribute: BufferAttribute, start: number, end: number) {
  const pending = attribute.updateRanges[0]
  if (pending) {
    end = Math.max(end, pending.start + pending.count)
    pending.start = Math.min(start, pending.start)
    pending.count = end - pending.start
  } else if (attribute.version > 0) {
    attribute.addUpdateRange(start, end - start)
  }
  attribute.needsUpdate = true
}

export function refreshRelief(geometry: BufferGeometry, surface: Surface, flat: boolean, dirty: Rect,
  finish: Finish = 'profile', reliefFraction?: number) {
  const { view, capture, pitchUm } = surface.layout
  const [x, y, w, h] = view
  const [cx, cy, cw, ch] = capture
  const [dx, dy, dw, dh] = dirty
  const ox = x - cx
  const oy = y - cy
  const columns = w + 2
  // The one-site expansion covers gradients centered outside each changed tile.
  const left = dx - ox <= 1 ? 0 : dx - ox
  const top = dy - oy <= 1 ? 0 : dy - oy
  const right = dx + dw - ox >= w - 1 ? w + 1 : dx + dw - ox + 1
  const bottom = dy + dh - oy >= h - 1 ? h + 1 : dy + dh - oy + 1
  const positions = geometry.getAttribute('position') as BufferAttribute
  const normals = geometry.getAttribute('normal') as BufferAttribute
  const heights = surface.heights
  const { ground, restoredGround } = surface
  const displayGround = restoredGround ?? ground
  const reduceGround = finish === 'fresh-oil-v2' || finish === 'soft-oil-v1'
  const fraction = reduceGround ? freshOil.ground_relief_fraction : 1
  const adjustGround = reduceGround || (finish === 'fresh-oil-v1' && restoredGround)
  const height = adjustGround && ground && displayGround
    ? (site: number) => Math.fround(displayOilThickness(heights[site], ground[site], finish, reliefFraction) + fraction * displayGround[site])
    : (site: number) => heights[site]
  for (let j = top; j <= bottom; j++) {
    const sy = oy + Math.max(0, Math.min(h - 1, j - 1))
    const aY = Math.max(0, sy - 1)
    const bY = Math.min(ch - 1, sy + 1)
    for (let i = left; i <= right; i++) {
      const sx = ox + Math.max(0, Math.min(w - 1, i - 1))
      const aX = Math.max(0, sx - 1)
      const bX = Math.min(cw - 1, sx + 1)
      const index = j * columns + i
      positions.setY(index, flat ? 0 : height(sy * cw + sx) * 1e-6)
      const gx = flat || aX === bX ? 0 : (height(sy * cw + bX) - height(sy * cw + aX)) / (bX - aX) / pitchUm
      const gz = flat || aY === bY ? 0 : (height(bY * cw + sx) - height(aY * cw + sx)) / (bY - aY) / pitchUm
      const length = Math.hypot(gx, 1, gz)
      normals.setXYZ(index, -gx / length, 1 / length, -gz / length)
    }
  }
  const start = (top * columns + left) * 3
  const end = (bottom * columns + right + 1) * 3
  markUpdated(positions, start, end)
  markUpdated(normals, start, end)
}

export function createGeometry(surface: Surface, flat: boolean, finish: Finish = 'profile', reliefFraction?: number) {
  const { view, capture, pitchUm } = surface.layout
  const [x, y, w, h] = view
  const [cx, cy, cw, ch] = capture
  const columns = w + 2
  const rows = h + 2
  const vertices = columns * rows
  const positions = new Float32Array(vertices * 3)
  const uvs = new Float32Array(vertices * 2)
  const Index = vertices <= 65_536 ? Uint16Array : Uint32Array
  const indices = new Index((columns - 1) * (rows - 1) * 6)
  const pitch = pitchUm * 1e-6
  let offset = 0
  for (let j = 0; j < rows; j++) {
    const row = Math.max(0, Math.min(h - 1, j - 1))
    for (let i = 0; i < columns; i++) {
      const col = Math.max(0, Math.min(w - 1, i - 1))
      const index = j * columns + i
      positions[index * 3] = ((i - 1 + col) * 0.5 + 0.5 - w / 2) * pitch
      positions[index * 3 + 2] = ((j - 1 + row) * 0.5 + 0.5 - h / 2) * pitch
      uvs[index * 2] = (x - cx + col + 0.5) / cw
      uvs[index * 2 + 1] = (y - cy + row + 0.5) / ch
      if (i < columns - 1 && j < rows - 1) {
        const below = index + columns
        indices[offset++] = index
        indices[offset++] = below
        indices[offset++] = index + 1
        indices[offset++] = index + 1
        indices[offset++] = below
        indices[offset++] = below + 1
      }
    }
  }
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new BufferAttribute(positions, 3).setUsage(DynamicDrawUsage))
  geometry.setAttribute('normal', new BufferAttribute(new Float32Array(vertices * 3), 3).setUsage(DynamicDrawUsage))
  geometry.setAttribute('uv', new BufferAttribute(uvs, 2))
  geometry.setIndex(new BufferAttribute(indices, 1))
  refreshRelief(geometry, surface, flat, [0, 0, cw, ch], finish, reliefFraction)
  return geometry
}
