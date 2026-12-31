from easel import *
import numpy as np

# A 12 x 8 mm area. All six paths cross, final two strokes share the same lateral edge.
e = Easel(320, 224, paper="ac8f74", pitch=40, tooth=0.84, seed=17)
M = e.mark
M(190, "223638 40565b 354042", -61, 164, 116, 109, 417, 59, P=(0.76, 0.88, 0.57), b=92, y=112, t=(-27, 26))
M(104, "24505a 383b37", 403, 144, 153, 198, -54, 253, b=95, y=123)
e.dry()
M(
    63,
    "9c210f c55319 e88920",
    75,
    217,
    90,
    139,
    117,
    92,
    187,
    64,
    281,
    74,
    P=(0.3, 0.82, 0.9, 0.25),
    b=235,
    y=418,
    l=(-0.17, 0.02, -0.32),
    t=(-16, 45, -32),
)
M(
    "k46",
    "eead39 ffee94",
    131,
    73,
    188,
    59,
    231,
    64,
    296,
    97,
    b=228,
    y=380,
    P=(0.56, 0.71, 0.15),
    t=(-22, 46),
    l=(0.31, -0.38),
)
M(
    "f46",
    "!fff5c8 faecbc",
    201,
    65,
    176,
    83,
    153,
    116,
    155,
    155,
    b=396,
    y=416,
    P=(0.44, 0.88, 0.17),
    l=-0.4,
    t=(26, 68, -8),
    shear=0.23,
)
M(
    "k24",
    "!fff8e3 ffecc4",
    207,
    56,
    171,
    99,
    164,
    119,
    b=392,
    y=628,
    P=(0.68, 0.7, 0.19),
    t=(-17, -52),
    l=(0.22, -0.31),
    shear=0.2,
)
print("time", round(perf_counter() - e.t, 2), "imbalance", e.p.stats()["balance_error"])
z = np.array(e.p.surface()).reshape(e.p.height, e.p.width)
dx = e.p.pitch_um
s = np.hypot(*np.gradient(z, dx))
print(
    "height",
    np.round(np.percentile(z, [50, 90, 99, 100]), 1),
    "slope",
    np.round(np.percentile(s, [50, 90, 99, 100]), 3),
)
np.save(str(e.out) + ".npy", z)
plate = e.p.plate(spectral="save" in sys.argv)
if "save" in sys.argv:
    plate.save(str(e.out) + ".plate")
e.p.close()
for name, d in [
    ("a", dict(tilt=47, bearing=18, azimuth=264, elevation=32, radius=15, fill=0.43)),
    ("b", dict(azimuth=221, elevation=39, radius=18, fill=0.39, tilt=0)),
    ("c", dict(azimuth=55, elevation=19, radius=14, fill=0.39, tilt=53, bearing=80)),
]:
    plate.render(
        str(e.out) + "-" + name + ".png",
        crop=tuple(a * e.scale for a in (49, 14, 225, 163)),
        size=(862, 625),
        samples=18,
        gloss=0.62,
        **d,
    )
