import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { launchChromium } from './chromium.mjs'

const viewer = fileURLToPath(new URL('../', import.meta.url))
const repo = fileURLToPath(new URL('../../../', import.meta.url))

for (const relief of ['displaced', 'texture'])
test(`live ${relief} viewer displays a new journal and follows accepted actions`, { timeout: 40000 }, async t => {
  const folder = mkdtempSync(join(tmpdir(), 'bristle-live-'))
  const server = spawn(process.env.PYTHON || 'python3', [
    'paint.py', 'serve', join(folder, 'paint.sqlite'), '--context',
    '--setup', '{"canvas":{"width":48,"height":32},"brushes":{"flat":8}}',
    '--live-assets', join(viewer, 'dist'),
  ], { cwd: repo, stdio: ['pipe', 'ignore', 'pipe'] })
  const closed = once(server, 'close')
  t.after(async () => {
    server.kill()
    await closed
    rmSync(folder, { recursive: true, force: true })
  })

  const prefix = 'Live surface viewer: '
  let url
  const messages = []
  const lines = createInterface({ input: server.stderr })
  for await (const line of lines) {
    if (line.startsWith(prefix)) {
      url = line.slice(prefix.length)
      break
    }
    messages.push(line)
  }
  assert.ok(url, messages.join('\n'))

  const browser = await launchChromium()
  t.after(() => browser.close())
  const page = await browser.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(error))
  page.on('console', message => { if (/Shader Error/.test(message.text())) errors.push(message.text()) })
  const endpoint = new URL(url)
  endpoint.searchParams.set('relief', relief)
  await page.goto(endpoint.href)
  await page.locator('#status').filter({ hasText: /revision 0/ }).waitFor()
  assert.equal(await page.locator('#surface canvas').count(), 1)
  server.stdin.write('{"op":"load","id":"load","color":"#96482c","amount":0.5}\n')
  server.stdin.write('{"op":"stroke","id":"stroke","points":[[0,8,16,0.8,90],[120,36,16,0.8,90]],"preview":false}\n')
  await page.locator('#status').filter({ hasText: /revision 2/ }).waitFor()

  const canvas = page.locator('#surface canvas')
  const appearance = page.locator('#appearance')
  const options = appearance.locator('option')
  const render = async () => {
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
    return canvas.screenshot()
  }
  assert.deepEqual(await options.allTextContents(), ['Fresh oil · Soft light'])
  assert.equal(await appearance.inputValue(), 'soft-light')
  assert.equal(await page.locator('#light').inputValue(), '250')
  const controls = page.locator('#controls')
  const lighting = page.locator('#lighting')
  await page.setViewportSize({ width: 320, height: 568 })
  const size = await canvas.boundingBox()
  assert.ok(size.height >= 500, 'the painting should fill all but one row on a phone')
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 320)
  await controls.click()
  assert.ok(await lighting.isVisible())
  assert.ok(await appearance.isHidden(), 'no selector when there is only one lighting preset')
  await page.locator('#flat').check()
  await page.locator('#flat').uncheck()
  await canvas.click({ position: { x: 20, y: 20 } })
  assert.ok(await lighting.isHidden())
  await page.locator('#closeup').click()
  const detail = await render()
  await page.locator('#overview').click()
  const soft = await render()
  assert.notDeepEqual(soft, detail)
  const chooseAppearance = async name => {
    await controls.click()
    await appearance.selectOption(name)
    await page.keyboard.press('Escape')
    assert.ok(await lighting.isHidden())
  }

  const requestLook = '{"op":"set-appearance","appearance":{"preset":"custom","name":"Grazing satin · étude","azimuth":315,"elevation":20,"reliefFraction":0.8,"roughnessScale":1.2}}\n'
  server.stdin.write(requestLook)
  await page.waitForFunction(() => document.querySelector('#appearance').value === 'custom')
  assert.deepEqual(await options.allTextContents(), ['Fresh oil · Soft light', 'Grazing satin · étude'])
  assert.equal(await page.locator('#light').inputValue(), '315')
  assert.match(await page.locator('#status').textContent(), /revision 2/)
  const custom = await render()
  assert.notDeepEqual(custom, soft)
  await chooseAppearance('soft-light')
  await page.waitForResponse(response => response.url().includes('/surface?') && response.status() === 204)
  assert.equal(await appearance.inputValue(), 'soft-light')
  assert.deepEqual(await render(), soft)
  await chooseAppearance('custom')
  assert.deepEqual(await render(), custom)

  await chooseAppearance('soft-light')
  server.stdin.write(requestLook)
  await page.waitForFunction(() => document.querySelector('#appearance').value === 'custom')

  server.stdin.write('{"op":"load","id":"second-load","color":"#3e5780","amount":0.65}\n')
  server.stdin.write('{"op":"stroke","id":"second-stroke","points":[[0,8,24,0.8,90],[120,22,24,0.8,90]],"preview":false}\n')
  await page.locator('#status').filter({ hasText: /revision 4/ }).waitFor()
  assert.notDeepEqual(await render(), custom)

  await page.evaluate(() => {
    window.dispatchEvent(new PageTransitionEvent('pagehide', { persisted: true }))
    window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))
  })
  await page.waitForFunction(() => document.querySelector('#appearance').value === 'custom')
  assert.deepEqual(await options.allTextContents(), ['Fresh oil · Soft light', 'Grazing satin · étude'])

  server.stdin.write('{"op":"set-appearance","appearance":{"preset":"soft-light"}}\n')
  await page.waitForFunction(() => document.querySelector('#appearance').options.length === 1)
  assert.equal(await appearance.inputValue(), 'soft-light')
  assert.equal(await page.locator('#light').inputValue(), '250')
  assert.match(await page.locator('#status').textContent(), /revision 4/)
  assert.deepEqual(errors, [])
})

