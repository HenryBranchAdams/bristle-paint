import { createViewer, defaultCamera, parseViewerAppearance, type CustomViewerAppearance, type ViewerAppearance } from './index'
import { connectLiveSurface } from './live-client'
import { softOil } from './appearance'

const field = <T extends HTMLElement>(id: string) => document.getElementById(id) as T
const status = field<HTMLOutputElement>('status')
const stateLabel = field('state')
const revisionLabel = field('revision')
const query = new URLSearchParams(location.search)

function start() {
  const uhd = query.get('profile') === 'uhd'
  const viewer = createViewer(field('surface'), {
    captureProfile: uhd ? 'uhd' : 'standard',
    reliefGeometry: uhd || query.get('relief') === 'texture' ? 'texture' : 'displaced',
  })

  const appearance = field<HTMLSelectElement>('appearance')
  const light = field<HTMLInputElement>('light')
  const flat = field<HTMLInputElement>('flat')
  const unlit = field<HTMLInputElement>('unlit')
  const overview = field<HTMLButtonElement>('overview')
  const closeup = field<HTMLButtonElement>('closeup')
  const controls = field<HTMLButtonElement>('controls')
  const lighting = field('lighting')
  const presets = field('presets')
  const soft: ViewerAppearance = { preset: 'soft-light' }
  let custom: CustomViewerAppearance | undefined
  const customOption = document.createElement('option')
  customOption.value = 'custom'

  function configureDiagnostics() {
    viewer.setDiagnostics({ flat: flat.checked, unlit: unlit.checked })
  }

  overview.onclick = () => viewer.restoreCamera(defaultCamera)
  closeup.onclick = () => viewer.setCamera({ tilt: 72, azimuth: 90, zoom: 2.6, aim: undefined })
  function applyLook(look: ViewerAppearance) {
    viewer.setSessionAppearance(look)
    light.value = String(look.preset === 'custom' ? look.azimuth : softOil.light.azimuth)
  }
  appearance.onchange = () => applyLook(appearance.value === 'custom' && custom ? custom : soft)
  light.oninput = () => viewer.setLight({ azimuth: light.valueAsNumber })
  flat.onchange = unlit.onchange = configureDiagnostics
  applyLook(soft)
  configureDiagnostics()

  const stopLive = connectLiveSurface({
    captureProfile: uhd ? 'uhd' : 'standard',
    appearance(header) {
      const look = header === null ? soft : parseViewerAppearance(JSON.parse(header))
      applyLook(look)
      if (look.preset === 'custom') {
        custom = look
        customOption.textContent = look.name
        if (!customOption.parentElement) appearance.append(customOption)
      } else {
        custom = undefined
        customOption.remove()
      }
      presets.hidden = !custom
      appearance.value = look.preset
    },
    apply(bytes) {
      const started = performance.now()
      const stamp = viewer.applyUpdate(bytes, { replaceEpoch: true })
      if (query.has('metrics')) console.info('live-surface apply', JSON.stringify({
        revision: stamp.revision, bytes: bytes.byteLength, ms: performance.now() - started, resources: viewer.metrics(),
      }))
      return stamp
    },
    status({ state, displayed, error }) {
      const label = error || state[0].toUpperCase() + state.slice(1)
      const revision = displayed ? ` · revision ${displayed.revision}` : ''
      status.dataset.state = state
      status.title = displayed ? `${label}${revision} · sequence ${displayed.sequence}` : label
      if (stateLabel.textContent !== label) stateLabel.textContent = label
      if (revisionLabel.textContent !== revision) revisionLabel.textContent = revision
      const disabled = !displayed || state === 'closed'
      for (const control of [overview, closeup, controls]) control.disabled = disabled
      if (disabled && lighting.matches(':popover-open')) lighting.hidePopover()
    },
  })

  return () => {
    stopLive()
    customOption.remove()
    viewer.dispose()
  }
}

let stop: (() => void) | undefined
function open() {
  try {
    stop = start()
  } catch (error) {
    stateLabel.textContent = String(error)
    revisionLabel.textContent = ''
  }
}
function close() {
  stop?.()
  stop = undefined
}
function reopen(event: PageTransitionEvent) {
  if (event.persisted) open()
}
window.addEventListener('pagehide', close)
window.addEventListener('pageshow', reopen)
if (import.meta.hot) import.meta.hot.dispose(() => {
  close()
  window.removeEventListener('pagehide', close)
  window.removeEventListener('pageshow', reopen)
})
open()
