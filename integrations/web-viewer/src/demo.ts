import { appearanceCatalog, createViewer } from './index'
import { connectLiveSurface } from './live-client'
import { freshOil } from './appearance'
import ground from '../fixtures/ground-prepared.brsl?url&no-inline'
import load from '../fixtures/load.brsl?url&no-inline'
import brush from '../fixtures/brush.brsl?url&no-inline'
import knife from '../fixtures/knife.brsl?url&no-inline'
import pad from '../fixtures/pad.brsl?url&no-inline'

const field = <T extends HTMLElement>(id: string) => document.getElementById(id) as T
const status = field<HTMLOutputElement>('status')
const sample = field<HTMLSelectElement>('sample')
const query = new URLSearchParams(location.search)
const live = query.get('live') === '1'

async function start() {
  const frames = live ? [] : await Promise.all([ground, load, brush, knife, pad].map(async url => {
    const response = await fetch(url)
    if (!response.ok) throw new Error(`Could not load fixture (${response.status})`)
    return response.arrayBuffer()
  }))
  let viewer = createViewer(field('surface'))
  let shown = -1

  const appearance = field<HTMLSelectElement>('appearance')
  const light = field<HTMLInputElement>('light')
  const flat = field<HTMLInputElement>('flat')
  const unlit = field<HTMLInputElement>('unlit')
  const overview = field<HTMLButtonElement>('overview')
  const closeup = field<HTMLButtonElement>('closeup')
  const displayControls = [overview, closeup, appearance, light, flat, unlit]
  field('sample-control').hidden = live

  function configure() {
    viewer.setLight({ azimuth: light.valueAsNumber })
    viewer.setDiagnostics({ flat: flat.checked, unlit: unlit.checked })
  }

  function show(target: number) {
    if (target < shown) {
      viewer.dispose()
      viewer = createViewer(field('surface'))
      chooseAppearance()
      configure()
      shown = -1
    }
    while (shown < target) {
      const next = shown + 1
      const stamp = viewer.applyUpdate(frames[next])
      status.value = `Revision ${stamp.revision} · ${stamp.nativeMs} ms native time`
      shown = next
    }
  }

  overview.onclick = () => viewer.setCamera({ tilt: 14, azimuth: 90, zoom: 1, aim: undefined })
  closeup.onclick = () => viewer.setCamera({ tilt: 72, azimuth: 90, zoom: 2.6, aim: live ? undefined : [74, 60] })
  function chooseAppearance() {
    const choice = appearance.value
    const studioOil = choice === 'fresh-oil-v1' || choice === 'fresh-oil-v2'
    const id = studioOil ? freshOil.studio : choice
    const profile = appearanceCatalog.profiles.find(p => p.id === id)!
    const finish = studioOil ? choice : choice === 'raking-v1' ? 'fresh-oil-v2' : 'profile'
    viewer.setAppearance(profile.id, finish)
    light.value = String((profile.browser.direction[0] + 360) % 360)
    configure()
  }
  appearance.onchange = chooseAppearance
  light.oninput = flat.onchange = unlit.onchange = configure
  configure()

  let stopLive: (() => void) | undefined
  if (live) {
    stopLive = connectLiveSurface({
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
  } else {
    show(Number(sample.value))
    sample.onchange = () => show(Number(sample.value))
    for (const control of [sample, ...displayControls]) control.disabled = false
  }

  return () => {
    stopLive?.()
    viewer.dispose()
  }
}

let generation = 0
let stop: (() => void) | undefined
function open() {
  const current = ++generation
  start().then(dispose => {
    if (current === generation) stop = dispose
    else dispose()
  }).catch(error => {
    if (current === generation) status.value = String(error)
  })
}
function close() {
  generation++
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
