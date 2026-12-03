# Live surface viewer

The viewer reads a running journal. It needs Node.js 20.19+ or 22.12+ to build and WebGL2 to view. [Native surface protocol](SURFACE.md)

```sh
npm --prefix integrations/web-viewer ci
npm --prefix integrations/web-viewer run build
mkdir -p work
python3 paint.py serve work/painting.sqlite --live-assets integrations/web-viewer/dist --context
```

Open the local URL printed by `serve`. The view updates as actions are accepted.

Run `npm --prefix integrations/web-viewer test` and `python3 -m unittest discover -s integrations/web-viewer/live` to check the viewer and its publication server.

Run `npm --prefix integrations/web-viewer run test:browser` after building. Set `CHROMIUM` to the browser executable if it is installed outside `/usr/bin/chromium`.
