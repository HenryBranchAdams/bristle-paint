import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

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

  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM || (existsSync(chromium.executablePath())
      ? chromium.executablePath() : '/usr/bin/chromium'),
    args: ['--enable-unsafe-swiftshader'],
  })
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
  const soft = await render()

  const requestLook = '{"op":"set-appearance","appearance":{"preset":"custom","name":"Grazing satin · étude","azimuth":315,"elevation":20,"reliefFraction":0.8,"roughnessScale":1.2}}\n'
  server.stdin.write(requestLook)
  await page.waitForFunction(() => document.querySelector('#appearance').value === 'custom')
  assert.deepEqual(await options.allTextContents(), ['Fresh oil · Soft light', 'Grazing satin · étude'])
  assert.equal(await page.locator('#light').inputValue(), '315')
  assert.match(await page.locator('#status').textContent(), /revision 2/)
  const custom = await render()
  assert.notDeepEqual(custom, soft)
  await appearance.selectOption('soft-light')
  await page.waitForResponse(response => response.url().includes('/surface?') && response.status() === 204)
  assert.equal(await appearance.inputValue(), 'soft-light')
  assert.deepEqual(await render(), soft)
  await appearance.selectOption('custom')
  assert.deepEqual(await render(), custom)

  await appearance.selectOption('soft-light')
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
