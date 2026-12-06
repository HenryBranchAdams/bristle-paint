/** Transport for the session owner's read-only /surface endpoint. */
import { maxFrameBytes, frameByteLimit, uhdSites } from "./surface.ts";
export interface LiveStamp {
  epoch: string;
  sequence: number;
  revision: number;
}

export interface LiveStatus {
  state: "connecting" | "current" | "stale" | "error" | "closed";
  displayed: LiveStamp | null;
  error?: string;
}

export interface LiveOptions {
  /** Decode and atomically apply a complete response from the selected session.
   * Accept an epoch replacement only via a full frame. Return the displayed
   * stamp, including when ignoring a stale frame. Throw to request recovery.
   */
  apply(bytes: ArrayBuffer): LiveStamp;
  /** A changed session look, carried on both populated and idle responses. */
  appearance?(header: string | null): void;
  status(status: LiveStatus): void;
  intervalMs?: number;
  captureProfile?: "standard" | "uhd";
}

const REQUEST_TIMEOUT_MS = 3_000;

/** Poll sequentially. Closing aborts the sole request and cancels any retry. */
export function connectLiveSurface(options: LiveOptions): () => void {
  let displayed: LiveStamp | null = null;
  let appearance: string | null = null;
  let appearanceVersion: string | null = null;
  let needsFull = true;
  let closed = false;
  let request: AbortController | undefined;
  let nextPoll: ReturnType<typeof setTimeout> | undefined;
  const frameLimit = options.captureProfile === "uhd" ? frameByteLimit(uhdSites) : maxFrameBytes;
  const interval = options.intervalMs ?? 200;

  function report(state: LiveStatus["state"], error?: string): void {
    options.status({ state, displayed, ...(error === undefined ? {} : { error }) });
  }

  async function poll(): Promise<void> {
    if (closed) return;
    const controller = new AbortController();
    request = controller;
    const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    try {
      const after = needsFull ? null : displayed;
      const endpoint = after ? `/surface?after=${encodeURIComponent(after.epoch)}.${after.sequence}` : "/surface";
      const response = await fetch(endpoint, {
        cache: "no-store", redirect: "error", signal: controller.signal,
        headers: { Accept: "application/vnd.bristle.surface.v2" },
      });
      if (response.status !== 204 || !after) {
        if (response.status !== 200) throw new Error(`Surface HTTP ${response.status}`);
        const length = Number(response.headers.get("Content-Length"));
        if (!Number.isSafeInteger(length) || length < 12 || length > frameLimit) {
          throw new Error("Invalid surface response size");
        }
        const bytes = await response.arrayBuffer();
        if (closed) return;
        if (bytes.byteLength !== length) throw new Error("Incomplete surface response");
        displayed = options.apply(bytes);
      }
      if (closed) return;
      const header = response.headers.get("X-Bristle-Appearance");
      const version = response.headers.get("X-Bristle-Appearance-Version");
      if (header !== appearance || version !== appearanceVersion) {
        options.appearance?.(header);
        appearance = header;
        appearanceVersion = version;
      }
      needsFull = false;
      report("current");
    } catch (error) {
      if (closed) return;
      needsFull = true;
      report(displayed ? "stale" : "error", String(error));
    } finally {
      clearTimeout(timeout);
      controller.abort();
      request = undefined;
      if (!closed) nextPoll = setTimeout(poll, needsFull ? Math.max(500, interval) : interval);
    }
  }

  report("connecting");
  void poll();
  return () => {
    if (closed) return;
    closed = true;
    clearTimeout(nextPoll);
    request?.abort();
    report("closed");
  };
}
