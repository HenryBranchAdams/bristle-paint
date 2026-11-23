"""Exercise author-drawn curves before passing them to native stroke timing."""
from math import hypot
import unittest

from path_poses import cubic_centerline, timed_path


def approximate_distance(point, line):
    best = float("inf")
    for a, b in zip(line, line[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        fraction = ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy)
        fraction = min(1., max(0., fraction))
        best = min(best, hypot(point[0] - a[0] - fraction * dx, point[1] - a[1] - fraction * dy))
    return best


class CurvedPath(unittest.TestCase):
    def test_bounded_curve_keeps_endpoints_and_native_pressure_knots(self):
        controls = [(626, 324), (635, 326), (646, 317), (653, 308)]
        curve = cubic_centerline(controls, tolerance_px=.22)
        self.assertEqual((curve[0], curve[-1]), (controls[0], controls[-1]))
        self.assertGreater(len(curve), 2)
        for step in range(101):
            t = step / 100
            s = 1 - t
            weights = (s**3, 3*s*s*t, 3*s*t*t, t**3)
            point = tuple(sum(p[k] * r for p, r in zip(controls, weights)) for k in (0, 1))
            self.assertLessEqual(approximate_distance(point, curve), .22)
        poses = timed_path(curve, duration_ms=64, pressure=[(0, 0), (.18, .34), (1, 0)])
        self.assertEqual((poses[0][0], poses[-1][0]), (0, 64))
        self.assertEqual((poses[0][3], max(p[3] for p in poses), poses[-1][3]), (0, .34, 0))

    def test_collinear_return_is_not_flattened(self):
        curve = cubic_centerline([(0, 0), (80, 0), (80, 0), (20, 0)])
        self.assertGreater(max(x for x, _ in curve), 50)
        self.assertEqual(curve[-1], (20, 0))
        with self.assertRaises(ValueError):
            cubic_centerline([(3, 3)] * 4)


if __name__ == "__main__":
    unittest.main()
