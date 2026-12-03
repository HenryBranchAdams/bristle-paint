# Contributing

Use an issue to record the intended behavior and its verification. Keep generated files in `work/`.

```sh
python3 -m pip install 'jsonschema>=4.18,<5'
python3 -m unittest discover -s tests
mkdir -p work
c++ -std=c++17 -O2 tests/wet_rework.cpp -o work/wet-rework
work/wet-rework
```

Run the [FFrames](integrations/fframes/README.md) or [live viewer](integrations/web-viewer/README.md) checks when changing those paths. Record the base revision, the commands run, and their results in the review.
