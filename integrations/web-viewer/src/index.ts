import {
  AmbientLight, Color, DataTexture, DirectionalLight, LinearFilter, LinearMipmapLinearFilter,
  LinearToneMapping, Mesh, MeshBasicMaterial, MeshDepthMaterial, MeshPhysicalMaterial, NoToneMapping,
  PCFShadowMap, PerspectiveCamera, PMREMGenerator, Scene, SRGBColorSpace,
  Vector3, WebGLRenderer, WebGLRenderTarget,
} from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import {
  appearanceCatalog, displayOilThickness, freshOil, lightDirection, oilRoughnessByte,
  parseViewerAppearance, softOil, studioEnvironment,
} from './appearance'
import type { CustomViewerAppearance, Finish, ViewerAppearance } from './appearance'
import { createGeometry, refreshRelief } from './mesh'
import { heightTexture, installTextureRelief, reliefQuad, writeReliefTexture } from './texture-relief'
import { decodeFrame, standardSites, uhdSites, reconstructSurface } from './surface'
import type { BinaryFrame, Stamp, Surface } from './surface'
import { TextureUploads } from './texture-uploads'
import viewerBudgets from '../../../bristle_paint/materials/viewer-budgets.json'

export { appearanceCatalog, parseViewerAppearance } from './appearance'
export { ResyncRequired } from './surface'
export const maxSurfaceVersion = 2
export type { BinaryFrame, Stamp } from './surface'

export type CameraSettings = {
  tilt?: number
  azimuth?: number
  zoom?: number
  /** Aim in native pixel coordinates measured from the canvas edges. */
  aim?: readonly [number, number]
}
/** A view relative to the fitted surface. A null aim follows the visible center. */
export type CameraState = Readonly<{
  version: 1
  tilt: number
  azimuth: number
  zoom: number
  aim: readonly [number, number] | null
}>
type CameraPose = Omit<CameraState, 'version'>
type CameraListener = (camera: CameraState) => void

export type LightSettings = { azimuth?: number; elevation?: number; key?: number; fill?: number }
export type { CustomViewerAppearance, Finish, ViewerAppearance } from './appearance'
export type ViewerOptions = { maxVertices?: number; maxTexels?: number; maxDisplayPixels?: number; reliefGeometry?: 'displaced' | 'texture'; captureProfile?: 'standard' | 'uhd' }
type Vec3 = readonly [number, number, number]
export type DisplayedStamp = Stamp & Readonly<{ epoch: string }>
type FrameOptions = { replaceEpoch?: boolean }

export interface SurfaceViewer {
  loadSnapshot(frame: BinaryFrame, options?: FrameOptions): DisplayedStamp
  applyUpdate(frame: BinaryFrame, options?: FrameOptions): DisplayedStamp
  setCamera(settings: CameraSettings): void
  getCamera(): CameraState | null
  restoreCamera(saved: CameraState): void
  onCameraChange(listener: CameraListener): () => void
  setLight(settings: LightSettings): void
  setAppearance(id: string, finish?: Finish): void
  setSessionAppearance(appearance: ViewerAppearance): void
  setDiagnostics(settings: { flat?: boolean; unlit?: boolean }): void
  render(): void
  metrics(): {
    triangles: number; geometries: number; textures: number; programs: number
    width: number; height: number; eye: Vec3; target: Vec3
  }
  dispose(): void
}

const radians = Math.PI / 180
export const defaultCamera: CameraState = { version: 1, tilt: 0.01, azimuth: 90, zoom: 1.1, aim: null }

function sameCamera(a: CameraState | null, b: CameraState) {
  if (!a) return false
  const azimuthDelta = Math.abs(a.azimuth - b.azimuth)
  const close = (x: number, y: number) => Math.abs(x - y) <= 1e-9 * Math.max(1, Math.abs(x), Math.abs(y))
  return close(a.tilt, b.tilt) && close(Math.min(azimuthDelta, 360 - azimuthDelta), 0)
    && close(a.zoom, b.zoom) && (a.aim === null || b.aim === null ? a.aim === b.aim
      : close(a.aim[0], b.aim[0]) && close(a.aim[1], b.aim[1]))
}

