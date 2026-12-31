"""Set short twisting marks across the track of a broader brush."""

from math import cos, radians, sin
from random import Random


class Fingers:
    def __init__(self, e, seed):
        self.e = e
        self.r = Random(seed)
        self.last = {}

    def __call__(self, at, *marks, weight=1, lean=0):
        """Each record locates a patch by hand, and directs the last sweep.

        A cooler half-tone at scant load, turn the wrist, break a lighter
        stroke over the first, then sweep across both with a different tuft.
        Lengths and widths are those of the patch, rather than the hairs.
        """
        r = self.r
        uniform = r.uniform
        m = self.e.mark
        for entry in marks:
            x, y, w, l, degrees, colors, *opt = entry
            x += at[0]
            y += at[1]
            c = colors.split()
            count = opt[0] if opt else len(c)
            direction = radians(degrees)
            u, v = cos(direction), sin(direction)
            for j in range(count):
                material = c[j % len(c)]
                fine = min(1, j / 3)
                family = r.choice(("h", "f", "h", "m")) if j == 0 else r.choice(
                    ("k","h","f","s","h","k","m") if j < 3 else ("s","f","h","k"))
                f = uniform(.88,1.04) if j == 0 else uniform(.38,.86) - .1 * fine
                tool = family + str(max(3, round(w * f * .91)))
                side = 0 if not j else w * uniform(-.37,.37)
                up = uniform(-.09,.09) if j == 0 else uniform(-.28,.28)
                px = x + up*l*u - v*side
                py = y + up*l*v + u*side
                da = radians(degrees + uniform(-6,6) + uniform(-21,21) * min(1,j))
                du, dv = cos(da), sin(da)
                dl = .5*l*uniform(.77,1.05)*(1 if not j else uniform(.52,.85)) * (1 if r.random()>.41 else -1)
                c1,c2 = uniform(-.18,.18)*w, uniform(-.08,.08)*w
                twist = uniform(-46,46)
                speed = uniform(36,108)
                thin = family in "sk"
                pressure = (uniform(.23,.58),uniform(.58,.84),uniform(.33,.76),uniform(.08,.44))
                old = self.last.get(tool)
                if (not old and tool in self.e.p.brushes or
                        old and sum(abs(x-y) for x,y in zip(bytes.fromhex(old),bytes.fromhex(material))) > 60):
                    self.e.p.wipe(tool, fraction=.91)
                self.last[tool] = material
                m(tool,material,
                  px-dl*du, py-dl*dv, px-c1*dv-.19*dl*du, py+c1*du-.19*dl*dv,
                  px+.28*dl*du-c2*dv, py+.28*dl*dv+c2*du, px+dl*du, py+dl*dv,
                  t=(twist, twist+uniform(-23,18), twist+uniform(-14,33)),
                  l=(lean+uniform(-.24,.23),lean+uniform(-.21,.21)), p=pressure,
                  b=(uniform(63,138) if thin else uniform(41,83))*weight, y=uniform(170,390),
                  d=uniform(.65,.97), m=uniform(.01,.19),tack=uniform(.01,.47),
                  s=uniform(.23,.62) if family!="k" else uniform(.53,1.19),
                  ms=max(14, abs(dl)*2*self.e.p.pitch_um*self.e.p.scale/speed))

