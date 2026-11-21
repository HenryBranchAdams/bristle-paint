# Replay the blue crossing

Both studies reconstruct the wet horizontal donor before the diagonal receiving stroke. They contain the full ground scan, brush state inputs, seed and timed poses. The softer version changes the final 35 pressure samples. The handle follows the same 121 positions, times and angles in both versions.

From the extracted replay package, run either command using Python 3 and a C++17 compiler.

```sh
python3 agent/paint.py render original-lift.json original.png
python3 agent/paint.py render softer-lift.json softer.png
```

To try another pressure edit, duplicate `softer-lift.json` and edit pressure in the final action’s points. Each point in this study contains milliseconds, x, y, normalized pressure and angle in degrees, in that order. The two small `*-stroke.json` files contain just the receiving gestures. The workspace also retains the shared journal immediately before the crossing so the next trial can fork from that wet stripe.
