// Render through the selected checkout and its own locked viewer dependencies.
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import { readFile, writeFile } from 'node:fs/promises'
import { join } from 'node:path'

const [root, jobfile] = process.argv.slice(2)
const require = createRequire(join(root, 'package.json'))
const { createServer } = await import(pathToFileURL(require.resolve('vite')))
const { chromium } = require('playwright-core')
const server = await createServer({
  root, logLevel: 'error', server: { host: '127.0.0.1', port: 0 },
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
  for (const job of JSON.parse(await readFile(jobfile))) {
    const data = (await readFile(job.wire)).toString('base64')
    const { png, backend } = await page.evaluate(async ({ data, flat, profile, light }) => {
      const { createViewer } = await import('/src/index.ts')
      const viewer = createViewer(document.querySelector('#surface'))
      try {
        viewer.loadSnapshot(Uint8Array.from(atob(data), c => c.charCodeAt(0)))
        viewer.setCamera(profile.camera)
        viewer.setLight(light ?? profile.light)
        viewer.setDiagnostics({ flat, unlit: false })
        viewer.render()
        const canvas = document.querySelector('canvas')
        const gl = canvas.getContext('webgl2')
        const debug = gl.getExtension('WEBGL_debug_renderer_info')
        return { png: canvas.toDataURL().split(',')[1],
          backend: gl.getParameter(debug?.UNMASKED_RENDERER_WEBGL || gl.RENDERER) }
      } finally {
        viewer.dispose()
      }
    }, { data, flat: job.flat, profile, light: job.light })
    profile.backend = backend
    await writeFile(job.png, Buffer.from(png, 'base64'))
  }
  console.log(JSON.stringify(profile))
} finally {
  await browser?.close()
  await server.close()
}
