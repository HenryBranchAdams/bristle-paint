// Render through the selected checkout and its own locked viewer dependencies.
import { createHash } from 'node:crypto'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import { readFile, writeFile } from 'node:fs/promises'
import { join } from 'node:path'

const [root, jobfile] = process.argv.slice(2)
const jobs = JSON.parse(await readFile(jobfile))
const profiles = jobs.some(job => job.appearance !== undefined)
const require = createRequire(join(root, 'package.json'))
const { createServer } = await import(pathToFileURL(require.resolve('vite')))
const { chromium } = require('playwright-core')
const server = await createServer({
  root, mode: profiles ? 'receipt' : 'development', logLevel: 'error', server: { host: '127.0.0.1', port: 0 },
  plugins: [{ name: 'visual-review-page', configureServer(server) {
    server.middlewares.use('/review.html', (_, res) => {
      res.setHeader('Content-Type', 'text/html')
      res.end('<div id="surface" style="width:640px;height:360px"></div>')
    })
  } }],
})
await server.listen()
let browser
try {
  browser = await chromium.launch({
    executablePath: process.env.BRISTLE_CHROMIUM || undefined,
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
  })
  const page = await browser.newPage({ viewport: { width: 660, height: 380 }, deviceScaleFactor: 1 })
  await page.goto(server.resolvedUrls.local[0] + 'review.html')
  const profile = {
    camera: { tilt: 12, azimuth: 318, zoom: 1 },
    aim: 'center of full native canvas', fovDegrees: 26,
    light: { azimuth: 315, elevation: 23, key: 2.2, fill: 0.75 },
    material: 'viewer MeshPhysicalMaterial', exposure: 1,
    filtering: 'linear magnification, trilinear mip minification',
    size: [640, 360], dpr: 1, overview: 'native unlit sRGB', detail: 'unfiltered 1:1 unlit native crop',
    browser: browser.version(), driver: require('playwright-core/package.json').version,
    three: JSON.parse(await readFile(join(root,'node_modules/three/package.json'))).version,
  }
  const results = []
  for (const job of jobs) {
    const transfer = async path => (await readFile(path)).toString('base64')
    const data = await transfer(job.wire)
    const replacement = job.replacement && await transfer(job.replacement)
    const result = await page.evaluate(async ({ data, replacement, job, profile }) => {
      const { createViewer } = await import('/src/index.ts')
      let native
      globalThis.__bristleReceipt = surface => { native = surface }
      const viewer = createViewer(document.querySelector('#surface'))
      const canvas = document.querySelector('canvas')
      const gl = canvas.getContext('webgl2')
      function sync() { viewer.render(); gl.finish() }
      function decode(value) { return Uint8Array.from(atob(value), c => c.charCodeAt(0)) }
      async function identity() {
        const digest = async bytes => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)),
          byte => byte.toString(16).padStart(2, '0')).join('')
        return { rgb: await digest(native.rgb), height: await digest(native.heights),
          rev: native.stamp.revision, history: native.stamp.digest }
      }
      try {
        const stamp = viewer.loadSnapshot(decode(data))
        const before = native && await identity()
        if (job.appearance !== undefined) viewer.setAppearance(job.appearance)
        viewer.setCamera(job.camera ?? profile.camera)
        if (job.light || job.appearance === undefined) viewer.setLight(job.light ?? profile.light)
        viewer.setDiagnostics({ flat: job.flat, unlit: false })
        sync()
        const png = canvas.toDataURL().split(',')[1]
        const debug = gl.getExtension('WEBGL_debug_renderer_info')
        const backend = gl.getParameter(debug?.UNMASKED_RENDERER_WEBGL || gl.RENDERER)
        if (!before) return { png, backend }
        const samplesMs = []
        const replacements = []
        if (replacement) {
          const swap = decode(replacement), initial = decode(data)
          for (let i = 0; i < 3; i++) {
            const started = performance.now()
            viewer.loadSnapshot(swap, { replaceEpoch: true })
            viewer.setAppearance('neutral-v1')
            sync()
            viewer.loadSnapshot(initial, { replaceEpoch: true })
            viewer.setAppearance(job.appearance)
            viewer.setCamera(job.camera ?? profile.camera)
            if (job.light) viewer.setLight(job.light)
            sync()
            replacements.push({ ms: performance.now() - started, resources: viewer.metrics() })
          }
          if (canvas.toDataURL().split(',')[1] !== png) throw new Error('Replacement changed rendered pixels')
        }
        for (let i = 0; i < 3; i++) {
          const started = performance.now()
          sync()
          samplesMs.push(performance.now() - started)
        }
        const after = await identity()
        if (JSON.stringify(before) !== JSON.stringify(after)) throw new Error('View changed native state')
        return { png, backend, native: after, stamp, resources: viewer.metrics(), samplesMs, replacements }
      } finally {
        viewer.dispose()
        delete globalThis.__bristleReceipt
      }
    }, { data, replacement, job, profile })
    const { png, backend, ...measurements } = result
    profile.backend = backend
    await writeFile(job.png, Buffer.from(png, 'base64'))
    if (job.appearance !== undefined) results.push({
      image: job.png, appearance: job.appearance, camera: job.camera,
      lightOverride: job.light ?? null, flat: Boolean(job.flat), ...measurements,
    })
  }
  if (profiles) {
    const catalog = await readFile(join(root, 'src/render-profiles.json'))
    profile.appearanceCatalogSha256 = createHash('sha256').update(catalog).digest('hex')
    profile.results = results
  }
  console.log(JSON.stringify(profile))
} finally {
  await browser?.close()
  await server.close()
}
