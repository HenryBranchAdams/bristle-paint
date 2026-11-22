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
commit = paint.Session._commit_action
def stamped(self, *args):
    result = commit(self, *args)
    ns = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    if result[1]:
        print(f"live-surface commit revision={self.revision} ns={ns}", file=sys.stderr, flush=True)
    return result
paint.Session._commit_action = stamped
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
    assert.equal(result.revision, ++revision);
    receipt.actions.push({revision, digest:result.revision_id, ms:performance.now()-start});
  }
  // One unmeasured window primes the session and viewer; retain it for inspection.
  for (let cycle = 0; cycle <= cycles; cycle++) {
    for (const action of actions) {
      await edit(action);
      await shown(revision);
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
  const commits = new Map(receipt.bridge.flatMap(line => {
    const m = line.match(/^live-surface commit revision=(\d+) ns=(\d+)/);
    return m ? [[Number(m[1]), BigInt(m[2])]] : [];
  }));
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
  assert.equal(commits.size, receipt.actions.length);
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
