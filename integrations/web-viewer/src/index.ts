import {
  AmbientLight, Color, DataTexture, DirectionalLight, LinearFilter, LinearMipmapLinearFilter,
  LinearToneMapping, Mesh, MeshBasicMaterial, MeshPhysicalMaterial, NoToneMapping,
  PCFShadowMap, PerspectiveCamera, Scene, SRGBColorSpace,
  Vector3, WebGLRenderer,
} from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { appearanceCatalog, lightDirection, studioEnvironment } from './appearance'
import { createGeometry, refreshRelief } from './mesh'
import { decodeFrame, reconstruct } from './surface'
import type { BinaryFrame, Stamp, Surface } from './surface'

export { appearanceCatalog } from './appearance'
export { ResyncRequired } from './surface'
export type { BinaryFrame, Stamp } from './surface'

export type CameraSettings = {
  tilt?: number
  azimuth?: number
  zoom?: number
  /** Aim in native pixel coordinates measured from the canvas edges. */
  aim?: readonly [number, number]
}
export type LightSettings = { azimuth?: number; elevation?: number; key?: number; fill?: number }
export type ViewerOptions = { maxVertices?: number; maxTexels?: number; maxDisplayPixels?: number }
type Vec3 = readonly [number, number, number]
export type DisplayedStamp = Stamp & Readonly<{ epoch: string }>
type FrameOptions = { replaceEpoch?: boolean }

export interface SurfaceViewer {
  loadSnapshot(frame: BinaryFrame, options?: FrameOptions): DisplayedStamp
  applyUpdate(frame: BinaryFrame, options?: FrameOptions): DisplayedStamp
  setCamera(settings: CameraSettings): void
  setLight(settings: LightSettings): void
  setAppearance(id: string): void
  setDiagnostics(settings: { flat?: boolean; unlit?: boolean }): void
  render(): void
  metrics(): {
    triangles: number; geometries: number; textures: number; programs: number
    width: number; height: number; eye: Vec3; target: Vec3
  }
  dispose(): void
}

const radians = Math.PI / 180

function bounded(value: number, min: number, max: number) {
  if (!Number.isFinite(value) || value < min || value > max) throw new RangeError('Invalid viewer setting')
  return value
}

