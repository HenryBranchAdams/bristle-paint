import { DataTexture, LinearFilter, LinearMipmapLinearFilter, Mesh } from 'three'

// The dedicated review page owns this hook. No material state enters the viewer API.
export function installFinish(native, bytes, coatRoughness) {
  const [, , w, h] = native.layout.capture
  if (bytes && bytes.length !== w * h * 4) throw new Error('Finish map does not match the capture')
  if (coatRoughness !== undefined && !(coatRoughness >= 0 && coatRoughness <= 1)) {
    throw new Error('Invalid clearcoat roughness')
  }
  const texture = bytes && new DataTexture(bytes, w, h)
  if (texture) {
    texture.generateMipmaps = true
    texture.minFilter = LinearMipmapLinearFilter
    texture.magFilter = LinearFilter
    texture.needsUpdate = true
  }
  const previous = Mesh.prototype.onBeforeRender
  const configured = new WeakSet()
  let applications = 0
  Mesh.prototype.onBeforeRender = function (renderer, scene, camera, geometry, material, group) {
    previous.call(this, renderer, scene, camera, geometry, material, group)
    if (!material.isMeshPhysicalMaterial || !material.map?.isDataTexture || configured.has(material)) return
    if (material.map.image.width !== w || material.map.image.height !== h) {
      throw new Error('Finish map and native color have different grids')
    }
    if (texture) {
      material.roughness = 1
      material.clearcoat = 1
      material.roughnessMap = texture
      material.clearcoatMap = texture
    }
    if (coatRoughness !== undefined) material.clearcoatRoughness = coatRoughness
    material.needsUpdate = true
    configured.add(material)
    applications++
  }
  return {
    count: () => applications,
    dispose() {
      Mesh.prototype.onBeforeRender = previous
      texture?.dispose()
    },
  }
}
