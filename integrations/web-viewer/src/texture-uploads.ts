import { Box2, DataTexture, type WebGLRenderer } from 'three'
import type { Rect } from './surface'

/** A batch spans accepted patches up to the next draw. The CPU images always
 * contain the entire latest surface, including unchanged texels between tiles. */
export class TextureUploads {
  private bounds = new Box2()
  private sites = 0
  private resident = new WeakMap<DataTexture, number>()

  watch(texture: DataTexture) {
    texture.onUpdate = () => this.resident.set(texture, texture.version)
  }

  include([x, y, width, height]: Rect) {
    const { min, max } = this.bounds
    min.set(Math.min(min.x, x), Math.min(min.y, y))
    max.set(Math.max(max.x, x + width), Math.max(max.y, y + height))
    this.sites += width * height
  }

  clear() {
    this.bounds.makeEmpty()
    this.sites = 0
  }

  contextRestored() {
    this.clear()
    this.resident = new WeakMap()
  }

  flush(renderer: WebGLRenderer, textures: (DataTexture | undefined)[]) {
    if (!this.sites) return
    const { min, max } = this.bounds
    const area = (max.x - min.x) * (max.y - min.y)
    for (const texture of textures) {
      if (!texture) continue
      const { width, height, data } = texture.image
      // Use ordinary Three uploads for new, globally invalidated or scattered
      // surfaces. Bound both the fraction of the image and extra unchanged sites.
      if (this.resident.get(texture) !== texture.version || area > width * height / 4 || area > 4 * this.sites) {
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
      renderer.copyTextureToTexture(source, texture, this.bounds, min)
    }
    this.clear()
  }
}