export function createViewer(host: HTMLElement, options: ViewerOptions = {}): SurfaceViewer {
  const maxVertices = bounded(options.maxVertices ?? 600_000, 9, Number.MAX_SAFE_INTEGER)
  const maxTexels = bounded(options.maxTexels ?? 1_048_576, 1, Number.MAX_SAFE_INTEGER)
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
  scene.background = new Color(0x222528)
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
  const defaultClearcoatRoughness = lit.clearcoatRoughness
  const environments = new Map<string, DataTexture>()
  let appearance = appearanceCatalog.profiles[0]
  const unlitMaterial = new MeshBasicMaterial({ toneMapped: false })

  let state: Surface | undefined
  let mesh: Mesh | undefined
  let color: DataTexture | undefined
  let flat = false
  let unlit = false
  let disposed = false
  let request = 0
  let cameraSettings: Required<Omit<CameraSettings, 'aim'>> & Pick<CameraSettings, 'aim'> = {
    tilt: 14, azimuth: 90, zoom: 1,
  }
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
    renderer.render(scene, renderCamera)
  }

  function redraw() {
    if (!disposed && !request) request = requestAnimationFrame(render)
  }

  function placeCamera() {
    if (!state) return
    const [x, y, w, h] = state.layout.view
    const pitch = state.layout.pitchUm * 1e-6
    const span = Math.hypot(w, h) * pitch
    const verticalFit = h * pitch / 2
    const horizontalFit = w * pitch / (2 * camera.aspect)
    const distance = 1.18 * Math.max(verticalFit, horizontalFit) / Math.tan(camera.fov * radians / 2)
    const { tilt, azimuth, zoom, aim } = cameraSettings
    const a = azimuth * radians
    const t = Math.max(0.01, tilt) * radians
    controls.target.set(aim ? (aim[0] - x - w / 2) * pitch : 0, 0, aim ? (aim[1] - y - h / 2) * pitch : 0)
    camera.position.copy(controls.target).addScaledVector(
      new Vector3(Math.cos(a) * Math.sin(t), Math.cos(t), Math.sin(a) * Math.sin(t)), distance / zoom,
    )
    controls.minDistance = span * 0.025
    controls.maxDistance = Math.max(span, distance) * 10
    camera.near = span * 0.001
    camera.far = controls.maxDistance + span
    camera.updateProjectionMatrix()
    controls.update()
  }

  function resize() {
    const w = Math.max(1, host.clientWidth)
    const h = Math.max(1, host.clientHeight)
    const limit = context!.getParameter(context!.MAX_VIEWPORT_DIMS) as Int32Array
    const scale = Math.min(devicePixelRatio, Math.sqrt(maxDisplayPixels / w / h),
      limit[0] / w, limit[1] / h, maxDisplayPixels / w, maxDisplayPixels / h)
    renderer.setSize(Math.max(1, Math.floor(w * scale)), Math.max(1, Math.floor(h * scale)), false)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    placeCamera()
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

  function setAppearance(id: string) {
    alive()
    const selected = appearanceCatalog.profiles.find(p => p.id === id)
    if (!selected) throw new RangeError(`Unknown appearance profile: ${id}`)
    const { browser: settings, environment } = selected
    if (environment && !environments.has(environment)) {
      const recipe = appearanceCatalog.environments[environment as keyof typeof appearanceCatalog.environments]
      environments.set(environment, studioEnvironment(recipe))
    }
    appearance = selected
    lit.clearcoatRoughness = selected.clearcoat_roughness ?? defaultClearcoatRoughness
    scene.environment = environment ? environments.get(environment)! : null
    scene.environmentIntensity = selected.environment_strength
    renderer.toneMapping = settings.tone_mapping === 'linear' ? LinearToneMapping : NoToneMapping
    renderer.toneMappingExposure = settings.exposure
    key.castShadow = settings.shadow > 0
    key.shadow.intensity = settings.shadow
    key.shadow.mapSize.set(512, 512)
    key.shadow.bias = -0.0001
    renderer.shadowMap.enabled = key.castShadow
    applyDisplay()
    setLight({
      azimuth: settings.direction[0], elevation: settings.direction[1],
      key: settings.key, fill: settings.fill,
    })
  }

  function uploadColor(texture: DataTexture, next: Surface, [x, y, w, h]: readonly number[]) {
    const rgba = texture.image.data as Uint8Array
    const stride = next.layout.capture[2]
    for (let j = y; j < y + h; j++) {
      for (let i = x; i < x + w; i++) {
        const p = j * stride + i
        rgba[p * 4] = next.rgb[p * 3]
        rgba[p * 4 + 1] = next.rgb[p * 3 + 1]
        rgba[p * 4 + 2] = next.rgb[p * 3 + 2]
        rgba[p * 4 + 3] = 255
      }
    }
    texture.needsUpdate = true
  }

  function accept(input: BinaryFrame, snapshotOnly: boolean, replaceEpoch = false): DisplayedStamp {
    alive()
    const frame = decodeFrame(input)
    const full = frame.base === undefined
    if (snapshotOnly && !full) throw new Error('Expected a full snapshot')
    const next = reconstruct(state, frame, replaceEpoch)
    const displayed = { ...next.stamp, epoch: next.layout.source[3] }
    if (next === state) return displayed
    if (full) {
      const { view, capture, pitchUm } = frame.layout
      const [, , cw, ch] = capture
      if (cw > renderer.capabilities.maxTextureSize || ch > renderer.capabilities.maxTextureSize
        || cw * ch > maxTexels || (view[2] + 2) * (view[3] + 2) > maxVertices) {
        throw new Error('Surface exceeds the viewer geometry or texture budget')
      }
      // Extreme wire pitches cannot be projected reliably as metres in WebGL.
      bounded(pitchUm, 0.000001, 1_000_000_000)
      const geometry = createGeometry(next, flat)
      const texture = new DataTexture(new Uint8Array(cw * ch * 4), cw, ch)
      texture.colorSpace = SRGBColorSpace
      texture.magFilter = LinearFilter
      texture.minFilter = LinearMipmapLinearFilter
      texture.generateMipmaps = true
      uploadColor(texture, next, [0, 0, cw, ch])
      const replacement = new Mesh(geometry, unlit ? unlitMaterial : lit)
      replacement.frustumCulled = false
      const previous = mesh
      const previousColor = color
      if (previous) scene.remove(previous)
      color = texture
      lit.map = unlitMaterial.map = color
      lit.needsUpdate = unlitMaterial.needsUpdate = true
      mesh = replacement
      scene.add(mesh)
      applyDisplay()
      previous?.geometry.dispose()
      previousColor?.dispose()
    } else {
      for (const { rect } of frame.blocks) {
        uploadColor(color!, next, rect)
        if (!flat) refreshRelief(mesh!.geometry, next, false, rect)
      }
    }
    const resetCamera = !state || state.layout.source[3] !== next.layout.source[3]
    if (resetCamera && state) cameraSettings = { tilt: 14, azimuth: 90, zoom: 1 }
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

  const observer = new ResizeObserver(resize)
  observer.observe(host)
  controls.addEventListener('change', redraw)
  resize()
  setLight(light)
  return {
    loadSnapshot: (frame, settings) => accept(frame, true, settings?.replaceEpoch),
    applyUpdate: (frame, settings) => accept(frame, false, settings?.replaceEpoch),
    setCamera(settings) {
      alive()
      const next = { ...cameraSettings, ...settings }
      bounded(next.tilt, 0, 88)
      bounded(next.azimuth, -360, 360)
      bounded(next.zoom, 0.1, 20)
      if (next.aim && !next.aim.every(Number.isFinite)) throw new RangeError('Invalid camera aim')
      cameraSettings = { ...next, aim: next.aim && [...next.aim] }
      placeCamera()
      redraw()
    },
    setLight,
    setAppearance,
    setDiagnostics(settings) {
      alive()
      if (settings.flat !== undefined && settings.flat !== flat) {
        flat = settings.flat
        if (state && mesh) refreshRelief(mesh.geometry, state, flat, [0, 0, state.layout.capture[2], state.layout.capture[3]])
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
      observer.disconnect()
      controls.dispose()
      scene.clear()
      mesh?.geometry.dispose()
      color?.dispose()
      lit.dispose()
      unlitMaterial.dispose()
      lit.map = unlitMaterial.map = null
      for (const texture of environments.values()) texture.dispose()
      environments.clear()
      key.shadow.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
      canvas.remove()
      state = mesh = color = undefined
    },
  }
}
