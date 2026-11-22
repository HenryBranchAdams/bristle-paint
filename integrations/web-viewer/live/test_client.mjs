import assert from "node:assert/strict";
import { once, EventEmitter } from "node:events";
import test from "node:test";

import { connectLiveSurface } from "../src/live-client.ts";

test("client recovers after a rejected patch and cancels its in-flight fetch", async (t) => {
  const events = new EventEmitter();
  const responses = [200, 200, 200, 204];
  const seen = [];
  let aborted = false;
  const firstEpoch = "a".repeat(32);
  const secondEpoch = "b".repeat(32);

  t.mock.method(globalThis, "fetch", async (url, { signal }) => {
    seen.push(url);
    const code = responses.shift();
    if (code === undefined) {
      return new Promise((_, reject) => {
        signal.addEventListener("abort", () => {
          aborted = true;
          reject(signal.reason);
        });
        events.emit("in-flight");
      });
    }
    return new Response(code === 200 ? new Uint8Array(12) : null, {
      status: code, headers: code === 200 ? { "Content-Length": "12" } : {},
    });
  });

  let attempts = 0;
  const statuses = [];
  const inFlight = once(events, "in-flight", { signal: AbortSignal.timeout(2_000) });
  const close = connectLiveSurface({
    intervalMs: 1,
    apply() {
      attempts++;
      if (attempts === 2) throw new Error("missing patch base");
      return attempts === 1 ? { epoch: firstEpoch, sequence: 5, revision: 8 }
        : { epoch: secondEpoch, sequence: 0, revision: 0 };
    },
    status(status) { statuses.push(status); },
  });
  t.after(close);
  await inFlight;
  close();

  assert.equal(aborted, true);
  assert.deepEqual(seen, [
    "/surface", `/surface?after=${firstEpoch}.5`, "/surface",
    `/surface?after=${secondEpoch}.0`, `/surface?after=${secondEpoch}.0`,
  ]);
  assert.deepEqual(statuses.map(({ state }) => state),
    ["connecting", "current", "stale", "current", "current", "closed"]);
  assert.equal(statuses[2].displayed.revision, 8);
  assert.equal(statuses.at(-1).displayed.epoch, secondEpoch);
});
