import { Box2, DataTexture, type WebGLRenderer } from 'three'
import type { Rect } from './surface'

const maxRegions = 4

function area(box: Box2) {
  return (box.max.x - box.min.x) * (box.max.y - box.min.y)
}

/** A batch spans accepted patches up to the next draw. The CPU images always
 * contain the entire latest surface, including unchanged texels between tiles. */
export class TextureUploads {
  private bounds = new Box2()
  private regions: Box2[] = []
  private capped = false
  private tile = new Box2()
  private sites = 0
  private resident = new WeakMap<DataTexture, number>()

  watch(texture: DataTexture) {
    texture.onUpdate = () => this.resident.set(texture, texture.version)
  }

  include([x, y, width, height]: Rect) {
    const tile = this.tile
    tile.min.set(x, y)
    tile.max.set(x + width, y + height)
    this.bounds.union(tile)
    this.sites += width * height
    if (this.capped) return
    // Fold touching tiles into clusters. An enlarged box can reach a cluster
    // checked earlier, so restart after each merge (at most four).
    for (let i = 0; i < this.regions.length;) {
      const region = this.regions[i]
      if (region.containsBox(tile)) return
      if (region.intersectsBox(tile)) {
        tile.union(region)
        this.regions.splice(i, 1)
        i = 0
      } else {
        i++
      }
    }
    if (this.regions.length === maxRegions) this.capped = true
    else this.regions.push(tile.clone())
  }

  clear() {
    this.regions.length = 0
    this.capped = false
    this.bounds.makeEmpty()
    this.sites = 0
  }

  contextRestored() {
    this.clear()
    this.resident = new WeakMap()
  }

  private uploadRegions(width: number, height: number) {
    const limit = Math.min(width * height / 4, 4 * this.sites)
    if (area(this.bounds) <= limit) return [this.bounds]
    if (!this.capped && this.regions.reduce((sum, box) => sum + area(box), 0) <= limit) return this.regions
  }

  flush(renderer: WebGLRenderer, textures: (DataTexture | undefined)[]) {
    if (!this.sites) return
    for (const texture of textures) {
      if (!texture) continue
      const { width, height, data } = texture.image
      const regions = this.uploadRegions(width, height)
      if (!regions || this.resident.get(texture) !== texture.version) {
        texture.needsUpdate = true
        continue
      }
      // r182 updateRanges assumes four components. A CPU-only copy source lets
      // Three set the row stride and use the destination format (including R32F),
      // restore unpack state, and regenerate the destination's mipmaps once.
      const source = new DataTexture(data, width, height)
      // copyTextureToTexture binds slot 0. A cached binding in r182 can elide
      // activeTexture even when a different texture unit is currently active.
      renderer.state.activeTexture(renderer.getContext().TEXTURE0)
      // Only version-matched resident textures reach this point. The flag
      // controls generation after a level-zero copy, without reallocating
      // storage. Restore it for the final copy and on an interrupted batch.
      const mipmaps = texture.generateMipmaps
      try {
        for (const [i, region] of regions.entries()) {
          texture.generateMipmaps = mipmaps && i === regions.length - 1
          renderer.copyTextureToTexture(source, texture, region, region.min)
        }
      } finally {
        texture.generateMipmaps = mipmaps
      }
    }
    this.clear()
  }
}
