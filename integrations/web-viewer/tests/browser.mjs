import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const viewer = fileURLToPath(new URL('../', import.meta.url))
const repo = fileURLToPath(new URL('../../../', import.meta.url))

test('live viewer displays a new journal and follows accepted actions', { timeout: 40000 }, async t => {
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
    executablePath: process.env.CHROMIUM || '/usr/bin/chromium',
    args: ['--enable-unsafe-swiftshader'],
  })
  t.after(() => browser.close())
  const page = await browser.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(error))
  await page.goto(url)
  await page.locator('#status').filter({ hasText: /revision 0/ }).waitFor()
  assert.equal(await page.locator('#surface canvas').count(), 1)
  server.stdin.write('{"op":"load","id":"load","color":"#96482c","amount":0.5}\n')
  server.stdin.write('{"op":"stroke","id":"stroke","points":[[0,8,16,0.8,90],[120,36,16,0.8,90]],"preview":false}\n')
  await page.locator('#status').filter({ hasText: /revision 2/ }).waitFor()
  assert.deepEqual(errors, [])
})
