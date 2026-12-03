import { appearanceCatalog, createViewer } from './index'
import { connectLiveSurface } from './live-client'
import { freshOil, softOil } from './appearance'

const field = <T extends HTMLElement>(id: string) => document.getElementById(id) as T
const status = field<HTMLOutputElement>('status')
const query = new URLSearchParams(location.search)

function start() {
  const viewer = createViewer(field('surface'))

  const appearance = field<HTMLSelectElement>('appearance')
  const light = field<HTMLInputElement>('light')
  const flat = field<HTMLInputElement>('flat')
  const unlit = field<HTMLInputElement>('unlit')
  const overview = field<HTMLButtonElement>('overview')
  const closeup = field<HTMLButtonElement>('closeup')
  const displayControls = [overview, closeup, appearance, light, flat, unlit]

  function configure() {
    viewer.setLight({ azimuth: light.valueAsNumber })
    viewer.setDiagnostics({ flat: flat.checked, unlit: unlit.checked })
  }

  overview.onclick = () => viewer.setCamera({ tilt: 14, azimuth: 90, zoom: 1, aim: undefined })
  closeup.onclick = () => viewer.setCamera({ tilt: 72, azimuth: 90, zoom: 2.6, aim: undefined })
  function chooseAppearance() {
    const choice = appearance.value
    const studioOil = choice === 'fresh-oil-v1' || choice === 'fresh-oil-v2' || choice === 'soft-oil-v1'
    const id = studioOil ? freshOil.studio : choice
    const profile = appearanceCatalog.profiles.find(p => p.id === id)!
    const finish = studioOil ? choice : choice === 'raking-v1' ? 'fresh-oil-v2' : 'profile'
    viewer.setAppearance(profile.id, finish)
    const azimuth = choice === 'soft-oil-v1' ? softOil.light.azimuth : profile.browser.direction[0]
    light.value = String((azimuth + 360) % 360)
    configure()
  }
  appearance.onchange = chooseAppearance
  light.oninput = flat.onchange = unlit.onchange = configure
  configure()

  const stopLive = connectLiveSurface({
    apply(bytes) {
      const started = performance.now()
      const stamp = viewer.applyUpdate(bytes, { replaceEpoch: true })
      if (query.has('metrics')) console.info('live-surface apply', JSON.stringify({
        revision: stamp.revision, bytes: bytes.byteLength, ms: performance.now() - started, resources: viewer.metrics(),
      }))
      return stamp
    },
    status({ state, displayed, error }) {
      const label = state[0].toUpperCase() + state.slice(1)
      const stamp = displayed ? ` · revision ${displayed.revision} · sequence ${displayed.sequence}` : ''
      const text = label + stamp + (error ? ` · ${error}` : '')
      if (status.value !== text) status.value = text
      for (const control of displayControls) control.disabled = !displayed || state === 'closed'
    },
  })

  return () => {
    stopLive()
    viewer.dispose()
  }
}

let stop: (() => void) | undefined
function open() {
  try {
    stop = start()
  } catch (error) {
    status.value = String(error)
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
