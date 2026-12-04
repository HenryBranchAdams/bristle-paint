# Live surface viewer

```sh
npm --prefix integrations/web-viewer ci
npm --prefix integrations/web-viewer run build
mkdir -p work
python3 paint.py serve work/painting.sqlite --live-assets integrations/web-viewer/dist --context
```

Open the URL printed by `serve` in a WebGL2 browser.
