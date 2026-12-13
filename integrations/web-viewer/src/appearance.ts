import { DataTexture, EquirectangularReflectionMapping, FloatType, LinearFilter, Vector3 } from 'three'
import profiles from '../../../bristle_paint/materials/render-profiles.json'
import oil from '../../../bristle_paint/materials/fresh-oil.json'
import softLight from '../../../bristle_paint/materials/soft-light.json'

export const appearanceCatalog = profiles
export const freshOil = oil
export type Finish = 'fresh-oil-v2' | 'fresh-oil-v1' | 'soft-oil-v1' | 'profile'

// Display settings used by the soft-light oil render.
const { azimuth, elevation, key, fill, ...softMaterial } = softLight
export const softOil = {
  light: { azimuth, elevation, key, fill },
  ...softMaterial,
} as const

const appearanceLimits = {
  azimuth: [0, 360], elevation: [0, 90], key: [0, 20], fill: [0, 20],
  environmentStrength: [0, 2], specularIntensity: [0, 1], reliefFraction: [0, 2], roughnessScale: [0, 2],
} as const

export type CustomViewerAppearance = Readonly<{
  preset: 'custom'
  name: string
} & Record<keyof typeof appearanceLimits, number>>

export type ViewerAppearance = Readonly<{ preset: 'soft-light' }> | CustomViewerAppearance

export function parseViewerAppearance(input: unknown): ViewerAppearance {
  if (!input || typeof input !== 'object' || Array.isArray(input)) throw new TypeError('Invalid viewer appearance')
  const values = input as Record<string, unknown>
  const keys = Object.keys(values)
  if (values.preset === 'soft-light' && keys.length === 1 && Object.hasOwn(values, 'preset')) {
    return { preset: 'soft-light' }
  }
  if (values.preset !== 'custom' || !Object.hasOwn(values, 'preset') || !Object.hasOwn(values, 'name')
    || keys.some(key => key !== 'preset' && key !== 'name' && !Object.hasOwn(appearanceLimits, key))) {
    throw new TypeError('Invalid viewer appearance preset or setting')
  }
  const name = typeof values.name === 'string' ? values.name : ''
  if (!name.trim() || [...name].length > 60 || /(?! )[\p{C}\p{Z}]/u.test(name)) {
    throw new TypeError('Custom appearance needs a printable name of 1 to 60 characters')
  }
  const controls = Object.fromEntries(Object.entries(appearanceLimits).map(([field, [min, max]]) => {
    const value = values[field]
    if (!Object.hasOwn(values, field) || typeof value !== 'number' || !Number.isFinite(value) || value < min || value > max) {
      throw new RangeError(`Invalid viewer appearance setting: ${field}`)
    }
    return [field, value]
  }))
  return { preset: 'custom', name: name.trim(), ...controls } as CustomViewerAppearance
}

export function displayOilThickness(height: number, ground: number, finish: Finish, reliefFraction = softOil.reliefFraction) {
  return finish === 'soft-oil-v1'
    ? Math.fround(ground + reliefFraction * (height - ground)) - ground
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
