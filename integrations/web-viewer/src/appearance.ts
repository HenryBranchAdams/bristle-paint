import { DataTexture, EquirectangularReflectionMapping, FloatType, LinearFilter, Vector3 } from 'three'
import profiles from './render-profiles.json'

export const appearanceCatalog = profiles
type Environment = typeof profiles.environments['panels-v1']

const radians = Math.PI / 180

export function lightDirection(azimuth: number, elevation: number) {
  const a = azimuth * radians
  const e = elevation * radians
  return new Vector3(Math.cos(a) * Math.cos(e), Math.sin(e), Math.sin(a) * Math.cos(e))
}

export function studioEnvironment(recipe: Environment) {
  const [width, height] = recipe.size
  const panels = recipe.panels.map(panel => ({
    ...panel, vector: lightDirection(panel.direction[0], panel.direction[1]),
  }))
  const rgba = new Float32Array(width * height * 4)
  for (let row = 0; row < height; row++) {
    const elevation = ((row + 0.5) / height - 0.5) * 180
    for (let col = 0; col < width; col++) {
      const direction = lightDirection(((col + 0.5) / width - 0.5) * 360, elevation)
      let value = recipe.room
      for (const panel of panels) {
        value += panel.radiance * Math.max(0, panel.vector.dot(direction)) ** panel.exponent
      }
      rgba.set([value, value, value, 1], (row * width + col) * 4)
    }
  }
  // DataTexture rows run from the south pole to the north pole in Three.js.
  const texture = new DataTexture(rgba, width, height)
  texture.type = FloatType
  texture.mapping = EquirectangularReflectionMapping
  texture.minFilter = texture.magFilter = LinearFilter
  texture.needsUpdate = true
  return texture
}
