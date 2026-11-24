# Bristle Paint

Start or resume a painting with `python3 paint.py serve work/painting.sqlite`. The opening reply includes a `discover` request. Send it to see the painting's tools and ask for examples in its own coordinates.

The simulator lives in `engine/`. The [evaluation runner](evaluation/README.md) compares changes with saved cases. Keep scratch journals and renders in `work/`. Some tracked files under `outputs/` are regression inputs.
