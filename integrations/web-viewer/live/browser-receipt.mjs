// Optional acceptance runner. Set CHROMIUM to an installed Chrome or Chromium executable.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { once } from "node:events";
import { performance } from "node:perf_hooks";
import { fileURLToPath } from "node:url";

import { clockCheck, commitProbe, correlate, sustained } from "./performance-receipt.mjs";
const cycles = Number(process.argv[4] ?? 0);
assert.ok(Number.isInteger(cycles) && cycles >= 0);
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_MODULE ?? "playwright-core");
const [assetArgument, outputArgument] = process.argv.slice(2);
if (!assetArgument || !outputArgument) throw new Error("Pass the built asset and receipt output directories");
const assets = resolve(assetArgument);
const output = resolve(outputArgument);
const root = fileURLToPath(new URL("../../../", import.meta.url));
const tmp = await mkdtemp(join(tmpdir(), "bristle-live-"));
await mkdir(output, { recursive: true });
const study = JSON.parse(await readFile(join(root, cycles ? "studies/artist-flat.json" : "integrations/web-viewer/fixtures/study.json"), "utf8"));
const actions = cycles ? study.actions.slice(0, 5) : [...study.actions, { op: "wait", seconds: .1 }];
study.actions = [];
if (!cycles) study.leveling = { capillary_rate: .003, yield_threshold: 0 };
await writeFile(join(tmp, "study.json"), JSON.stringify(study));

// Instrument only this run to separate solver time from extraction and journal work.
const probe = `
import runpy
import sys
from time import perf_counter
sys.path.insert(0, "engine")
from engine import Engine
apply = Engine.apply
def timed(self, action, *args, **kwargs):
    start = perf_counter()
    result = apply(self, action, *args, **kwargs)
    print(f"live-surface simulation op={action['op']} ms={(perf_counter()-start)*1000:.3f}",
          file=sys.stderr, flush=True)
    return result
Engine.apply = timed
${cycles ? commitProbe : 'runpy.run_path("paint.py", run_name="__main__")'}
`;
const python = process.env.PYTHON ?? "python3";
const journal = join(tmp, "receipt.sqlite");
const engine = spawn(python, [
  "-c", probe, "serve", journal, "--study", join(tmp, "study.json"),
  "--context", "--live-assets", assets, ...(cycles ? [] : ["--live-crop", "12", "40", "110", "40"]), "--live-metrics",
], { cwd: root });
const exited = once(engine, "exit");
const lines = createInterface({ input: engine.stdout })[Symbol.asyncIterator]();
const stderr = [];
engine.stderr.on("data", (chunk) => stderr.push(chunk.toString()));
async function command(action) {
  engine.stdin.write(JSON.stringify(action) + "\n");
  const { value } = await lines.next();
  return JSON.parse(value);
}

