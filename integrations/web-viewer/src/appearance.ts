import { DataTexture, EquirectangularReflectionMapping, FloatType, LinearFilter, Vector3 } from 'three'
import profiles from '../../../engine/materials/render-profiles.json'
import oil from '../../../engine/materials/fresh-oil.json'

export const appearanceCatalog = profiles
export const freshOil = oil
export type Finish = 'fresh-oil-v2' | 'fresh-oil-v1' | 'soft-oil-v1' | 'profile'

// Display settings used by the soft-light oil render.
export const softOil = {
  light: { azimuth: 250, elevation: 64, key: 1.58, fill: 1.25 },
  environmentStrength: 0.40, specularIntensity: 0.24, reliefFraction: 0.32,
} as const

export function displayOilThickness(height: number, ground: number, finish: Finish) {
  return finish === 'soft-oil-v1'
    ? Math.fround(ground + softOil.reliefFraction * (height - ground)) - ground
    : height - ground
}

export function oilRoughnessByte(thicknessUm: number) {
  const t = Math.min(1, Math.max(0, thicknessUm / oil.loaded_depth_um))
  const coverage = t * t * (3 - 2 * t)
  const primer = oil.primer_roughness ** 2
  return Math.round(255 * Math.sqrt(primer + (oil.loaded_alpha - primer) * coverage))
}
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
