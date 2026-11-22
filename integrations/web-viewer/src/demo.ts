import { createViewer } from './index'
import ground from '../fixtures/ground.brsl?url&no-inline'
import load from '../fixtures/load.brsl?url&no-inline'
import brush from '../fixtures/brush.brsl?url&no-inline'
import knife from '../fixtures/knife.brsl?url&no-inline'
import pad from '../fixtures/pad.brsl?url&no-inline'

const field = <T extends HTMLElement>(id: string) => document.getElementById(id) as T
const status = field<HTMLOutputElement>('status')
const sample = field<HTMLSelectElement>('sample')

async function start() {
  const frames = await Promise.all([ground, load, brush, knife, pad].map(async url => {
    const response = await fetch(url)
    if (!response.ok) throw new Error(`Could not load fixture (${response.status})`)
    return response.arrayBuffer()
  }))
  const viewer = createViewer(field('surface'))
  let shown = -1
  // Rewind selects a different playback epoch locally. Recreate the fixture viewer to
  // start the same recorded sequence again without accepting stale transport frames.
  let current = viewer
  function show(target: number) {
    if (target < shown) {
      current.dispose()
      current = createViewer(field('surface'))
      configure()
      shown = -1
    }
    while (shown < target) {
      const next = shown + 1
      const stamp = next === 0 ? current.loadSnapshot(frames[next]) : current.applyUpdate(frames[next])
      status.value = `Revision ${stamp.revision} · ${stamp.nativeMs} ms native time`
      shown = next
    }
  }

  const light = field<HTMLInputElement>('light')
  const flat = field<HTMLInputElement>('flat')
  const unlit = field<HTMLInputElement>('unlit')
  const overview = field<HTMLButtonElement>('overview')
  const closeup = field<HTMLButtonElement>('closeup')
  function configure() {
    current.setLight({ azimuth: light.valueAsNumber })
    current.setDiagnostics({ flat: flat.checked, unlit: unlit.checked })
  }
  show(Number(sample.value))
  configure()
  sample.onchange = () => show(Number(sample.value))
  overview.onclick = () => current.setCamera({ tilt: 14, azimuth: 90, zoom: 1, aim: undefined })
  closeup.onclick = () => current.setCamera({ tilt: 72, azimuth: 90, zoom: 2.6, aim: [74, 60] })
  light.oninput = flat.onchange = unlit.onchange = configure
  for (const control of [sample, overview, closeup, light, flat, unlit]) control.disabled = false
  if (import.meta.hot) import.meta.hot.dispose(() => current.dispose())
}

start().catch(error => { status.value = String(error) })
