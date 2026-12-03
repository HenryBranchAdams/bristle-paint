# Live surface viewer

The viewer reads a running journal. It needs Node.js 20.19+ or 22.12+ to build and WebGL2 to view. [Native surface protocol](SURFACE.md)

```sh
npm --prefix integrations/web-viewer ci
npm --prefix integrations/web-viewer run build
mkdir -p work
python3 paint.py serve work/painting.sqlite --live-assets integrations/web-viewer/dist --context
```

Open the local URL printed by `serve`. The view updates as actions are accepted.

The default 600 × 300 panel fits the live viewer. For a larger canvas that exceeds
the capture or viewer budgets, pass `--live-crop X Y W H` to `serve`. For example,
on a 1024 × 1024 canvas, `--live-crop 0 0 772 772` shows the upper-left passage
at native resolution. The budgets count the capture halo and the viewer's geometry
border. They apply to native canvas and view dimensions independently of exported
movie resolution.

Run `npm --prefix integrations/web-viewer test` and `python3 -m unittest discover -s integrations/web-viewer/live` to check the viewer and its publication server.

Run `npm --prefix integrations/web-viewer run test:browser` after building. Set `CHROMIUM` to the browser executable if it is installed outside `/usr/bin/chromium`.
