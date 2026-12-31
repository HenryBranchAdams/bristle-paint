import numpy as np
from pathlib import Path
from scipy.ndimage import gaussian_filter1d as blur
import sys

d = Path("work/impasto/trial/")
d.mkdir(parents=True, exist_ok=True)


def load(v, head, layer, steps):
    return np.load(d / f"sw{v}-{head}-{layer}-{steps}.npz")["z"]


def st(z):
    b = z[:, 9:-9]
    amp = b - blur(b, 7.33, axis=2)
    cross = b - blur(b, 7.33, axis=1)
    high = b - blur(b, 1.15, axis=1)
    dev = np.diff(b, axis=2)
    return [float(x) for x in (amp.std(), dev.std(), cross.std(), high.std(), np.median(b), np.max(b))]


def summary(v, n=5, which=None):
    if which is None:
        which = ["hog", "filbert", "scumble", "mop"]
    z = np.concatenate([load(v, head, lay, n) for head in which for lay in [0, 1]])
    a = st(z)
    print(v, n, *[round(k, 3) for k in a])


if __name__ == "__main__":
    for n in (0, 5):
        for v in sys.argv[1:]:
            summary(v, n)
