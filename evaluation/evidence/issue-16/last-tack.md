# Last Tack archived painting benchmark

Three serial repetitions per measured case on clean commit `a6a85c7ba18b4b02dbf5a1ca833bdb68901f2f98`. The [archive](last-tack.tar.gz) contains the v1 receipts, command logs, final painting PNG, 18-sample capture manifest and packed color/height fields. All artifact hashes were checked after extraction.

| Phase | Median seconds | MAD seconds |
| --- | ---: | ---: |
| context process | 0.10344 | 0.00836 |
| observe process | 15.05427 | 0.64494 |
| guarded fork process | 0.09803 | 0.00005 |
| fork | 0.02311 | 0.00188 |
| guarded continuation process | 14.68134 | 0.13884 |
| export | 0.10747 | 0.00361 |
| journal capture | 13.36322 | 0.08477 |
| study capture | 13.51267 | 0.15269 |

The source and guarded continuation both reached journal head `9aedc7f04bbeca90e38e1cd797b73711b87a487b2404c5fe40d89e6faa8f0101`. All three full-painting RGB hashes matched the upstream verification value `6b0a11cdc410b002842d185058f2806b80adabddd43addee8b811b35d84b1944`.

The journal and exported study reproduced the same ordered native RGB/height timeline `8d01e77b1fcc293428409cf9322223ef9aa6ae055b72aa463efcbbcfcf775bce` and identical packed bytes at every repetition. Capture covers revisions 29–32 of the 61-action painting.

Cloud reported `capability_skip` for the CPU video case. Unavailable: FFrames Cargo driver. The native capture and full journal lifecycle passed independently. The renderer command is ready for the Mac FFrames runtime. The CPU-render/encode interval, hardware GPU, multi-thousand-action replay and first-use compilation remain unmeasured on this host.

Run the three commands serially with fresh output directories. [Boundaries and prerequisites](../../performance.md#archived-last-tack-history)

```sh
python evaluation/evaluate.py run work/tack-life last-tack-lifecycle
python evaluation/evaluate.py run work/tack-capture last-tack-capture
python evaluation/evaluate.py run work/tack-video last-tack-video
```