const receipt = { applied: [], responses: [], actions: [], images: [] };
let browser;
try {
  const { value } = await lines.next();
  assert.equal(JSON.parse(value).ok, true);
  const url = stderr.join("").match(/Live surface viewer: (http:[^\s]+)/)?.[1];
  assert.ok(url, stderr.join(""));
  browser = await chromium.launch({
    executablePath: process.env.CHROMIUM ?? "/usr/bin/chromium",
    args: process.platform === "linux"
      ? ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
      : [],
  });
  receipt.browser = await browser.version();
  if (cycles) receipt.clockCheck = clockCheck(python);
  const page = await browser.newPage({ viewport: { width: 1200, height: 760 }, deviceScaleFactor: 1 });
  await page.addInitScript(() => {
    window.__bristleReceipt = (state, full) => { window.__bristleAccepted = { state, full }; };
  });
  const errors = [];
  page.on("pageerror", (error) => errors.push(String(error)));
  let disconnected = false;
  page.on("console", (message) => {
    if (message.type() === "error" && !disconnected) errors.push(message.text());
  });
  page.on("console", (message) => {
    const prefix = "live-surface apply ";
    if (message.text().startsWith(prefix)) receipt.applied.push({
      ...JSON.parse(message.text().slice(prefix.length)), ...(cycles && {observedNs:String(process.hrtime.bigint())})
    });
  });
  page.on("requestfinished", (request) => {
    if (!request.url().includes("/surface")) return;
    const timing = request.timing();
    receipt.responses.push({ after: new URL(request.url()).searchParams.get("after"),
      requestToLastByteMs: timing.responseEnd - timing.requestStart,
      firstToLastByteMs: timing.responseEnd - timing.responseStart });
  });
  const destination = new URL(url);
  destination.searchParams.set("metrics", "");
  await page.goto(destination.toString());
  async function shown(revision) {
    await page.waitForFunction(
      (rev) => document.querySelector("#status").value.startsWith(`Current · revision ${rev} ·`),
      revision, { timeout: 5_000 },
    );
  }
  async function acceptedSurface(revision, full) {
    return page.evaluate(async ({ expected, full }) => {
      const { state, full: acceptedFull } = window.__bristleAccepted ?? {};
      if (!state || state.stamp.revision !== expected) {
        throw new Error("Missing accepted surface at the displayed revision. Build assets with --mode receipt.");
      }
      if (full !== undefined && acceptedFull !== full) throw new Error(full ? "Expected a recovery snapshot" : "Expected a live patch");
      const bytes = new Uint8Array(state.rgb.length + state.heights.length * 4);
      bytes.set(state.rgb);
      const heights = new DataView(bytes.buffer, state.rgb.length);
      state.heights.forEach((value, index) => heights.setFloat32(index * 4, value, true));
      const hash = await crypto.subtle.digest("SHA-256", bytes);
      const payloadHash = [...new Uint8Array(hash)].map(value => value.toString(16).padStart(2, "0")).join("");
      return { revision: state.stamp.revision, digest: state.stamp.digest, payloadHash };
    }, { expected: revision, full });
  }
  async function snapshot(name) {
    const file = `${name}.png`;
    const image = await page.locator("canvas").screenshot({ path: join(output, file) });
    const hash = createHash("sha256").update(image).digest("hex");
    receipt.images.push({ file, hash });
    return hash;
  }
  await shown(0);
  let finalRevision = 5;
  if (cycles) {
    receipt.display = await page.evaluate(() => {
      const gl = document.querySelector("canvas").getContext("webgl2");
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      return {renderer:ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL), version:gl.getParameter(gl.VERSION),
        antialias:gl.getContextAttributes().antialias, dpr:devicePixelRatio, viewport:[innerWidth, innerHeight]};
    });
    finalRevision = await sustained({page, command, actions, receipt, shown, acceptedSurface, engine, cycles});
    await snapshot("final-overview");
  } else {
    await snapshot("ground-overview");
    for (const [index, action] of actions.entries()) {
      const start = performance.now();
      let request = { ...action, id: `live-${index}` };
      if (request.op === "stroke") request.preview = false;
      const result = await command(request);
      assert.equal(result.ok, true);
      receipt.actions.push({ revision: result.revision, digest: result.revision_id, ms: performance.now() - start });
      await shown(index + 1);
      if (index >= 1) await snapshot(`revision-${index + 1}-overview`);
    }
    assert.notEqual(receipt.images[0].hash, receipt.images[1].hash);
    assert.notEqual(receipt.images[1].hash, receipt.images[2].hash);
    assert.notEqual(receipt.images[2].hash, receipt.images[3].hash);
    assert.notEqual(receipt.images[3].hash, receipt.images[4].hash);

    const before = await command({ op: "inventory" });
    await page.getByRole("button", { name: "Grazing close-up" }).click();
    const grazing = await snapshot("rest-grazing");
    assert.notEqual(receipt.images[4].hash, grazing);
    await page.locator("#light").evaluate((el) => {
      el.value = "110";
      el.dispatchEvent(new Event("input"));
    });
    assert.notEqual(grazing, await snapshot("rest-grazing-light-110"));
    await shown(5);
    assert.deepEqual(await command({ op: "inventory" }), before);
    receipt.patchedSurface = await acceptedSurface(5, false);
    await page.reload();
    await shown(5);
    assert.equal(receipt.applied.at(-1).revision, 5);
  }
  receipt.finalSurface = await acceptedSurface(finalRevision, true);
  const direct = JSON.parse(execFileSync(python, ["-c", `
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0, "engine")
from native_surface import extract
from paint import Session
with closing(Session(Path(sys.argv[1]), read_only=True)) as session:
    session.sync()
    surface = extract(session.engine, painting=session.identity, epoch="receipt", sequence=0,
                      revision=session.revision, digest=session.digest, crop=None if sys.argv[2] == "full" else (12, 40, 110, 40))
    print(json.dumps(dict(revision=surface.stamp.revision, digest=surface.stamp.digest,
                          payloadHash=sha256(surface.rgb + surface.height).hexdigest())))
`, journal, cycles ? "full" : "crop"], { cwd: root, encoding: "utf8" }));
  if (!cycles) assert.deepEqual(receipt.patchedSurface, direct);
  receipt.nativeSurface = direct;
  assert.deepEqual(receipt.finalSurface, direct);
  disconnected = true;
  await command({ op: "quit" });
  assert.deepEqual(await exited, [0, null]);
  await page.waitForFunction(rev => document.querySelector("#status").value.startsWith(`Stale · revision ${rev} ·`), finalRevision);
  assert.deepEqual(errors, []);
  await page.close();
  receipt.bridge = stderr.join("").split("\n").filter((line) => line.startsWith("live-surface "));
  if (cycles) correlate(receipt);
  await writeFile(join(output, "receipt.json"), JSON.stringify(receipt, null, 2) + "\n");
  console.log(JSON.stringify({ actions: receipt.actions, applied: receipt.applied, bridge: receipt.bridge }, null, 2));
} finally {
  if (engine.exitCode === null && engine.signalCode === null) engine.kill();
  await browser?.close();
  await rm(tmp, { recursive: true, force: true });
}
