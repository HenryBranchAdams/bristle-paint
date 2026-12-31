"""Optional Chromium optical and UI checks. Requires Playwright and Chromium."""

from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
from threading import Thread
import time

import numpy as np

from bristle_paint.engine import png
from . import HERE, Studio, load
from .http import server

# Measure actual WebGL pixels from the production renderer at specified
# camera coordinates. A point exposure on the sensor, nine source rays.
BENCH = r"""
async () => {
    const {Surface}=await import('./surface.js');
    const {section,heightAt,pick,projectPoint}=await import('./section.js');
    let data=await (await fetch('api/state')).json();
    const surface=new Surface(document.createElement('canvas'),
        await (await fetch('light.frag')).text(),data);
    await surface.fetch(data,true,()=>{});
    window.command=async action=>{
        const body=JSON.stringify({...action,version:data.version});
        const result=await fetch('api/edit',{method:'POST',body,
            headers:{'Content-Type':'application/json','X-Voice':'edit'}});
        data=await result.json();
        if (!result.ok) throw Error(data.error);
        await surface.fetch(data,false);
    };
    window.measure=({camera,lamp,original})=>{
        surface.compare(original);
        camera.focus=heightAt(surface,camera.cx,camera.cy,original);
        surface.begin(camera,lamp,0,false,{samples:9,aa:1});
        while (surface.draw()) {}
        surface.check();
        const gl=surface.gl, {w,h,cx,cy,pixel}=camera;
        const raw=new Uint8Array(w*h*4), rgb=new Uint8Array(w*h*3);
        gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,raw);
        for (let j=0;j<h;j++) for (let i=0;i<w;i++) {
            const s=4*((h-j-1)*w+i), t=3*(j*w+i);
            rgb[t]=raw[s]; rgb[t+1]=raw[s+1]; rgb[t+2]=raw[s+2];
        }
        let result='', error=0;
        for (let i=0;i<rgb.length;i+=8192)
            result+=String.fromCharCode(...rgb.subarray(i,i+8192));
        for (let y=8; y<h; y+=19) for (let x=8; x<w; x+=23) {
            const q=pick(surface,camera,cx+(x-w/2)*pixel,cy+(y-h/2)*pixel);
            if (q[1]<0) continue;
            const [u,v]=projectPoint(surface,camera,...q);
            error=Math.max(error,Math.hypot(u-x,v-y));
        }
        const plot=section(surface,camera,lamp);
        return {rgb:btoa(result),delta:plot.change*data.pitch,error};
    };
}
"""


@contextmanager
def session(browser, panel, scene, out):
    studio = Studio(panel, scene, out)
    with server(studio, ("127.0.0.1", 0)) as httpd:
        task = Thread(target=httpd.serve_forever, kwargs={"poll_interval": .05})
        task.start()
        page = browser.new_page(viewport={"width": 1050, "height": 760})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            yield page, f"http://127.0.0.1:{httpd.server_port}/", studio
        finally:
            page.close()
            httpd.shutdown()
            task.join()
            if studio.live is not panel:
                studio.live.close()
        if errors:
            raise RuntimeError(errors)


