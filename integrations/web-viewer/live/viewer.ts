import { createViewer } from "../src/index";
import { connectLiveSurface } from "../src/live-client";
import { decodeFrame } from "../src/surface";

const host = document.querySelector<HTMLElement>("#surface")!;
const status = document.querySelector<HTMLOutputElement>("#status")!;
const overview = document.querySelector<HTMLButtonElement>("#overview")!;
const grazing = document.querySelector<HTMLButtonElement>("#grazing")!;
const light = document.querySelector<HTMLInputElement>("#light")!;
const measure = new URLSearchParams(location.search).has("metrics");

function start(): () => void {
  const viewer = createViewer(host);
  overview.onclick = () => viewer.setCamera({ tilt: 14, azimuth: 90, zoom: 1, aim: undefined });
  grazing.onclick = () => viewer.setCamera({ tilt: 72, azimuth: 90, zoom: 2.6 });
  light.oninput = () => viewer.setLight({ azimuth: light.valueAsNumber });
  const close = connectLiveSurface({
    apply(bytes) {
      const start = performance.now();
      const frame = decodeFrame(bytes);
      const stamp = frame.base === undefined
        ? viewer.loadSnapshot(bytes, { replaceEpoch: true })
        : viewer.applyUpdate(bytes);
      if (measure) console.info("live-surface apply", JSON.stringify({
        revision: stamp.revision, bytes: bytes.byteLength, ms: performance.now() - start,
      }));
      return { epoch: frame.layout.source[3], sequence: stamp.sequence, revision: stamp.revision };
    },
    status({ state, displayed, error }) {
      const label = state[0].toUpperCase() + state.slice(1);
      const stamp = displayed ? ` · revision ${displayed.revision} · sequence ${displayed.sequence}` : "";
      status.value = label + stamp + (error ? ` · ${error}` : "");
      overview.disabled = grazing.disabled = light.disabled = !displayed;
    },
  });
  return () => {
    close();
    viewer.dispose();
  };
}

let stop: (() => void) | undefined;
function open(): void {
  try {
    stop = start();
  } catch (error) {
    status.value = String(error);
  }
}

window.addEventListener("pagehide", () => {
  stop?.();
  stop = undefined;
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted) open();
});
open();
