"""Time equal-length strokes and plate crops with python -m experiments.impasto.studies.bench_detail."""

from statistics import median
from time import perf_counter

from bristle_paint import Impasto


def main():
    with Impasto(1024, 1024, tooth=0, grind_um=0, brushes={"b": 8}) as panel:
        # Exclude setup, undo and the first allocation from the median.
        for end in [(1010, 10), (717, 717)]:
            samples = []
            for _ in range(6):
                with panel.trial():
                    start = perf_counter()
                    panel.stroke((10, 10), end, pressure=0.75, color="#cc1122")
                    samples.append(perf_counter() - start)
            print(f"Stroke to {end} took {1000 * median(samples[1:]):.2f} ms")
        for crop in [(0, 0, 16, 16), None]:
            samples = []
            for _ in range(4):
                start = perf_counter()
                with panel.plate(crop):
                    samples.append(perf_counter() - start)
            print(f"Freeze {crop or 'full'} took {1000 * median(samples[1:]):.2f} ms")


if __name__ == "__main__":
    main()