// Large native allocation and readback: explicitly opt in on a provisioned host.
test('UHD texture viewer displays a native 3840 × 2160 snapshot and accepts a patch',
  { timeout: 120000, skip: !process.env.BRISTLE_TEST_UHD }, async t => {
    const folder = mkdtempSync(join(tmpdir(), 'bristle-live-uhd-'))
    const command = ['paint.py', 'serve', join(folder, 'paint.sqlite'), '--context',
      '--setup', '{"canvas":{"width":3840,"height":2160},"brushes":{"flat":8}}',
      '--live-assets', join(viewer, 'dist'), '--live-uhd', '--live-metrics', '--checkpoint-mib', '0']
    const timed = process.platform === 'darwin'
    const python = process.env.PYTHON || 'python3'
    const server = spawn(timed ? '/usr/bin/time' : python,
      timed ? ['-l', python, ...command] : command, { cwd: repo, stdio: ['pipe', 'ignore', 'pipe'] })
    const closed = once(server, 'close')
    t.after(async () => {
      server.stdin.end()
      await closed
      rmSync(folder, { recursive: true, force: true })
    })
    const prefix = 'Live surface viewer: '
    let resolved
    const ready = new Promise(resolve => { resolved = resolve })
    const output = createInterface({ input: server.stderr })
    output.on('line', line => {
      if (line.startsWith(prefix)) resolved(line.slice(prefix.length))
      else t.diagnostic(line)
    })
    const address = new URL(await Promise.race([
      ready,
      closed.then(([code, signal]) => { throw new Error(`UHD server exited: ${code ?? signal}`) }),
    ]))
    assert.equal(address.searchParams.get('profile'), 'uhd')
    address.searchParams.set('metrics', '')
    const browser = await launchChromium()
    t.after(() => browser.close())
    const page = await browser.newPage()
    const errors = []
    const receipts = []
    page.on('pageerror', error => errors.push(error))
    page.on('console', message => {
      if (/Shader Error|OUT_OF_MEMORY|CONTEXT_LOST/i.test(message.text())) errors.push(message.text())
      if (message.text().startsWith('live-surface apply')) {
        receipts.push(JSON.parse(message.text().slice('live-surface apply '.length)))
        t.diagnostic(message.text())
      }
    })
    await page.goto(address.href)
    await page.locator('#status').filter({ hasText: /Current · revision 0/ }).waitFor({ timeout: 45000 })
    assert.ok(receipts[0].bytes > 3840 * 2160 * 11)
    const canvas = page.locator('#surface canvas')
    const before = await canvas.screenshot()
    server.stdin.write('{"op":"load","id":"load","color":"#96482c","amount":0.5}\n')
    await page.locator('#status').filter({ hasText: /Current · revision 1/ }).waitFor({ timeout: 45000 })
    server.stdin.write('{"op":"stroke","id":"stroke","points":[[0,1800,1000,0.8,90],[120,1920,1080,0.8,90]],"preview":false}\n')
    await page.locator('#status').filter({ hasText: /Current · revision 2/ }).waitFor({ timeout: 45000 })
    assert.ok(receipts.at(-1).bytes < 3840 * 2160 * 7, 'expected a dirty-tile update')
    const after = await canvas.screenshot()
    assert.notDeepEqual(after, before)
    // Simulate a lost baseline and force the live client onto the lazy v2
    // fallback without changing the selected revision or its displayed pixels.
    const recovery = page.waitForResponse(response => response.url().endsWith('/surface') && response.status() === 200)
    await page.route('**/surface?after=*', route =>
      route.continue({ url: new URL('/surface', address).href }), { times: 1 })
    await recovery
    const limit = Date.now() + 10000
    while (receipts.at(-1)?.bytes < 3840 * 2160 * 11 && Date.now() < limit)
      await new Promise(resolve => setTimeout(resolve, 50))
    assert.ok(receipts.at(-1).bytes > 3840 * 2160 * 11)
    assert.equal(receipts.at(-1).revision, 2)
    assert.deepEqual(await canvas.screenshot(), after)
    assert.deepEqual(errors, [])
  })
