import numpy as np
from scipy.optimize import minimize
import sys


def base(t, k):
    return np.stack(
        [t * t * (1 - t) ** 2 * (2 * t - 1) ** n for n in range(k)] + [t * t * (3 - 2 * t), t * t * 0.25], axis=1
    )


def coeff(t, k):
    a = base(1 - t, k)
    b = base(t, k)
    l = b - 2 * a
    l[:, -1] += 1 - t
    return np.vstack([l, a])


def kernel(k=3):
    n = 514
    p = (np.arange(n) + 0.5) / n
    f = np.arange(0.0, 4, 0.0025)
    phi = 2 * np.cos(2 * np.pi * f[:, None] * np.r_[p, 1 + p][None, :]) @ coeff(p, k) / n

    def solve(minresp, edge=0, even=False):
        def eval(c):
            return phi @ np.r_[c, 1]

        def energy(c):
            val = eval(c)
            loss = 0.7 * np.sum((val[f > 0.5]) ** 2) + 0.012 * np.sum((val[f > 0.5] * f[f > 0.5]) ** 2)
            for s in range(1, 5):
                g = f - s
                weight = np.sinc(g) ** 4 * np.abs(g) * 5.41
                loss += np.sum((val * weight) ** 2)
            return loss

        B = coeff(p, k)
        L = np.r_[p, 1 + p]
        cons = [
            {"type": "ineq", "fun": lambda c: eval(c)[100] - minresp},
            {"type": "ineq", "fun": lambda c: 0.56 - (0.5 + 2 * c[-1])},
        ]
        if even:
            cons.append({"type": "eq", "fun": lambda c: c[-1]})
        init = np.zeros(k + 1)
        res = minimize(energy, init, method="SLSQP", constraints=cons, tol=1e-11)
        c = res.x
        u = B @ np.r_[c, 1]
        H = eval(c)
        g = np.sum(H[f > 0.5] ** 2) / np.sum(H**2)
        print(
            "radius",
            np.round(c, 5),
            "min",
            round(u.min(), 5),
            "response",
            np.round(H[40:271:40], 3),
            "loss",
            round(res.fun, 4),
            "alias",
            round(g, 6),
        )

    for v in [0.1, 0.42, 0.46, 0.49, 0.52, 0.54, 0.57, 0.6, 0.66, 0.725]:
        solve(v)


if __name__ == "__main__":
    for k in [1, 2, 3]:
        kernel(k)
