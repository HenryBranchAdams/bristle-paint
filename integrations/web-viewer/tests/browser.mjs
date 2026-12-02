import assert from 'node:assert/strict'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'
import { checkCamera } from './camera-check.mjs'

const base = process.env.BRISTLE_VIEWER_URL ?? 'http://localhost:5173'
const output = resolve(process.argv[2] ?? '/tmp/bristle-browser-evidence')
const launch = { executablePath: process.env.BRISTLE_CHROMIUM || undefined }
if (process.env.BRISTLE_SWIFTSHADER === '1') {
  launch.args = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']
}
const browser = await chromium.launch(launch)
try {
  await mkdir(output, { recursive: true })
  const desktop = await browser.newPage({ viewport: { width: 1120, height: 540 }, deviceScaleFactor: 1 })
  const errors = []
  desktop.on('pageerror', error => errors.push(error.message))
  const consoleErrors = []
  desktop.on('console', message => {
    if (message.type() === 'error') consoleErrors.push(message.text())
  })
  await desktop.goto(base)
  await desktop.getByText('Revision 4 · 970 ms native time').waitFor()
  const canvas = desktop.locator('#surface canvas')
  const overview = await canvas.screenshot({ path: resolve(output, 'pad-overview.png') })
  assert.equal(await desktop.locator('#appearance').inputValue(), 'fresh-oil-v2')
  await desktop.locator('#appearance').selectOption('studio-v2')
  const originalMaterial = await canvas.screenshot()
  assert.notDeepEqual(originalMaterial, overview, 'registered paint finish must change under the same Studio light')
  await desktop.locator('#appearance').selectOption('fresh-oil-v1')
  assert.notDeepEqual(await canvas.screenshot(), originalMaterial, 'the historical oil finish remains selectable')
  await desktop.locator('#appearance').selectOption('fresh-oil-v2')
  assert.deepEqual(await canvas.screenshot(), overview, 'returning to fresh oil must restore the default image')
  const box = await canvas.boundingBox()
  await desktop.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
  await desktop.mouse.down()
  await desktop.mouse.move(box.x + box.width / 2 + 25, box.y + box.height / 2 + 25, { steps: 5 })
  await desktop.mouse.up()
  assert.notDeepEqual(await canvas.screenshot(), overview, 'orbit drag should move the render camera')
  await desktop.locator('#closeup').click()
  const closeup = await canvas.screenshot({ path: resolve(output, 'pad-grazing.png') })
  assert.notDeepEqual(overview, closeup)
  await desktop.locator('#flat').check()
  const flat = await canvas.screenshot({ path: resolve(output, 'pad-grazing-flat.png') })
  assert.notDeepEqual(closeup, flat)
  await desktop.locator('#unlit').check()
  const unlit = await canvas.screenshot()
  await desktop.locator('#light').fill('100')
  assert.deepEqual(await canvas.screenshot(), unlit, 'light changes must leave unlit pixels unchanged')
  await desktop.locator('#unlit').uncheck()
  assert.notDeepEqual(await canvas.screenshot(), flat)
  await desktop.locator('#sample').selectOption('2')
  await desktop.getByText('Revision 2 · 360 ms native time').waitFor()
  await desktop.locator('#sample').selectOption('3')
  await desktop.getByText('Revision 3 · 750 ms native time').waitFor()
  await desktop.locator('#sample').selectOption('4')
  await desktop.getByText('Revision 4 · 970 ms native time').waitFor()

  const phone = await browser.newPage({
    viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
  })
  await phone.goto(base)
  await phone.getByText('Revision 4 · 970 ms native time').waitFor()
  await phone.locator('#closeup').tap()
  const mobile = await phone.evaluate(() => {
    const canvas = document.querySelector('#surface canvas')
    return { viewport: [innerWidth, innerHeight], buffer: [canvas.width, canvas.height],
      devicePixelRatio, horizontalOverflow: document.documentElement.scrollWidth > innerWidth }
  })
  assert.equal(mobile.horizontalOverflow, false)

  const fixtures = await Promise.all(['ground', 'load', 'brush', 'knife', 'pad'].map(async name =>
    Array.from(await readFile(new URL(`../fixtures/${name}.brsl`, import.meta.url))),
  ))
  await phone.close()
  await desktop.bringToFront()
  const camera = await checkCamera(desktop, fixtures)
  const receipt = await desktop.evaluate(async data => {
    const { createViewer } = await import('/src/index.ts')
    const host = document.createElement('div')
    const demo = document.querySelector('#surface')
    host.style.cssText = `position:fixed;inset:0 auto auto 0;width:${demo.clientWidth}px;height:${demo.clientHeight}px;z-index:2`
    document.body.append(host)
    const viewer = createViewer(host)
    const canvas = host.querySelector('canvas')
    const gl = canvas.getContext('webgl2')
    const check = (condition, message) => { if (!condition) throw new Error(message) }
    check(gl instanceof WebGL2RenderingContext, 'WebGL2 context required')
    const debug = gl.getExtension('WEBGL_debug_renderer_info')
    const platform = {
      agent: navigator.userAgent, webgl: gl.getParameter(gl.VERSION),
      gpu: debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
    }
    const frames = data.map(bytes => Uint8Array.from(bytes))
    const groundHeader = JSON.parse(new TextDecoder().decode(
      frames[0].subarray(12, 12 + new DataView(frames[0].buffer).getUint32(8, true)),
    ))
    function replacement(epoch) {
      const meta = {
        ...groundHeader, source: [...groundHeader.source.slice(0, 3), epoch],
        canvas: [1, 1], view: [0, 0, 1, 1],
      }
      const json = new TextEncoder().encode(JSON.stringify(meta))
      const bytes = new Uint8Array(12 + json.length + 7)
      bytes.set(frames[0].subarray(0, 8))
      new DataView(bytes.buffer).setUint32(8, json.length, true)
      bytes.set(json, 12)
      bytes.set([48, 128, 224], 12 + json.length)
      return bytes
    }
    function pixel(x, y) {
      const rgba = new Uint8Array(4)
      gl.readPixels(x, y, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, rgba)
      return [...rgba]
    }
    function surface() {
      const start = viewer.applyUpdate(frames[0], { replaceEpoch: true })
      check(start.epoch === groundHeader.source[3] && start.sequence === 0, 'Incorrect initial cursor')
      let stamp = start
      for (const frame of frames.slice(1)) stamp = viewer.applyUpdate(frame)
      const stale = viewer.applyUpdate(frames[0])
      check(stamp.revision === 4 && stamp.epoch === start.epoch && stale.sequence === stamp.sequence
        && stale.revision === stamp.revision && stale.epoch === stamp.epoch, 'Incorrect displayed cursor')
      viewer.render()
    }
    surface()
    const defaultOil = canvas.toDataURL()
    viewer.setAppearance('studio-v2', 'fresh-oil-v2')
    viewer.render()
    check(canvas.toDataURL() === defaultOil, 'library default differs from fresh oil under Studio light')
    viewer.setAppearance('current-v1')
    viewer.render()
    check(canvas.toDataURL() !== defaultOil, 'groundless capture should respond to the new finish and lighting')
    const baseline = viewer.metrics()
    for (let i = 0; i < 30; i++) {
      const epoch = `browser-replacement-${i}`
      if (i === 0) {
        try {
          viewer.applyUpdate(replacement(epoch))
          throw new Error('Accepted an unselected replacement epoch')
        } catch (error) {
          check(error.name === 'ResyncRequired', error.message)
        }
      }
      const cursor = viewer.applyUpdate(replacement(epoch), { replaceEpoch: true })
      check(cursor.epoch === epoch && cursor.sequence === 0 && cursor.revision === 0, 'Incorrect replacement cursor')
      viewer.setDiagnostics({ unlit: true })
      viewer.render()
      const { geometries, textures, triangles } = viewer.metrics()
      check(geometries === baseline.geometries && textures === baseline.textures && triangles === 8, `Unexpected replacement counts: ${geometries} geometries, ${textures} textures, ${triangles} triangles; baseline ${JSON.stringify(baseline)}`)
      const color = pixel(canvas.width >> 1, canvas.height >> 1)
      check(color.slice(0, 3).every((component, j) => Math.abs(component - [48, 128, 224][j]) <= 1),
        `Incorrect unlit sRGB readback ${color}`)
      check(pixel(1, 1).slice(0, 3).join() === '34,37,40', 'Replacement left pixels outside the new bounds')
      try {
        viewer.applyUpdate(frames[4])
        throw new Error('Accepted update from the superseded surface')
      } catch (error) {
        check(error.name === 'ResyncRequired', error.message)
      }
      viewer.setDiagnostics({ unlit: false })
      surface()
      const now = viewer.metrics()
      check(now.geometries === baseline.geometries && now.textures === baseline.textures
        && now.programs <= baseline.programs + 1, 'GPU count grew across paired update cycles')
    }
    const afterCycles = viewer.metrics()
    viewer.render()
    const currentImage = canvas.toDataURL()
    viewer.setAppearance('motion-v1')
    viewer.render()
    viewer.setAppearance('current-v1')
    viewer.render()
    check(canvas.toDataURL() === currentImage, 'Soft highlights left a material override in Current')
    viewer.setCamera({ tilt: 12, azimuth: 318, zoom: 1 })
    viewer.render()
    const northUp = { camera: viewer.metrics(), png: canvas.toDataURL().split(',')[1] }
    const measure = async camera => {
      viewer.setCamera(camera)
      viewer.render()
      const cameraMetrics = viewer.metrics()
      const samples = []
      let last
      const cadence = []
      for (let i = 0; i < 70; i++) {
        const frameTime = await new Promise(requestAnimationFrame)
        if (i >= 10 && last !== undefined) cadence.push(frameTime - last)
        last = frameTime
        const before = performance.now()
        viewer.setLight({ azimuth: 240.4 + Math.sin(i * 0.12) * 8 })
        viewer.render()
        gl.finish()
        if (i >= 10) samples.push(performance.now() - before)
      }
      const percentiles = values => {
        values.sort((a, b) => a - b)
        return { median: values[Math.floor(values.length * 0.5)], p95: values[Math.ceil(values.length * 0.95) - 1] }
      }
      viewer.setLight({ azimuth: 240.4 })
      return { camera: cameraMetrics, renderAndFinishMs: percentiles(samples), animationIntervalMs: percentiles(cadence) }
    }
    const overview = await measure({ tilt: 14, azimuth: 90, zoom: 1 })
    const closeup = await measure({ tilt: 72, azimuth: 90, zoom: 2.6, aim: [74, 60] })
    check(gl.getError() === gl.NO_ERROR, 'WebGL reported an error')
    const canLoseContext = Boolean(gl.getExtension('WEBGL_lose_context'))
    viewer.dispose()
    for (let i = 0; canLoseContext && !gl.isContextLost() && i < 30; i++) {
      await new Promise(resolve => setTimeout(resolve, 20))
    }
    const disposed = { ...viewer.metrics(), contextLost: gl.isContextLost(), canLoseContext }
    // Three.js includes a shared BRDF LUT in its texture counter. The renderer-owned
    // context is explicitly lost, so that remaining counter is not a live WebGL texture.
    check(disposed.geometries === 0 && disposed.textures <= 1
      && disposed.programs === 0 && (!canLoseContext || disposed.contextLost) && !host.firstChild,
      `Unexpected dispose counts ${JSON.stringify(disposed)}`)
    host.remove()
    return { platform, baseline, afterCycles, disposed, northUp, overview, closeup }
  }, fixtures)
  assert.deepEqual(errors, [])
  assert.deepEqual(consoleErrors, [])
  const { png, ...northUp } = receipt.northUp
  await writeFile(resolve(output, 'pad-north-up.png'), Buffer.from(png, 'base64'))
  console.log(JSON.stringify({ chromium: browser.version(), mobile, camera, ...receipt, northUp }, null, 2))
} finally {
  await browser.close()
}