function bounded(value: number, min: number, max: number) {
  if (!Number.isFinite(value) || value < min || value > max) throw new RangeError('Invalid viewer setting')
  return value
}

function checkedAim(aim: CameraPose['aim']): CameraPose['aim'] {
  if (aim === null) return null
  if (!Array.isArray(aim) || aim.length !== 2 || !Number.isFinite(aim[0]) || !Number.isFinite(aim[1])) {
    throw new RangeError('Invalid camera aim')
  }
  return [aim[0], aim[1]]
}

export function createViewer(host: HTMLElement, options: ViewerOptions = {}): SurfaceViewer {
  const uhd = options.captureProfile === 'uhd'
  if (uhd && options.reliefGeometry !== 'texture') throw new RangeError('The UHD profile requires texture relief')
  const maxVertices = bounded(options.maxVertices ?? viewerBudgets.maxVertices, 9, Number.MAX_SAFE_INTEGER)
  const maxTexels = bounded(options.maxTexels ?? (uhd ? uhdSites : viewerBudgets.maxTexels), 1, uhd ? uhdSites : standardSites)
  const maxDisplayPixels = bounded(options.maxDisplayPixels ?? 2_073_600, 1, Number.MAX_SAFE_INTEGER)
  const canvas = document.createElement('canvas')
  canvas.setAttribute('aria-label', 'Native paint surface')
  canvas.style.cssText = 'display:block;width:100%;height:100%;touch-action:none'
  const context = canvas.getContext('webgl2', { antialias: true, alpha: false })
  if (!context) throw new Error('WebGL2 is required for the native surface viewer')
  const renderer = new WebGLRenderer({ canvas, context, antialias: true })
  renderer.outputColorSpace = SRGBColorSpace
  renderer.shadowMap.type = PCFShadowMap
  host.append(canvas)

  const scene = new Scene()
  scene.background = new Color(0x1d1e1d)
  const camera = new PerspectiveCamera(appearanceCatalog.camera.perspective_fov_degrees, 1, 0.00001, 1)
  camera.position.set(0, 1, 1)
  // Keep orbit math Y-up and render with the same canvas-north vector as FFrames.
  const renderCamera = camera.clone()
  renderCamera.up.set(0, 0, -1)
  const controls = new OrbitControls(camera, canvas)
  controls.enablePan = false
  controls.maxPolarAngle = Math.PI * 0.495
  const key = new DirectionalLight(0xffffff)
  const fill = new AmbientLight(0xffffff)
  scene.add(key, fill)
  const lit = new MeshPhysicalMaterial(appearanceCatalog.material)
  const textureRelief = options.reliefGeometry === 'texture' ? installTextureRelief(lit) : undefined
  // Receipt hooks can retain a surface across updates and need stable planes.
  const reuseOwnedPlanes = uhd && import.meta.env?.MODE !== 'receipt'
  const uploads = uhd ? new TextureUploads() : undefined
  let heightMap: DataTexture | undefined
  const shadowDepth = new MeshDepthMaterial()
  const defaultClearcoatRoughness = lit.clearcoatRoughness
  const environments = new Map<string, WebGLRenderTarget>()
  let appearance = appearanceCatalog.profiles[0]
  const unlitMaterial = new MeshBasicMaterial({ toneMapped: false })

  let state: Surface | undefined
  let mesh: Mesh | undefined
  let color: DataTexture | undefined
  let roughness: DataTexture | undefined
  let finish: Finish = 'fresh-oil-v2'
  let customAppearance: CustomViewerAppearance | undefined
  let flat = false
  let unlit = false
  let disposed = false
  let request = 0
  let cameraSettings: CameraPose = defaultCamera
  let fittedDistance = 0
  let cameraRequest = 0
  let lastCamera: CameraState | null = null
  const cameraListeners = new Map<symbol, CameraListener>()
  let light: Required<LightSettings> = {
    azimuth: appearance.browser.direction[0], elevation: appearance.browser.direction[1],
    key: appearance.browser.key, fill: appearance.browser.fill,
  }

  function alive() {
    if (disposed) throw new Error('Surface viewer is disposed')
  }

  function render() {
    alive()
    if (request) cancelAnimationFrame(request)
    request = 0
    renderCamera.position.copy(camera.position)
    renderCamera.near = camera.near
    renderCamera.far = camera.far
    renderCamera.projectionMatrix.copy(camera.projectionMatrix)
    renderCamera.projectionMatrixInverse.copy(camera.projectionMatrixInverse)
    renderCamera.lookAt(controls.target)
    if (uploads && context!.isContextLost()) return
    uploads?.flush(renderer, [heightMap, color, roughness])
    renderer.render(scene, renderCamera)
  }

  function redraw() {
    if (!disposed && !request) request = requestAnimationFrame(render)
  }

  function getCamera(): CameraState | null {
    alive()
    if (!state) return null
    const [x, y, w, h] = state.layout.view
    const pitch = state.layout.pitchUm * 1e-6
    const { target } = controls
    const dx = camera.position.x - target.x
    const dy = camera.position.y - target.y
    const dz = camera.position.z - target.z
    return {
      version: 1,
      tilt: Math.atan2(Math.hypot(dx, dz), dy) / radians,
      azimuth: (Math.atan2(dz, dx) / radians + 360) % 360,
      zoom: fittedDistance / Math.hypot(dx, dy, dz),
      aim: cameraSettings.aim === null ? null : [x + w / 2 + target.x / pitch, y + h / 2 + target.z / pitch],
    }
  }

  function cameraMoved() {
    redraw()
    if (!disposed && state && cameraListeners.size && !cameraRequest) {
      cameraRequest = requestAnimationFrame(() => {
        cameraRequest = 0
        const current = getCamera()
        if (!current || sameCamera(lastCamera, current)) return
        lastCamera = current
        for (const token of [...cameraListeners.keys()]) {
          // Give each listener its own snapshot, including the explicit aim tuple.
          cameraListeners.get(token)?.({ ...current, aim: current.aim && [...current.aim] })
        }
      })
    }
  }

  function onPointerMove(event: PointerEvent) {
    // At the canvas's physical scale small dolly moves can fall below OrbitControls' change threshold.
    if (event.buttons || event.pointerType === 'touch') cameraMoved()
  }

  function placeCamera(pose = cameraSettings) {
    if (!state) return
    const [x, y, w, h] = state.layout.view
    const pitch = state.layout.pitchUm * 1e-6
    const span = Math.hypot(w, h) * pitch
    const verticalFit = h * pitch / 2
    const horizontalFit = w * pitch / (2 * camera.aspect)
    fittedDistance = 1.18 * Math.max(verticalFit, horizontalFit) / Math.tan(camera.fov * radians / 2)
    controls.minDistance = span * 0.025
    controls.maxDistance = Math.max(span, fittedDistance) * 10
    const { tilt, azimuth, zoom, aim } = pose
    const a = azimuth * radians
    const t = tilt * radians
    const distance = Math.min(controls.maxDistance, Math.max(controls.minDistance, fittedDistance / zoom))
    controls.target.set(aim ? (aim[0] - x - w / 2) * pitch : 0, 0, aim ? (aim[1] - y - h / 2) * pitch : 0)
    camera.position.copy(controls.target).addScaledVector(
      new Vector3(Math.cos(a) * Math.sin(t), Math.cos(t), Math.sin(a) * Math.sin(t)), distance,
    )
    camera.near = span * 0.001
    camera.far = controls.maxDistance + span
    camera.updateProjectionMatrix()
    controls.update()
    cameraMoved()
  }

  function resize() {
    if (disposed || (uhd && context!.isContextLost())) return
    const previous = getCamera()
    const w = Math.max(1, host.clientWidth)
    const h = Math.max(1, host.clientHeight)
    const limit = context!.getParameter(context!.MAX_VIEWPORT_DIMS) as Int32Array
    const scale = Math.min(devicePixelRatio, Math.sqrt(maxDisplayPixels / w / h),
      limit[0] / w, limit[1] / h, maxDisplayPixels / w, maxDisplayPixels / h)
    renderer.setSize(Math.max(1, Math.floor(w * scale)), Math.max(1, Math.floor(h * scale)), false)
    if (camera.aspect !== w / h) {
      camera.aspect = w / h
      camera.updateProjectionMatrix()
      if (previous) placeCamera(previous)
    }
    redraw()
  }

  function setLight(settings: LightSettings) {
    alive()
    const next = { ...light, ...settings }
    bounded(next.azimuth, -360, 360)
    bounded(next.elevation, 0, 90)
    bounded(next.key, 0, 20)
    bounded(next.fill, 0, 20)
    light = next
    placeKey()
    key.intensity = light.key
    fill.intensity = light.fill
    redraw()
  }

  function placeKey() {
    key.position.copy(lightDirection(light.azimuth, light.elevation))
    if (!state || !key.castShadow) return
    const span = Math.hypot(state.layout.view[2], state.layout.view[3]) * state.layout.pitchUm * 1e-6
    key.position.multiplyScalar(span * 2)
    const view = key.shadow.camera
    view.left = view.bottom = -span
    view.right = view.top = span
    view.near = span * 0.25
    view.far = span * 4
    view.updateProjectionMatrix()
    key.shadow.normalBias = state.layout.pitchUm * 0.35e-6
  }

  function applyDisplay() {
    if (mesh) {
      mesh.material = unlit || appearance.unlit ? unlitMaterial : lit
      mesh.castShadow = mesh.receiveShadow = key.castShadow
    }
  }

  function applyFinish() {
    const fresh = finish !== 'profile'
    const unregisteredRoughness = Math.min(1, freshOil.unregistered_roughness * roughnessScale())
    lit.roughnessMap = fresh ? roughness ?? null : null
    lit.roughness = fresh ? (roughness ? 1 : unregisteredRoughness) : appearanceCatalog.material.roughness
    lit.clearcoat = fresh ? 0 : appearanceCatalog.material.clearcoat
    lit.needsUpdate = true
  }

  function roughnessScale() {
    return finish === 'soft-oil-v1' ? customAppearance?.roughnessScale ?? softOil.roughnessScale : 1
  }

  function environmentTexture(environment: string) {
    if (uhd && context!.isContextLost()) return null
    if (!environments.has(environment)) {
      const recipe = appearanceCatalog.environments[environment as keyof typeof appearanceCatalog.environments]
      const panorama = studioEnvironment(recipe)
      const generator = new PMREMGenerator(renderer)
      try {
        environments.set(environment, generator.fromEquirectangular(panorama))
      } finally {
        panorama.dispose()
        generator.dispose()
      }
    }
    return environments.get(environment)!.texture
  }

  function configureAppearance(id: string, material: Finish, custom?: CustomViewerAppearance) {
    alive()
    const selected = appearanceCatalog.profiles.find(p => p.id === id)
    if (!selected) throw new RangeError(`Unknown appearance profile: ${id}`)
    if (material !== 'profile' && material !== 'fresh-oil-v1' && material !== 'fresh-oil-v2' && material !== 'soft-oil-v1') throw new RangeError('Unknown surface finish')
    const { browser: settings, environment } = selected
    appearance = selected
    const previousFinish = finish
    const previousRelief = finish === 'soft-oil-v1' ? customAppearance?.reliefFraction ?? softOil.reliefFraction : 1
    const previousRoughness = roughnessScale()
    finish = material
    customAppearance = custom
    const soft = finish === 'soft-oil-v1'
    const castsShadow = !textureRelief && !soft && settings.shadow > 0
    const relief = soft ? custom?.reliefFraction ?? softOil.reliefFraction : 1
    const reliefChanged = previousRelief !== relief
    if (state?.ground && mesh && color) {
      const rect = [0, 0, state.layout.capture[2], state.layout.capture[3]] as const
      if (previousFinish !== finish || reliefChanged) {
        // The previous shadow pass can leave Three's geometry upload cached for the next draw.
        if (heightMap) {
          writeReliefTexture(heightMap, state, rect, finish, relief)
        } else if (key.castShadow && !castsShadow) {
          const previousGeometry = mesh.geometry
          mesh.geometry = createGeometry(state, flat, finish, relief)
          previousGeometry.dispose()
        } else {
          refreshRelief(mesh.geometry, state, flat, rect, finish, relief)
        }
      }
      if (reliefChanged || previousRoughness !== roughnessScale()) uploadFields(color, roughness, state, rect)
    }
    applyFinish()
    lit.clearcoatRoughness = selected.clearcoat_roughness ?? defaultClearcoatRoughness
    scene.environment = environment ? environmentTexture(environment) : null
    scene.environmentIntensity = soft ? custom?.environmentStrength ?? softOil.environmentStrength : selected.environment_strength
    lit.specularIntensity = soft ? custom?.specularIntensity ?? softOil.specularIntensity : 1
    renderer.toneMapping = settings.tone_mapping === 'linear' ? LinearToneMapping : NoToneMapping
    renderer.toneMappingExposure = settings.exposure
    key.castShadow = castsShadow
    key.shadow.intensity = settings.shadow
    key.shadow.mapSize.set(512, 512)
    key.shadow.bias = -0.0001
    renderer.shadowMap.enabled = key.castShadow
    applyDisplay()
    const nextLight = soft ? custom ?? softOil.light : {
      azimuth: settings.direction[0], elevation: settings.direction[1],
      key: settings.key, fill: settings.fill,
    }
    setLight({ azimuth: nextLight.azimuth, elevation: nextLight.elevation, key: nextLight.key, fill: nextLight.fill })
  }

  function setAppearance(id: string, material: Finish = 'profile') {
    configureAppearance(id, material)
  }

  function uploadFields(texture: DataTexture, oil: DataTexture | undefined, next: Surface, [x, y, w, h]: readonly number[], upload = true) {
    const rgba = texture.image.data as Uint8Array
    const map = oil?.image.data as Uint8Array | undefined
    const stride = next.layout.capture[2]
    const scale = roughnessScale()
    const relief = customAppearance?.reliefFraction
    for (let j = y; j < y + h; j++) {
      for (let i = x; i < x + w; i++) {
        const p = j * stride + i
        rgba[p * 4] = next.rgb[p * 3]
        rgba[p * 4 + 1] = next.rgb[p * 3 + 1]
        rgba[p * 4 + 2] = next.rgb[p * 3 + 2]
        rgba[p * 4 + 3] = 255
        if (map && next.ground) {
          const thickness = displayOilThickness(next.heights[p], next.ground[p], finish, relief)
          map[p * 4 + 1] = Math.min(255, Math.round(scale * oilRoughnessByte(thickness)))
        }
      }
    }
    if (upload) {
      texture.needsUpdate = true
      if (oil) oil.needsUpdate = true
    }
  }

  function nativeTexture(w: number, h: number) {
    const texture = new DataTexture(new Uint8Array(w * h * 4), w, h)
    texture.magFilter = LinearFilter
    texture.minFilter = LinearMipmapLinearFilter
    texture.generateMipmaps = true
    uploads?.watch(texture)
    return texture
  }

  function accept(input: BinaryFrame, snapshotOnly: boolean, replaceEpoch = false): DisplayedStamp {
    alive()
    const frame = decodeFrame(input, { maxSites: maxTexels, maxTextureSize: renderer.capabilities.maxTextureSize })
    const full = frame.base === undefined
    if (snapshotOnly && !full) throw new Error('Expected a full snapshot')
    const next = reconstructSurface(state, frame, replaceEpoch, reuseOwnedPlanes)
    const displayed = { ...next.stamp, epoch: next.layout.source[3] }
    if (next === state) return displayed
    if (full) {
      const { view, capture, pitchUm } = frame.layout
      const [, , cw, ch] = capture
      if (cw > renderer.capabilities.maxTextureSize || ch > renderer.capabilities.maxTextureSize
        || cw * ch > maxTexels || (!textureRelief && (view[2] + 2) * (view[3] + 2) > maxVertices)) {
        throw new Error('Surface exceeds the viewer geometry or texture budget')
      }
      // Extreme wire pitches cannot be projected reliably as metres in WebGL.
      bounded(pitchUm, 0.000001, 1_000_000_000)
      const geometry = textureRelief ? reliefQuad(next) : createGeometry(next, flat, finish, customAppearance?.reliefFraction)
      uploads?.clear()
      const previousHeight = heightMap
      if (textureRelief) {
        heightMap = heightTexture(cw, ch)
        uploads?.watch(heightMap)
        writeReliefTexture(heightMap, next, [0, 0, cw, ch], finish, customAppearance?.reliefFraction)
        textureRelief.texture.value = heightMap
        textureRelief.pitch.value = pitchUm
      }
      const texture = nativeTexture(cw, ch)
      texture.colorSpace = SRGBColorSpace
      const oil = next.ground ? nativeTexture(cw, ch) : undefined
      uploadFields(texture, oil, next, [0, 0, cw, ch])
      const replacement = new Mesh(geometry, unlit ? unlitMaterial : lit)
      replacement.customDepthMaterial = shadowDepth
      replacement.frustumCulled = false
      const previous = mesh
      const previousColor = color
      const previousRoughness = roughness
      if (previous) scene.remove(previous)
      color = texture
      roughness = oil
      applyFinish()
      lit.map = unlitMaterial.map = color
      lit.needsUpdate = unlitMaterial.needsUpdate = true
      mesh = replacement
      scene.add(mesh)
      applyDisplay()
      previous?.geometry.dispose()
      previousColor?.dispose()
      previousRoughness?.dispose()
      previousHeight?.dispose()
    } else {
      for (const { rect } of frame.blocks) {
        uploads?.include(rect)
        uploadFields(color!, roughness, next, rect, !uploads)
        if (heightMap) writeReliefTexture(heightMap, next, rect, finish, customAppearance?.reliefFraction, !uploads)
        else if (!flat) refreshRelief(mesh!.geometry, next, false, rect, finish, customAppearance?.reliefFraction)
      }
    }
    const resetCamera = !state || state.layout.source[3] !== next.layout.source[3]
    if (resetCamera && state) cameraSettings = defaultCamera
    state = next
    if (import.meta.env?.MODE === 'receipt') {
      const testPage = globalThis as typeof globalThis & { __bristleReceipt?: (surface: Surface, full: boolean) => void }
      testPage.__bristleReceipt?.(state, full)
    }
    if (resetCamera) placeCamera()
    if (full) placeKey()
    if (frame.blocks.length) redraw()
    return displayed
  }

  // Remove Three's per-resource disposal listeners while they still belong to
  // this context. The CPU descriptors are reusable when WebGL comes back.
  function releaseResources() {
    mesh?.geometry.dispose()
    color?.dispose()
    roughness?.dispose()
    heightMap?.dispose()
    lit.dispose()
    shadowDepth.dispose()
    unlitMaterial.dispose()
    for (const target of environments.values()) target.dispose()
    environments.clear()
  }

  function restoreTextures() {
    uploads!.contextRestored()
    // Paint textures can be recreated from CPU images. The studio lighting
    // lives in a render target and must be generated again after context loss.
    scene.environment = appearance.environment ? environmentTexture(appearance.environment) : null
    resize()
  }

  if (uploads) {
    canvas.addEventListener('webglcontextlost', releaseResources)
    canvas.addEventListener('webglcontextrestored', restoreTextures)
  }
  const observer = new ResizeObserver(resize)
  observer.observe(host)
  controls.addEventListener('change', cameraMoved)
  canvas.addEventListener('pointermove', onPointerMove)
  canvas.addEventListener('wheel', cameraMoved, { passive: true })
  resize()
  setAppearance(freshOil.studio, 'fresh-oil-v2')
  return {
    loadSnapshot: (frame, settings) => accept(frame, true, settings?.replaceEpoch),
    applyUpdate: (frame, settings) => accept(frame, false, settings?.replaceEpoch),
    setCamera(settings) {
      alive()
      const { tilt, azimuth, zoom, aim } = settings
      cameraSettings = {
        tilt: 'tilt' in settings ? Math.max(0.01, bounded(tilt!, 0, 88)) : cameraSettings.tilt,
        azimuth: 'azimuth' in settings ? bounded(azimuth!, -360, 360) : cameraSettings.azimuth,
        zoom: 'zoom' in settings ? bounded(zoom!, 0.1, 20) : cameraSettings.zoom,
        aim: 'aim' in settings ? checkedAim(aim ?? null) : cameraSettings.aim,
      }
      placeCamera()
    },
    getCamera,
    restoreCamera(saved) {
      alive()
      if (saved?.version !== 1 || !Number.isFinite(saved.zoom) || saved.zoom <= 0) {
        throw new RangeError('Invalid saved camera')
      }
      cameraSettings = {
        tilt: bounded(saved.tilt, 0, 90),
        azimuth: bounded(saved.azimuth, 0, 360),
        zoom: saved.zoom,
        aim: checkedAim(saved.aim),
      }
      placeCamera()
    },
    onCameraChange(listener) {
      alive()
      if (!cameraListeners.size) lastCamera = getCamera()
      const token = Symbol()
      cameraListeners.set(token, listener)
      return () => { cameraListeners.delete(token) }
    },
    setLight,
    setAppearance,
    setSessionAppearance(appearance) {
      const look = parseViewerAppearance(appearance)
      configureAppearance(freshOil.studio, 'soft-oil-v1', look.preset === 'custom' ? look : undefined)
    },
    setDiagnostics(settings) {
      alive()
      if (settings.flat !== undefined && settings.flat !== flat) {
        flat = settings.flat
        if (textureRelief) textureRelief.relief.value = !flat
        else if (state && mesh) refreshRelief(mesh.geometry, state, flat,
          [0, 0, state.layout.capture[2], state.layout.capture[3]], finish, customAppearance?.reliefFraction)
      }
      if (settings.unlit !== undefined) unlit = settings.unlit
      applyDisplay()
      redraw()
    },
    render,
    metrics() {
      return {
        ...renderer.info.memory, triangles: renderer.info.render.triangles, programs: renderer.info.programs?.length ?? 0,
        width: canvas.width, height: canvas.height,
        eye: camera.position.toArray(), target: controls.target.toArray(),
      }
    },
    dispose() {
      if (disposed) return
      disposed = true
      cancelAnimationFrame(request)
      cancelAnimationFrame(cameraRequest)
      cameraListeners.clear()
      observer.disconnect()
      canvas.removeEventListener('webglcontextlost', releaseResources)
      canvas.removeEventListener('webglcontextrestored', restoreTextures)
      controls.removeEventListener('change', cameraMoved)
      canvas.removeEventListener('pointermove', onPointerMove)
      canvas.removeEventListener('wheel', cameraMoved)
      controls.dispose()
      scene.clear()
      releaseResources()
      lit.map = unlitMaterial.map = null
      key.shadow.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
      canvas.remove()
      state = mesh = color = roughness = undefined
    },
  }
}
