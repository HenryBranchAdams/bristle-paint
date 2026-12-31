// Normal separation of a sticky head and a thin layer. For a uniform
// opening rate d(log H)/dt = e, the depth-averaged horizontal velocity
// satisfies div u = -e. In units of one grid cell and unit strain, take
// u = grad(suction). A free boundary is at atmospheric pressure. Finite
// slip and air entering through the hairs screen suction at large radii.
//
//    -div grad S + (1/L^2 + air) S = 1
//
// The field is cell centred, with a ghost ring at zero suction. Use
// cell area restriction and a linear prolongation on a V-cycle. Here
// the geometry is re-estimated during separation, so a warm start is
// inexpensive. A uniform disk without screening has S=(R^2-r^2)/4.
struct LiftField {
    struct Cell {
        float amount = 0, extra = 0, source = 0, p = 0;
        V2 velocity{};
    };
    int width, height, stride;
    std::vector<Cell> c;
    std::unique_ptr<LiftField> coarse;

    LiftField(int w, int h) : width(w), height(h), stride(w + 2), c(size_t(w + 2) * (h + 2)) {
        if (w > 7 && h > 7)
            coarse = std::make_unique<LiftField>((w + 1) / 2, (h + 1) / 2);
    }
    float ring(int i) const { return c[i - 1].p + c[i + 1].p + c[i - stride].p + c[i + stride].p; }
    void smooth(int passes) {
        for (int n = 0; n < passes; n++)
            for (int odd = 0; odd < 2; odd++)
                for (int y = 1; y <= height; y++) {
                    int r = y * stride;
                    for (int i = r + 1 + ((odd + y) & 1); i <= r + width; i += 2) {
                        auto &a = c[i];
                        a.p = (a.source + ring(i)) / (4 + a.extra);
                    }
                }
    }
    void cycle() {
        if (!coarse) {
            smooth(16);
            return;
        }
        smooth(3);
        LiftField &next = *coarse;
        for (auto &a : next.c)
            a = {};
        for (int y = 1; y <= height; y++)
            for (int x = 1; x <= width; x++) {
                int i = y * stride + x;
                auto &a = c[i], &b = next.c[((y + 1) / 2) * next.stride + (x + 1) / 2];
                b.extra += a.extra;
                b.source += a.source + ring(i) - (4 + a.extra) * a.p;
            }
        next.cycle();
        for (int y = 1; y <= height; y++)
            for (int x = 1; x <= width; x++) {
                int i = y * stride + x;
                int j = ((y + 1) / 2) * next.stride + (x + 1) / 2;
                int a = 1 - (x & 1) * 2, b = (1 - (y & 1) * 2) * next.stride;
                auto &d = next.c;
                c[i].p += (9 * d[j].p + 3 * (d[j + a].p + d[j + b].p) + d[j + a + b].p) / 16;
            }
        smooth(3);
    }
    void solve(float reach, int cycles = 2) {
        for (auto &a : c) {
            float fill = ramp((a.amount - .13f) / .74f);
            a.extra = 1 / sq(reach) + 5.4f * sq(1 - fill);
            a.source = fill;
            a.p *= fill;
        }
        for (int n = 0; n < cycles; n++)
            cycle();
        for (int y = 1; y <= height; y++)
            for (int x = 1; x <= width; x++) {
                int i = y * stride + x;
                c[i].velocity = {.5f * (c[i + 1].p - c[i - 1].p), .5f * (c[i + stride].p - c[i - stride].p)};
            }
    }
    template <class F> void weights(V2 at, const F &use) {
        float x = std::clamp(at.x, 1.f, float(width)), y = std::clamp(at.y, 1.f, float(height));
        int i = int(y) * stride + int(x);
        x -= int(x);
        y -= int(y);
        use(c[i], (1 - x) * (1 - y));
        use(c[i + 1], x * (1 - y));
        use(c[i + stride], (1 - x) * y);
        use(c[i + stride + 1], x * y);
    }
    void seed(V2 p, float area) {
        weights(p, [&](Cell &a, float f) { a.amount += area * f; });
    }
    V2 flow(V2 p) {
        V2 v{};
        weights(p, [&](const Cell &a, float f) { v = v + a.velocity * f; });
        return v;
    }
};
