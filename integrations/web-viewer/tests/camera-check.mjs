import assert from 'node:assert/strict'

export async function checkCamera(page, fixtures) {
  await page.evaluate(async data => {
    const { createViewer } = await import('/src/index.ts')
    const frames = data.map(bytes => Uint8Array.from(bytes))
    const host = document.createElement('div')
    host.id = 'camera-api-check'
    host.style.cssText = 'position:fixed;left:8px;top:8px;width:480px;height:300px;z-index:5'
    document.body.append(host)
    const native = { current: null, previousHook: globalThis.__bristleReceipt }
    globalThis.__bristleReceipt = surface => { native.current = surface }
    const viewer = createViewer(host)
    const events = []
    const unsubscribe = viewer.onCameraChange(camera => events.push(camera))
    if (viewer.getCamera() !== null) throw new Error('Camera before the first surface')
    viewer.loadSnapshot(frames[0])
    for (const frame of frames.slice(1)) viewer.applyUpdate(frame)
    viewer.setCamera({ tilt: 24, azimuth: 105, zoom: 1.1, aim: [75.25, 62.5] })
    viewer.render()
    native.rgb = native.current?.rgb.slice()
    native.heights = native.current?.heights.slice()
    globalThis.cameraCheck = { createViewer, host, viewer, events, unsubscribe, frames, native }
  }, fixtures)

  await page.waitForFunction(() => globalThis.cameraCheck.events.length === 1)
  const start = await page.evaluate(() => globalThis.cameraCheck.viewer.getCamera())
  const box = await page.locator('#camera-api-check canvas').boundingBox()
  const x = box.x + box.width / 2
  const y = box.y + box.height / 2
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + 35, y + 12, { steps: 4 })
  await page.mouse.up()
  await page.waitForFunction(pose => {
    const { events } = globalThis.cameraCheck
    return Math.abs(events.at(-1).azimuth - pose.azimuth) > 1
  }, start)
  const orbited = await page.evaluate(() => globalThis.cameraCheck.viewer.getCamera())

  // A single tiny wheel step can move by less than Three's world-space event threshold.
  await page.mouse.wheel(0, -1)
  await page.waitForFunction(pose => globalThis.cameraCheck.events.at(-1).zoom > pose.zoom, orbited)
  const wheeled = await page.evaluate(() => globalThis.cameraCheck.viewer.getCamera())

  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Input.dispatchTouchEvent', {
    type: 'touchStart', touchPoints: [{ x: x - 25, y, id: 1 }, { x: x + 25, y, id: 2 }],
  })
  await cdp.send('Input.dispatchTouchEvent', {
    type: 'touchMove', touchPoints: [{ x: x - 45, y, id: 1 }, { x: x + 45, y, id: 2 }],
  })
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
  await cdp.detach()
  await page.waitForFunction(pose => globalThis.cameraCheck.events.at(-1).zoom > 1.5 * pose.zoom, wheeled)

  const restored = await page.evaluate(async () => {
    const { createViewer, host, viewer, events, unsubscribe, frames, native } = globalThis.cameraCheck
    const check = (condition, message) => { if (!condition) throw new Error(message) }
    const nextFrame = () => new Promise(requestAnimationFrame)
    const acrossFrames = async () => { await nextFrame(); await nextFrame() }
    const near = (a, b) => Math.abs(a - b) < 1e-9
    const same = (a, b) => ['tilt', 'azimuth', 'zoom'].every(key => near(a[key], b[key]))
      && (a.aim === null || b.aim === null ? a.aim === b.aim : a.aim.every((value, i) => near(value, b.aim[i])))
    const geometryError = (a, b) => Math.max(...a.map((value, i) => Math.abs(value - b[i])))
    function image(instance) {
      instance.render()
      const canvas = host.querySelector('canvas')
      const gl = canvas.getContext('webgl2')
      const pixels = new Uint8Array(canvas.width * canvas.height * 4)
      gl.readPixels(0, 0, canvas.width, canvas.height, gl.RGBA, gl.UNSIGNED_BYTE, pixels)
      return pixels
    }
    function populate(instance) {
      let stamp = instance.loadSnapshot(frames[0])
      for (const frame of frames.slice(1)) stamp = instance.applyUpdate(frame)
      return stamp
    }
    const saved = JSON.parse(JSON.stringify(viewer.getCamera()))
    const before = viewer.metrics()
    const baseline = image(viewer)
    const stamp = viewer.applyUpdate(frames.at(-1)).digest
    const sameNative = () => native.current.stamp.digest === stamp
      && native.current.rgb.length === native.rgb.length && native.current.heights.length === native.heights.length
      && native.current.rgb.every((value, i) => value === native.rgb[i])
      && native.current.heights.every((value, i) => Object.is(value, native.heights[i]))
    if (native.current) check(sameNative(), 'Gestures changed native RGB, height, or revision')
    check(saved.version === 1 && near(saved.aim[0], 75.25) && near(saved.aim[1], 62.5), 'Gesture moved the explicit aim')
    check(same(saved, events.at(-1)), 'Subscription does not carry the live pose')
    unsubscribe()
    unsubscribe()
    const originalEvents = events.length
    viewer.setCamera({ tilt: 34 })
    await acrossFrames()
    check(events.length === originalEvents, 'Unsubscribe still delivers camera changes')
    viewer.dispose()

    const replay = createViewer(host)
    replay.restoreCamera(saved)
    check(replay.getCamera() === null, 'Preloaded camera became visible before loading a surface')
    check(populate(replay).digest === stamp, 'Restoring changed the displayed revision')
    const nativeFieldsIdentical = native.current ? sameNative() : null
    check(nativeFieldsIdentical !== false, 'Restoration changed native RGB or height')
    check(same(replay.getCamera(), saved), 'Serialized camera parameters did not restore')
    const after = replay.metrics()
    const eyeError = geometryError(before.eye, after.eye)
    const aimError = geometryError(before.target, after.target)
    check(eyeError < 1e-9 && aimError < 1e-9, 'Restored projection changed at the same size')
    const reproduced = image(replay)
    check(reproduced.length === baseline.length, 'Restored view resized the drawing buffer')
    let maxChannelDelta = 0
    for (let i = 0; i < baseline.length; i++) maxChannelDelta = Math.max(maxChannelDelta, Math.abs(reproduced[i] - baseline[i]))
    check(maxChannelDelta <= 1, 'Restored projection did not reproduce the visible surface')

    // Reapplying a callback's own snapshot should not recursively notify.
    let echoed = 0
    const stop = replay.onCameraChange(camera => {
      echoed += 1
      replay.restoreCamera(camera)
    })
    replay.restoreCamera({ ...saved, azimuth: 211 })
    replay.restoreCamera({ ...saved, azimuth: 205 })
    await acrossFrames()
    await acrossFrames()
    check(echoed === 1 && near(replay.getCamera().azimuth, 205), 'Notifications were duplicated or missed within a frame')
    stop()

    replay.restoreCamera(saved)
    host.style.width = '225px'
    host.style.height = '400px'
    await acrossFrames()
    check(replay.metrics().width === 225 && replay.metrics().height === 400, 'Resize observer did not deliver the new viewport')
    check(same(replay.getCamera(), saved), 'Resize lost the live orbit or relative zoom')
    check(geometryError(replay.metrics().eye, after.eye) > 1e-4, 'Resize did not re-fit the projection')

    const original = frames[0]
    const headerLength = new DataView(original.buffer).getUint32(8, true)
    const header = JSON.parse(new TextDecoder().decode(original.subarray(12, 12 + headerLength)))
    header.source[3] = 'camera-api-cropped'
    header.view = [20, 30, 110, 70]
    const json = new TextEncoder().encode(JSON.stringify(header))
    const cropped = new Uint8Array(12 + json.length + 7 * 112 * 72)
    cropped.set(original.subarray(0, 8))
    new DataView(cropped.buffer).setUint32(8, json.length, true)
    cropped.set(json, 12)
    replay.loadSnapshot(cropped, { replaceEpoch: true })
    check(replay.getCamera().aim === null && near(replay.getCamera().zoom, 1), 'Replacement epoch did not use the default view')
    replay.restoreCamera(saved)
    check(same(replay.getCamera(), saved), 'Explicit aim did not survive an extent change')
    const target = replay.metrics().target
    check(near(target[0], 0.25 * header.pitch_um * 1e-6)
      && near(target[2], -2.5 * header.pitch_um * 1e-6), 'Aim did not use absolute native pixel coordinates')
    replay.restoreCamera({ ...saved, aim: null })
    check(replay.getCamera().aim === null && replay.metrics().target.every(value => value === 0), 'Null aim did not follow the new center')

    // Orbit can reach values outside the legacy setCamera authoring bounds.
    replay.restoreCamera({ ...saved, tilt: 89.05, zoom: 24 })
    const extended = replay.getCamera()
    check(extended.tilt > 88 && extended.zoom > 20 && same(extended, JSON.parse(JSON.stringify(extended))), 'Live camera bounds were not serializable')
    replay.restoreCamera(extended)
    check(same(replay.getCamera(), extended), 'A view outside the legacy bounds did not restore')
    let rejected = false
    try { replay.restoreCamera({ ...saved, version: 2 }) } catch (error) { rejected = error instanceof RangeError }
    check(rejected && same(replay.getCamera(), extended), 'Unknown state version changed the view')

    let disposedEvents = 0
    for (let i = 0, instance = replay; i < 3; i++) {
      if (i) {
        instance = createViewer(host)
        populate(instance)
      }
      const leave = instance.onCameraChange(() => disposedEvents++)
      instance.setCamera({ tilt: 33 })
      instance.dispose()
      leave()
      await acrossFrames()
    }
    check(disposedEvents === 0 && !host.firstChild, 'Disposal retained subscribers or canvases')
    host.remove()
    if (native.previousHook) globalThis.__bristleReceipt = native.previousHook
    else delete globalThis.__bristleReceipt
    delete globalThis.cameraCheck
    return { saved, eyeError, aimError, maxChannelDelta, echoed, disposedEvents, nativeDigest: stamp, nativeFieldsIdentical }
  })
  assert.equal(restored.echoed, 1)
  return { ...restored, orbit: orbited, wheel: wheeled }
}