def compare(page, url, studio):
    # Enter on a static resource so the test does not allocate two copies
    # of the panel textures. The application itself is exercised by tour().
    page.goto(url + "light.frag")
    page.evaluate(BENCH)
    p, scene = studio.origin, studio.scene
    w, h = 384, 288
    rake = scene["rake"]
    lights = {
        "day": (scene["lamp"], 0),
        "left": (rake, 0),
        "right": (dict(rake, azimuth=(rake["azimuth"]+180) % 360), 0),
        "oblique": (rake, 58),
    }
    errors, reference = [], {}

    def command(op, **kwargs):
        page.evaluate("arg=>command(arg)", {"op": op, **kwargs})

    def read(camera, light, original=False):
        data = page.evaluate("arg=>measure(arg)", dict(camera=camera, lamp=light, original=original))
        return base64.b64decode(data["rgb"]), data["delta"], data["error"]

    def observe(name, path):
        # Use the full native geometry, including shadow casters outside
        # the small optical field and any area affected by the last edit.
        x, y = np.mean(path, axis=0)*p.scale
        x, y = max(64, min(p.width-64, round(float(x)))), max(48, min(p.height-48, round(float(y))))
        camera = dict(w=w, h=h, cx=x, cy=y, pixel=1/3)
        with studio.live.plate(lateral=0) as plate:
            for key, (light, tilt) in lights.items():
                camera.update(tilt=tilt)
                gpu, delta, error = read(camera, light)
                _, _, native = plate.pixels(crop=(x-64, y-48, 128, 96), size=(w, h),
                                            **dict(light, samples=9, aa=1, tilt=tilt, bearing=90))
                diff = np.abs(np.frombuffer(gpu, "u1").astype(int)-np.frombuffer(native, "u1"))
                print(f"{name:8s} {key:8s} MAE {diff.mean():.4f}/255  p99 {np.percentile(diff,99):.1f}"
                      f"  max {diff.max():3d}  Δz {delta:+.3f} µm  pick {error:.4f} px", flush=True)
                if diff.mean() > 1 or np.percentile(diff, 99) > 4 or error > .08:
                    errors.append((name, key))
                for suffix, raw in (("gpu", gpu), ("native", native)):
                    (studio.directory/f"{name}-{key}-{suffix}.png").write_bytes(png((w, h, raw)))
                if key == "left":
                    if name == "glint":
                        reference["glint"] = gpu
                    elif name == "cut":
                        if read(camera, light, True)[0] != reference["glint"] or read(camera, light)[0] != gpu:
                            raise AssertionError("Hold-original changed an exposure")

    if scene["transfer"]:
        command("fork")
        observe("glint", scene["skim"])
        start = p.stats()
        command("skim", points=scene["skim"], pressure=scene["skim_pressure"], clearance_um=scene["clearance_um"])
        held = studio.on_knife
        if held <= 0:
            raise AssertionError("The specified mark had no wet paint")
        observe("cut", scene["skim"])
        command("save")
        command("reopen")
        if held != studio.on_knife:
            raise AssertionError("Charge changed during restart")
        command("lay", points=scene["lay"], pressure=scene["lay_pressure"])
        command("save")
        command("reopen")
        observe("cuff", scene["lay"])
        if start["supplied"] != studio.ledger["supplied"]:
            raise AssertionError("Unexpected new load")
        print(f"Knife  {held*1000:.6f} nL → {studio.on_knife*1000:.6f} nL. No new supply.")
    if scene["print"]:
        params = scene["print"]
        x, y, width, height = params["rect"]
        target = [params["at"][0]+width/2, params["at"][1]+height/2]
        command("fork")
        observe("source", [[x+width/2, y+height/2]])
        command("fold", **params)
        print("Press", studio.last_move, flush=True)
        command("save")
        command("reopen")
        observe("proof", [target])
    if errors:
        raise AssertionError(f"Optical or picking tolerance exceeded for {errors}")


def play(page, control="#play"):
    page.locator(control).click()
    page.wait_for_selector("#stop", state="visible")
    page.wait_for_selector("#stop", state="hidden", timeout=240_000)
    error = page.locator("#error").text_content()
    if error:
        raise AssertionError(error)


def tour(page, url, studio):
    def proof(name):
        page.wait_for_selector('#panel[aria-busy="false"]', timeout=180_000)
        page.screenshot(path=studio.directory/name)

    page.goto(url)
    page.wait_for_selector("#opening", state="hidden", timeout=300_000)
    proof("room.png")
    if studio.scene["transfer"]:
        play(page)
        proof("after-tour.png")
        if not studio.saved or studio.live.revision < studio.origin.revision + 2:
            raise AssertionError("Tour did not persist both gestures")
    if studio.scene["print"]:
        play(page, "#impression")
        proof("after-impression.png")
        if not studio.saved or not studio.last_move or studio.last_move["op"] != "fold":
            raise AssertionError("Impression was not saved and reopened")
        if studio.scene["reveal"]:
            play(page, "#reveal")
            proof("after-reveal.png")
            if studio.last_op != "skim" or studio.on_knife <= 0:
                raise AssertionError("Reveal failed to remove wet paint")
    print(f"Reopened {studio.saved}, revision {studio.live.revision}")


def main():
    from playwright.sync_api import sync_playwright

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--scene", type=Path, default=HERE/"scene.json")
    cli.add_argument("--journal", type=Path)
    cli.add_argument("--out", type=Path, default=Path("work/voice/optics"))
    cli.add_argument("--browser", default=shutil.which("chromium"))
    checks = cli.add_mutually_exclusive_group()
    checks.add_argument("--tour", action="store_true", help="Also run the guided transfer via the UI")
    checks.add_argument("--tour-only", action="store_true", help="Run the UI without native optical comparisons")
    args = cli.parse_args()
    scene = json.loads(args.scene.read_text())
    start = time.monotonic()
    out = args.out/time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    with load(args.journal or args.scene.parent/scene["journal"]) as panel, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.browser, args=["--enable-unsafe-swiftshader"])
        for check in ([tour] if args.tour_only else [compare, tour] if args.tour else [compare]):
            with session(browser, panel, scene, out) as bench:
                check(*bench)
        browser.close()
    print(f"{time.monotonic()-start:.2f}s  {out}")


if __name__ == "__main__":
    main()
