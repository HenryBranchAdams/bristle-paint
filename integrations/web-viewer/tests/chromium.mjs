import { existsSync } from 'node:fs'
import { chromium } from 'playwright-core'

export function launchChromium() {
  return chromium.launch({
    executablePath: process.env.CHROMIUM || (existsSync(chromium.executablePath())
      ? chromium.executablePath() : '/usr/bin/chromium'),
    args: ['--enable-unsafe-swiftshader'],
  })
}
