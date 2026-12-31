// Dispersion of a supported viscous layer with a no-slip base. For
// k=wave number and u=k*depth, a small disturbance loses the fraction
//   1-exp[-dt*gamma*k/(2*mu)*(sinh(2u)-2u)/(cosh(2u)+1+2u^2)]
// of its amplitude. See Henle & Levine, cond-mat/0608134, Eqs. 15, 19.
// This goes from thin-film k^4 to half-space k, important for grooves
// finer than the thickness of the paint.
//
// Factor the finite-time response into curvature, pressure gradient,
// a positive mobility, and divergence. In lattice units the three
// derivatives together have symbol k^4. Fit the remaining mobility
// with a short multiscale stencil. Each scale gets the same symmetric
// filter before and after a depth- and yield-dependent face weight.
// Only material flux is filtered. No output image or pigment diffusion.
struct Stokes {
    static constexpr float gamma = 32000; // 32 mN/m in Pa um
    static constexpr float mu = 34;       // reference Pa s
    static constexpr int bands = 20, bins = 65;
    struct Stencil {
        int r;
        float a;
    };
    static constexpr Stencil stencil[bands] = {{0, 0},     {1, .071f}, {1, .099f}, {1, .21f},   {1, .25f},
                                               {1, .25f},  {2, .15f},  {2, .25f},  {4, .15f},   {4, .25f},
                                               {8, .15f},  {8, .25f},  {16, .15f}, {16, .25f},  {32, .15f},
                                               {32, .25f}, {64, .15f}, {64, .25f}, {128, .15f}, {128, .25f}};
    float response[bins + 1][bands]{};
    float penetration[bands]{};
    float time;
    explicit Stokes(float dt) : time(dt) {
        double variance = 0;
        for (int i = 0; i < bands; ++i) {
            auto [r, a] = stencil[i];
            variance += 2 * a * r * r;
            penetration[i] = std::sqrt(.18 + 2 * variance);
        }
        struct Mode {
            double k, transfer[bands];
        };
        std::vector<Mode> modes;
        for (int j = 0; j <= 55; j++)
            for (int d = 0; d < 4; d++) {
                double x = double(pi) * std::pow(.0016, j / 55.), y = x * std::tan(double(pi) * d / 12);
                double k = 2 * std::hypot(std::sin(x * .5), std::sin(y * .5));
                Mode m{k, {}};
                double t = k * k;
                for (int i = 0; i < bands; i++) {
                    auto [r, a] = stencil[i];
                    if (i < 5)
                        t *= 1 - a * k * k;
                    else
                        t *= (1 - 2 * a * (1 - std::cos(x * r))) * (1 - 2 * a * (1 - std::cos(y * r)));
                    m.transfer[i] = t * t;
                }
                modes.push_back(m);
            }
        // Minimize relative error over the frequency grid by nonnegative
        // least squares. Reuse the small table across viscosity substeps.
        for (int bin = 1; bin <= bins; ++bin) {
            double depth = std::exp2((bin - 33) * .25);
            double gram[bands][bands]{}, rhs[bands]{}, q[bands]{};
            for (auto &m : modes) {
                double u = m.k * depth;
                double g = u >= 14
                               ? 1
                               : (u < .001 ? (2. / 3) * u * u * u * (1 - 1.8 * u * u)
                                           : (std::sinh(2 * u) - 2 * u) / (std::cosh(2 * u) + 1 + 2 * u * u));
                double inv = -1 / std::expm1(-time * m.k * g);
                for (int i = 0; i < bands; i++) {
                    double b = m.transfer[i] * inv;
                    rhs[i] += b;
                    for (int j = 0; j <= i; j++)
                        gram[i][j] += b * inv * m.transfer[j];
                }
            }
            for (int i = 0; i < bands; i++)
                for (int j = 0; j < i; j++)
                    gram[j][i] = gram[i][j];
            for (int it = 0; it < 90; it++)
                for (int p = 0; p < bands; p++) {
                    int i = (it & 1) ? p : bands - 1 - p;
                    double d = rhs[i];
                    for (int j = 0; j < bands; j++)
                        d -= gram[i][j] * q[j];
                    q[i] = std::max(0., q[i] + 1.18 * d / gram[i][i]);
                }
            for (int i = 0; i < bands; i++)
                response[bin][i] = float(q[i]);
        }
    }
    struct Point {
        int bin;
        float weight;
        float wet;
        float yield;
    };
    Point mobilize(float depth, float yield) const {
        if (depth <= 0)
            return {};
        float x = std::clamp(33 + 4 * std::log2(depth), 1.f, float(bins));
        int b = std::min(bins - 1, int(x));
        return {b, x - b, depth, yield};
    }
    float conductance(int i, Point a) const {
        return mix(response[a.bin][i], response[a.bin + 1][i], a.weight);
    }
    float flow(int i, const Point &a, const Point &b, float force) const {
        const auto &src = force > 0 ? a : b;
        float extent = std::min(penetration[i], src.wet);
        if (extent <= 0)
            return 0;
        float pin = std::min(a.wet, b.wet) < .04f ? .31f : 0;
        float threshold = pin + src.yield / extent;
        if (std::abs(force) <= threshold)
            return 0;
        // Use the Bingham mobility of a sheared skin below a plug.
        float ratio = threshold / std::abs(force);
        float mobility = .5f * (conductance(i, a) + conductance(i, b));
        return force * mobility * sq(1 - ratio) * (1 + .5f * ratio);
    }
};

