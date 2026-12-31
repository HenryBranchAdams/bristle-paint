// Spatially varying illumination. This solve is in material coordinates,
// before view projection, Fresnel exit, lens integration or specular light.
// R is a diagonal matrix of diffuse reflectance times surface area. The
// reflectance already includes lateral transfer under uniform illumination.
// L couples adjacent columns by their path lengths.
//
// The diffuse kernel R (R+L)^-1 R is reciprocal, nonnegative and has
// row sums R. Thus a white field reproduces the calibrated slab colors,
// and illuminating just one cell redistributes the same total return.
// For constant paint its transfer function is r/(1+length^2 k^2).
// Split out the zero-step (local) contribution so the primary ray still
// samples its own precise normal, shadow and pigment at subcell scales.
struct Scatter {
    struct Incident {
        V3 light, reflectance;
        float z, area;
    };
    struct Return {
        V3 local{1, 1, 1}, spread{};
    };
    int x0 = 0, y0 = 0, nx = 0, ny = 0;
    struct Allocation {
        V3 retained, spread, weight;
    };
    std::vector<Allocation> field;
    static float &channel(V3 &v, int c) { return c == 0 ? v.x : c == 1 ? v.y : v.z; }
    static float component(V3 v, int c) { return channel(v, c); }

    struct Operator {
        int nx, ny;
        struct Entry {
            float load, right, down, inv;
        };
        std::vector<Entry> a;
        std::vector<float> x, source;
        Operator(int width, int height) : nx(width), ny(height), a(nx * ny), x(nx * ny), source(nx * ny) {}
        float off(int i, int u, const float *v) const {
            return (u ? a[i - 1].right * v[i - 1] : 0) + (u + 1 < nx ? a[i].right * v[i + 1] : 0) +
                   (i >= nx ? a[i - nx].down * v[i - nx] : 0) +
                   (i + nx < nx * ny ? a[i].down * v[i + nx] : 0);
        }
        void build() {
            for (int j = 0; j < ny; j++)
                for (int u = 0; u < nx; u++) {
                    int i = j * nx + u;
                    auto &e = a[i];
                    e.inv =
                        1 / (e.load + (u ? a[i - 1].right : 0) + e.right + (j ? a[i - nx].down : 0) + e.down);
                }
        }
        double multiply(const std::vector<float> &v, std::vector<float> &out) const {
            double sum = 0;
            for (int j = 0; j < ny; j++)
                for (int u = 0; u < nx; u++) {
                    int i = j * nx + u;
                    // Accumulate differences to retain precision in nearly
                    // uniform regions where the lateral conductance is high.
                    float r = v[i], s = a[i].load * r;
                    if (u)
                        s += a[i - 1].right * (r - v[i - 1]);
                    if (u + 1 < nx)
                        s += a[i].right * (r - v[i + 1]);
                    if (j)
                        s += a[i - nx].down * (r - v[i - nx]);
                    if (j + 1 < ny)
                        s += a[i].down * (r - v[i + nx]);
                    out[i] = s;
                    sum += double(r) * s;
                }
            return sum;
        }
        // Diagonally preconditioned conjugate gradients.
        void solve() {
            build();
            int n = nx * ny;
            std::vector<float> p(n), residual(n), out(n);
            multiply(x, out);
            double r0 = 0, limit = 0;
            for (int i = 0; i < n; i++) {
                float r = residual[i] = source[i] - out[i];
                p[i] = a[i].inv * r;
                r0 += double(r) * p[i];
                limit += double(source[i]) * source[i] * a[i].inv;
            }
            limit = std::max(limit * 1e-12, 1e-28);
            for (int it = 0; it < 160 && r0 > limit; it++) {
                double d = multiply(p, out);
                if (!(d > 0))
                    break;
                float step = float(r0 / d);
                double r1 = 0;
                for (int i = 0; i < n; i++) {
                    x[i] += step * p[i];
                    float r = (residual[i] -= step * out[i]);
                    r1 += double(r) * r * a[i].inv;
                }
                float beta = float(r1 / r0);
                for (int i = 0; i < n; i++)
                    p[i] = a[i].inv * residual[i] + beta * p[i];
                r0 = r1;
            }
        }
    };
    template <class Read>
    void compute(const Plate &s, float scale, int x, int y, int w, int h, const Read &receive) {
        if (scale == 0 || s.paths.empty() || w < 1 || h < 1)
            return;
        x0 = x;
        y0 = y;
        nx = w;
        ny = h;
        field.resize(w * h);
        std::vector<Incident> incoming(w * h);
        render_rows(
            0, ny, nx,
            [&](int v) {
                for (int u = 0; u < nx; ++u)
                    incoming[v * nx + u] = receive(x + u, y + v);
            },
            256);
        std::atomic<bool> failed{false};
        auto solve = [&](int c) {
            try {
                Operator op(nx, ny);
                auto conductance = [&](int i, int u) {
                    auto &f = incoming[i];
                    float a = std::max(.0001f, std::abs(component(f.reflectance, c))) * f.area;
                    return a * sq(component(s.paths[u], c) * scale / s.pitch);
                };
                for (int v = 0; v < ny; v++)
                    for (int u = 0; u < nx; u++) {
                        int i = v * nx + u, m = (y + v) * s.w + x + u;
                        auto &f = incoming[i];
                        float a = conductance(i, m);
                        auto link = [&](int j, int k) {
                            float b = conductance(j, k);
                            return (2 * a * b) / (a + b + 1e-20f) / (1 + sq(f.z - incoming[j].z));
                        };
                        auto &row = op.a[i];
                        row.load = std::max(.0001f, std::abs(component(f.reflectance, c))) * f.area;
                        if (u + 1 < nx)
                            row.right = link(i + 1, m + 1);
                        if (v + 1 < ny)
                            row.down = link(i + nx, m + s.w);
                        op.source[i] = component(f.light, c) * f.area;
                        op.x[i] = op.source[i] / row.load;
                    }
                op.solve();
                for (int v = 0; v < ny; v++)
                    for (int u = 0; u < nx; u++) {
                        int i = v * nx + u;
                        auto &a = op.a[i];
                        float local = a.load * a.inv;
                        float weight = a.load / incoming[i].area;
                        channel(field[i].retained, c) = local * weight;
                        channel(field[i].weight, c) = weight;
                        channel(field[i].spread, c) = local * op.off(i, u, op.x.data()) / incoming[i].area;
                    }
            } catch (const std::bad_alloc &) {
                failed.store(true);
            }
        };
        if (nx * ny < 2097152)
            render_rows(0, 3, nx * ny, solve, 65536);
        else
            for (int i = 0; i < 3; i++)
                solve(i);
        if (failed.load())
            throw std::bad_alloc();
    }
    Return lookup(V2 p) const {
        if (field.empty())
            return {};
        float x = p.x - x0, y = p.y - y0;
        if (x < -.5f || y < -.5f || x > nx - .5f || y > ny - .5f)
            return {};
        x = std::clamp(x, 0.f, nx - 1.f);
        y = std::clamp(y, 0.f, ny - 1.f);
        int i = int(x), j = int(y);
        auto *a = &field[j * nx + i];
        auto *b = a + (j + 1 < ny ? nx : 0);
        int k = i + 1 < nx;
        // Interpolate the operator's local return with the same
        // reflectance weights used to transport its nonlocal part.
        auto lerp = [](const Allocation &a, const Allocation &b, float t) {
            return Allocation{mix(a.retained, b.retained, t), mix(a.spread, b.spread, t),
                              mix(a.weight, b.weight, t)};
        };
        auto m = lerp(lerp(a[0], a[k], x - i), lerp(b[0], b[k], x - i), y - j);
        V3 r = m.retained, d = m.weight;
        return {{r.x / d.x, r.y / d.y, r.z / d.z}, m.spread};
    }
};
