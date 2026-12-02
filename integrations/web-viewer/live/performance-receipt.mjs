// Opt-in Linux receipt. Both producer and test observer read CLOCK_MONOTONIC.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";

export function clockCheck(python) {
  assert.equal(process.platform, "linux", "shared CLOCK_MONOTONIC probe requires Linux");
  const before = process.hrtime.bigint();
  const producer = BigInt(execFileSync(python, ["-c",
    "import time;print(time.clock_gettime_ns(time.CLOCK_MONOTONIC))"], {encoding:"utf8"}).trim());
  const after = process.hrtime.bigint();
  assert.ok(before <= producer && producer <= after, "producer and observer clock mismatch");
  return {beforeNs:String(before), producerNs:String(producer), afterNs:String(after)};
}

export const commitProbe = `
import paint
import time
sys.path.insert(0, "integrations/web-viewer/live")
from publication import LiveSurface

publish = LiveSurface.committed
def stamped(self, session):
    ns = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    print(f"live-surface commit revision={session.revision} ns={ns}", file=sys.stderr, flush=True)
    return publish(self, session)
LiveSurface.committed = stamped
paint.main()
`;

export async function sustained({page, command, actions, receipt, shown, acceptedSurface, engine, cycles}) {
  const rows = receipt.windows = [];
  let revision = 0;
  async function edit(action) {
    const start = performance.now();
    const request = {...action, id:`perf-${revision}`, if_revision:revision};
    if (action.op === "stroke") request.preview = false;
    const result = await command(request);
    assert.equal(result.ok, true, JSON.stringify(result));
    assert.equal(result.repeated, false);
    assert.equal(result.revision, ++revision);
    receipt.actions.push({revision, digest:result.revision_id, ms:performance.now()-start});
    return request;
  }
  // One unmeasured window primes the session and viewer; retain it for inspection.
  for (let cycle = 0; cycle <= cycles; cycle++) {
    for (const action of actions) {
      const request = await edit(action);
      await shown(revision);
      if (revision === 1) {
        const retry = await command(request);
        assert.equal(retry.repeated, true, JSON.stringify(retry));
        assert.equal(retry.revision, revision);
        assert.equal(retry.revision_id, receipt.actions[0].digest);
      }
    }
    // Hold the consumer's next fetch while the writer makes a burst of commits.
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    await page.route("**/surface?*", async route => { await gate; await route.continue(); });
    try {
      for (let i=0; i<4; i++) await edit({op:"wait", seconds:0.001});
    } finally { release(); }
    await shown(revision);
    await page.unrouteAll({behavior:"wait"});
    const admitted = await acceptedSurface(revision);
    await page.reload();
    await shown(revision);
    assert.deepEqual(await acceptedSurface(revision, true), admitted);
    const status = await readFile(`/proc/${engine.pid}/status`, "utf8");
    rows.push({cycle, warmup:cycle===0, revision, nativeRssKiB:Number(status.match(/^VmRSS:\s+(\d+)/m)[1]),
      viewer:receipt.applied.filter(event => event.revision === revision)[0].resources});
  }
  return revision;
}

export function correlate(receipt) {
  const stamps = receipt.bridge.flatMap(line => {
    const m = line.match(/^live-surface commit revision=(\d+) ns=(\d+)/);
    return m ? [[Number(m[1]), BigInt(m[2])]] : [];
  });
  assert.deepEqual(stamps.map(([revision]) => revision), receipt.actions.map(action => action.revision),
    "expected one commit timestamp for each new journal edit");
  const commits = new Map(stamps);
  const first = new Map();
  for (const event of receipt.applied) {
    if (event.revision && !first.has(event.revision)) {
      const start = commits.get(event.revision);
      assert.ok(start, "missing commit timestamp");
      const ms = Number(BigInt(event.observedNs)-start)/1e6;
      assert.ok(ms >= 0);
      first.set(event.revision, {revision:event.revision, commitNs:String(start), observedNs:event.observedNs, ms});
    }
  }
  let previous = 0;
  for (const window of receipt.windows) {
    const samples = [...first.values()].filter(r => r.revision > previous && r.revision <= window.revision);
    window.commitToAdmission = samples;
    window.committed = window.revision-previous;
    window.unseenRevisions = window.committed-samples.length;
    previous = window.revision;
  }
  receipt.boundary = "Linux CLOCK_MONOTONIC after journal commit through Node receipt of browser CPU-apply console event, including capture, poll cadence, transfer, apply and event delivery. GPU completion and physical presentation unmeasured.";
}
