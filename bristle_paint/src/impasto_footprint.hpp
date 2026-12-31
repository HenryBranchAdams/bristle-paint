// Two-point Gauss integration of the translating contact during a hop.
// Each translated pressure tent still integrates exactly over cell faces.
struct SweptContact {
    struct Axis {
        Weights a, b;
        int lo, hi;
        Axis(float x, float dx, int n, float r)
            : a(x - dx * .2886751346f, n, r), b(x + dx * .2886751346f, n, r),
              lo(std::min(a.lo, b.lo)), hi(std::max(a.hi, b.hi)) {}
        static float value(const Weights &p, int i) {
            return i < p.lo || i >= p.hi ? 0 : p.area[i - p.lo];
        }
    };
    Axis u, v;
    int width;
    SweptContact(V2 c, V2 s, int w, int h, float r)
        : u(c.x, s.x, w, r), v(c.y, s.y, h, r), width(w) {}
    template <class F> void apply(const F &contact) const {
        for (int y = v.lo; y < v.hi; ++y) {
            float ya = Axis::value(v.a, y), yb = Axis::value(v.b, y);
            for (int x = u.lo; x < u.hi; ++x) {
                float z = .5f * (ya * Axis::value(u.a, x) + yb * Axis::value(u.b, x));
                if (z > 0)
                    contact(y * width + x, z);
            }
        }
    }
};

// A moving hair does not feel the initial film thickness for the entire
// hop. At local strain t the exposed depth is A + B exp(-t), where B is
// limited by reach. Integrate ramp(depth / 71) from 0 to s, splitting at
// saturation. The midpoint is better conditioned on a vanishing interval.
static float drag_integral(float z, float reach, float s, float removed) {
    float z0 = z / 71, z1 = (z - removed) / 71;
    if (z0 - z1 < 1.e-3f || s < 1.e-5f)
        return ramp(.5f * (z0 + z1));
    if (z1 >= 1)
        return 1;
    float a = (z - std::min(z, reach)) / 71;
    float u = std::min(1.f, z0) - a, v = z1 - a;
    float saturated = z0 > 1 ? std::log((z0 - a) / u) : 0;
    float first = u - v;
    float second = first * (u + v);
    float third = first * (u * u + u * v + v * v);
    return (saturated + (s - saturated) * ramp(a) + 6 * a * (1 - a) * first +
            1.5f * (1 - 2 * a) * second - (2.f / 3) * third) / s;
}