// The normal component of flux is odd across each wall. Pressure
// and tangential flux are even. This commutes with differencing a
// pressure field, including on a closed trough only one cell wide.
struct FilmGrid {
    int nx, ny;
    std::vector<Stokes::Point> data;
    std::vector<float> p;
    std::vector<V2> q, scratch;
    FilmGrid(int nx, int ny, int levels)
        : nx(nx), ny(ny), data(nx * ny), p(size_t(nx) * ny * levels), q(nx * ny), scratch(nx * ny) {}
    static int reflect(int x, int n) {
        if (unsigned(x) < unsigned(n))
            return x;
        x = x % (2 * n);
        if (x < 0)
            x += 2 * n;
        return x < n ? x : 2 * n - 1 - x;
    }
    template <typename Value> void sweep(Value *a, Value *b, Stokes::Stencil op, bool row) {
        int n = row ? nx : ny, stride = row ? 1 : nx, r = op.r;
        auto load = [&](int k, int j, int x) {
            int z = reflect(x, n);
            if constexpr (std::is_same_v<Value, float>)
                return a[k + (z - j) * stride];
            else {
                int end = reflect(x + 1, n);
                auto tangential = a[k + (z - j) * stride];
                auto normal = a[k + (std::min(z, end) - j) * stride] * float(end - z);
                return row ? V2{normal.x, tangential.y} : V2{tangential.x, normal.y};
            }
        };
        float f = op.a, g = 1 - 2 * op.a;
        for (int y = 0; y < ny; y++) {
            auto edge = [&](int x) {
                int j = row ? x : y, k = y * nx + x;
                b[k] = a[k] * g + (load(k, j, j - r) + load(k, j, j + r)) * f;
            };
            int left = row ? std::min(r, nx) : 0, right = row ? nx - r : nx;
            if (!row && (y < r || y >= ny - r))
                left = nx;
            int x = 0;
            for (; x < left; ++x)
                edge(x);
            for (; x < right; ++x) {
                int k = y * nx + x;
                b[k] = a[k] * g + (a[k - r * stride] + a[k + r * stride]) * f;
            }
            for (; x < nx; ++x)
                edge(x);
        }
    }
    // Four short-range stencils are functions of the lattice Laplacian.
    // At large wave numbers this avoids directional damping errors from
    // factorizing into independent horizontal and vertical convolutions.
    template <typename Value> void cross(Value *a, Value *b, float f) {
        for (int y = 0; y < ny; ++y)
            for (int x = 0; x < nx; ++x) {
                int i = y * nx + x;
                Value lr = (x == 0 ? a[i] : a[i - 1]) + (x + 1 == nx ? a[i] : a[i + 1]);
                Value ud = (y == 0 ? a[i] : a[i - nx]) + (y + 1 == ny ? a[i] : a[i + nx]);
                b[i] = a[i] * (1 - 4 * f) + (lr + ud) * f;
                if constexpr (std::is_same_v<Value, V2>) {
                    if (x == 0)
                        b[i].x -= a[i].x * f;
                    if (y == 0)
                        b[i].y -= a[i].y * f;
                    if (x + 1 == nx)
                        b[i].x = 0;
                    if (y + 1 == ny)
                        b[i].y = 0;
                }
            }
    }
    void run(const Stokes &s, int levels) {
        int n = nx * ny;
        std::vector<float> tmp(n);
        for (int b = 1; b < levels; b++) {
            auto *a = p.data() + size_t(b - 1) * n;
            if (b < 5) {
                cross(a, a + n, s.stencil[b].a);
                continue;
            }
            sweep(a, tmp.data(), s.stencil[b], true);
            sweep(tmp.data(), a + n, s.stencil[b], false);
        }
        for (int b = levels - 1; b >= 0; --b) {
            auto *z = p.data() + size_t(b) * n;
            for (int y = 0; y < ny; y++)
                for (int x = 0; x < nx; x++) {
                    int i = y * nx + x;
                    if (x < nx - 1)
                        q[i].x += s.flow(b, data[i], data[i + 1], z[i] - z[i + 1]);
                    if (y < ny - 1)
                        q[i].y += s.flow(b, data[i], data[i + nx], z[i] - z[i + nx]);
                }
            if (b > 0 && b < 5) {
                cross(q.data(), scratch.data(), s.stencil[b].a);
                q.swap(scratch);
            } else if (b) {
                sweep(q.data(), scratch.data(), s.stencil[b], false);
                sweep(scratch.data(), q.data(), s.stencil[b], true);
            }
        }
    }
};
