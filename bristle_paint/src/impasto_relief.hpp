// Positive, partition-of-unity cubic splines reconstruct a continuous
// surface from cell volumes. Shadows, camera rays and derivatives use
// the same height field, including between samples.
struct Cubic {
    float a, b, c, d;
    static Cubic weights(float u) {
        float i = 1 - u;
        return {sq(i) * i / 6, (4 - 6 * u * u + 3 * u * u * u) / 6, (4 - 6 * i * i + 3 * i * i * i) / 6,
                sq(u) * u / 6};
    }
    static Cubic derivative(float u) {
        float i = 1 - u;
        return {-.5f * sq(i), 1.5f * sq(u) - 2 * u, 2 * i - 1.5f * sq(i), .5f * sq(u)};
    }
    float eval(const float *p) const { return a * p[0] + b * p[1] + c * p[2] + d * p[3]; }
};

struct Relief {
    int w, h, stride;
    float ceiling = 0, floor = 0;
    std::vector<float> z;
    struct Bound {
        int size, columns, rows;
        std::vector<float> high;
    };
    std::vector<Bound> pyramid;
    Relief(int w, int h) : w(w), h(h), stride(w + 4), z(size_t(w + 4) * (h + 4)) {}
    float &cell(int x, int y) { return z[(y + 2) * stride + x + 2]; }
    float cell(int x, int y) const { return z[(y + 2) * stride + x + 2]; }
    void prepare() {
        // Reflect two ghost cells at each edge, preserving volume.
        for (int y = -2; y < h + 2; ++y)
            for (int x = -2; x < w + 2; ++x) {
                auto mirror = [](int i, int n) {
                    return i < 0 ? std::min(n - 1, -1 - i) : i < n ? i : std::max(0, 2 * n - i - 1);
                };
                float q = cell(mirror(x, w), mirror(y, h));
                cell(x, y) = q;
                ceiling = std::max(ceiling, q);
                floor = std::min(floor, q);
            }
        // Bound each tile by the full support of its reconstruction.
        for (int size = 8;; size *= 4) {
            int cols = (w + size - 1) / size, rows = (h + size - 1) / size;
            Bound level{size, cols, rows, std::vector<float>(size_t(cols) * rows)};
            for (int y = 0; y < rows; ++y)
                for (int x = 0; x < cols; ++x) {
                    float m = floor;
                    if (pyramid.empty()) {
                        for (int v = y * size - 2; v < std::min(h + 2, (y + 1) * size + 2); ++v)
                            for (int u = x * size - 2; u < std::min(w + 2, (x + 1) * size + 2); ++u)
                                m = std::max(m, cell(u, v));
                    } else {
                        auto &b = pyramid.back();
                        for (int v = 4 * y; v < std::min(b.rows, 4 * y + 4); ++v)
                            for (int u = 4 * x; u < std::min(b.columns, 4 * x + 4); ++u)
                                m = std::max(m, b.high[v * b.columns + u]);
                    }
                    level.high[y * cols + x] = m;
                }
            pyramid.emplace_back(std::move(level));
            if (cols * rows <= 4)
                break;
        }
    }
    bool inside(float x, float y) const { return x >= -.5f && x < w - .5f && y >= -.5f && y < h - .5f; }
    float evaluate(float x, float y, V3 *normal = nullptr) const {
        int i = int(std::floor(x)), j = int(std::floor(y));
        auto u = Cubic::weights(x - i), v = Cubic::weights(y - j);
        const float *p = &z[(j + 1) * stride + i + 1];
        float row[4];
        for (int k = 0; k < 4; ++k)
            row[k] = u.eval(p + k * stride);
        if (normal) {
            auto dx = Cubic::derivative(x - i);
            float slopes[4];
            for (int k = 0; k < 4; ++k)
                slopes[k] = dx.eval(p + k * stride);
            *normal = normalize({-v.eval(slopes), -Cubic::derivative(y - j).eval(row), 1});
        }
        return v.eval(row);
    }
    float skip(V3 p, V3 dir) const {
        int ix = std::clamp(int(p.x + .5f), 0, w - 1), iy = std::clamp(int(p.y + .5f), 0, h - 1);
        float best = 0;
        for (const auto &b : pyramid) {
            int col = ix / b.size, row = iy / b.size;
            float max = b.high[row * b.columns + col];
            if (p.z <= max)
                break;
            auto end = [&](float x, float d, int n) {
                if (std::abs(d) < 1e-8f)
                    return 1e20f;
                return ((n + (d > 0)) * b.size - (x + .5f)) / d;
            };
            float exit = std::min(end(p.x, dir.x, col), end(p.y, dir.y, row));
            if (dir.z < 0)
                exit = std::min(exit, (p.z - max) / (-dir.z));
            best = std::max(best, exit);
        }
        return best;
    }
    bool visible(V3 origin, V3 delta) const {
        if (origin.z + delta.z * .62f >= ceiling)
            return true;
        float t = .62f;
        for (;;) {
            V3 p = origin + delta * t;
            if (p.z >= ceiling || !inside(p.x, p.y))
                return true;
            float jump = skip(p, delta);
            if (jump > .84f) {
                t += jump + .001f;
            } else {
                if (evaluate(p.x, p.y) > p.z + .002f)
                    return false;
                t += .84f;
            }
        }
    }
    // Enter the height slab from the viewer. Walk in horizontal
    // distance, so a grazing ray never leaps over a narrow ridge.
    bool hit(V2 &p, V3 view) const {
        float scale = std::max(std::abs(view.x), std::abs(view.y));
        if (scale < 1e-5f)
            return inside(p.x, p.y);
        V3 ray = view * (-1 / scale);
        float start = .0f, end = (ceiling - floor + .002f) / -ray.z;
        V3 from = {p.x + ceiling * view.x / view.z, p.y + ceiling * view.y / view.z, ceiling};
        auto clip = [&](float x, float dx, float n) {
            if (std::abs(dx) < 1e-7f)
                return x >= -.5f && x < n - .5f;
            float a = (-.5f - x) / dx, b = (n - .5f - x) / dx;
            start = std::max(start, std::min(a, b));
            end = std::min(end, std::max(a, b));
            return start <= end;
        };
        if (!clip(from.x, ray.x, w) || !clip(from.y, ray.y, h))
            return false;
        float lo = start;
        for (float t = start; t <= end + .43f;) {
            V3 pos = from + ray * std::min(t, end);
            pos.x = std::clamp(pos.x, -.5f, std::nextafter(w - .5f, -1.f));
            pos.y = std::clamp(pos.y, -.5f, std::nextafter(h - .5f, -1.f));
            if (pos.z <= evaluate(pos.x, pos.y)) {
                if (t == start && start > 0)
                    return false;
                float hi = std::min(t, end);
                for (int i = 0; i < 12 && hi - lo > .0004f; ++i) {
                    float u = .5f * (hi + lo);
                    V3 m = from + ray * u;
                    if (m.z <= evaluate(std::clamp(m.x, -.5f, w - .5f), std::clamp(m.y, -.5f, h - .5f)))
                        hi = u;
                    else
                        lo = u;
                }
                V3 result = from + ray * hi;
                p = {result.x, result.y};
                return inside(p.x, p.y);
            }
            if (t >= end)
                return false;
            lo = t;
            t = std::min(end, t + std::max(.42f, skip(pos, ray)));
        }
        return false;
    }
};
