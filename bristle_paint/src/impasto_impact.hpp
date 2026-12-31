// Depth-averaged inertia of the lamella on impact. Positions are in
// local grid cells, velocities in impact speeds, height in diameters,
// time in D/U. Three-point B-splines transfer affine velocities
// (Jiang, Schroeder & Teran, JCP 2017, arXiv:1603.06188). Resolving
// only the spreading stage avoids stepping at acoustic time scales.
struct Impact {
    struct Weight {
        int base;
        float a[3];
        explicit Weight(float x) {
            base = int(std::floor(x - .5f));
            float t = x - (base + 1);
            a[0] = .5f * sq(.5f - t);
            a[1] = .75f - t * t;
            a[2] = .5f * sq(.5f + t);
        }
    };
    struct Packet {
        V2 p, u, dx{}, dy{};
        float h;
    };
    struct Cell {
        V2 u{}, motion{};
        float h = 0, bed = 0, p = 0;
        V2 delta{};
        bool sampled = false;
    };
    int n, w, origin;
    float spacing;
    std::vector<Packet> particles;
    std::vector<Cell> grid;
    std::vector<int> active;
    explicit Impact(float cells)
        : n(std::clamp(int(cells * .62f + 4), 6, 22)), w(8 * n + 11), origin(w / 2), spacing(cells / n),
          grid(size_t(w) * w) {
        // Quadrature over the projected volume of a sphere
        float sum = 0;
        int q = n + int(n * .6f);
        float step = .5f * n / q;
        for (int b = -q; b < q; b++)
            for (int a = -q; a < q; a++) {
                V2 v{(a + .5f) * step, (b + .5f) * step};
                float h2 = 1 - 4 * (v.x * v.x + v.y * v.y) / (n * n);
                if (h2 <= 0)
                    continue;
                float h = std::sqrt(h2);
                particles.push_back({V2{float(origin), float(origin)} + v, {}, {}, {}, h});
                sum += h;
            }
        for (auto &a : particles)
            a.h *= (pi / 6) * n * n / sum;
    }
    V2 position(int i) const { return V2{float(i % w - origin), float(i / w - origin)} * spacing; }
    template <class F> void stencil(Packet &a, F f) {
        Weight wx(a.p.x), wy(a.p.y);
        for (int b = 0; b < 3; b++)
            for (int c = 0; c < 3; c++) {
                int x = wx.base + c, y = wy.base + b;
                f(y * w + x, wx.a[c] * wy.a[b], x - a.p.x, y - a.p.y);
            }
    }
    void scatter() {
        for (int i : active) {
            auto &g = grid[i];
            g.h = 0;
            g.u = {};
        }
        active.clear();
        for (auto &a : particles)
            stencil(a, [&](int i, float weight, float x, float y) {
                float volume = weight * a.h;
                if (volume < 1e-12f)
                    return;
                auto &g = grid[i];
                if (g.h == 0)
                    active.push_back(i);
                g.h += volume;
                g.u = g.u + (a.u + a.dx * x + a.dy * y) * volume;
            });
    }
    void gather(float step) {
        for (auto &a : particles) {
            V2 u{}, dx{}, dy{};
            stencil(a, [&](int i, float weight, float x, float y) {
                V2 v = grid[i].u * weight;
                u = u + v;
                dx = dx + v * x;
                dy = dy + v * y;
            });
            a.u = u;
            a.dx = dx * 4;
            a.dy = dy * 4;
            a.p = a.p + u * step;
            float edge = w - 3.f;
            a.p = {std::clamp(a.p.x, 2.f, edge), std::clamp(a.p.y, 2.f, edge)};
        }
    }
    template <class Sample>
    void run(float diameter, V3 velocity, float density, float viscosity, float yield, float tension,
             Sample sample) {
        float speed = std::sqrt(dot(velocity, velocity));
        V3 direction = velocity * (1 / speed);
        float stress = density * speed * speed;
        float capillary = stress * diameter / tension;
        float wetting = capillary / (capillary + 3);
        float normal = direction.z * std::sqrt(wetting);
        float t = 0;
        for (auto &a : particles) {
            // At first contact part of the downward momentum has
            // already been redirected by the stagnation pressure.
            V2 d = a.p - V2{float(origin), float(origin)};
            a.u = V2{direction.x, direction.y} + d * (1.38f * normal / n);
            a.dx.x = a.dy.y = 1.38f * normal / n;
        }
        auto surface = [&](int i) {
            auto &g = grid[i];
            if (!g.sampled) {
                g.bed = sample(position(i));
                g.sampled = true;
            }
            return g.bed + g.h;
        };
        float dt = .29f / n;
        auto divergence = [&](int i) {
            float c = surface(i), p = 0;
            for (int j : {i - 1, i + 1, i - w, i + w}) {
                float slope = (c - surface(j)) * n;
                p += slope / std::sqrt(1 + slope * slope);
            }
            return p * n;
        };
        for (int k = 0; k < 8 * n; k++) {
            scatter();
            // The finite normal impulse pressurises the lamella,
            // losing its drive as the drop runs out of vertical head.
            float pressure = .73f * normal * normal * std::max(0.f, 1 - t * direction.z * .89f);
            // Finite-area surface energy. The curvature increment is
            // softened at wavelengths too short for an explicit step.
            float coeff = 1 / (capillary + sq(n * n * dt) * 2.1f);
            for (int i : active) {
                auto &g = grid[i];
                float smooth = divergence(i);
                float f = std::min(1.f, 21 * g.h);
                g.p = pressure * surface(i) + smooth * coeff * f;
                g.u = g.u * (1 / g.h);
                g.delta = {};
            }
            auto pressure_at = [&](int i) { return grid[i].h > 0 ? grid[i].p : pressure * surface(i); };
            float vmax = 0;
            for (int i : active) {
                auto &g = grid[i];
                V2 u = g.u;
                V2 gradient = {pressure_at(i + 1) - pressure_at(i - 1),
                               pressure_at(i + w) - pressure_at(i - w)};
                u = u - gradient * (.5f * n * dt);
                float speed2 = u.x * u.x + u.y * u.y;
                float q = std::sqrt(speed2);
                if (q < .0001f) {
                    g.u = {};
                    continue;
                }
                // Decelerate against the substrate. Integrate viscous
                // friction implicitly so thin edges can stick safely.
                float rate = 3 * speed * q / (diameter * g.h);
                float mu = viscosity / std::pow(1 + sq(.062f * rate), .39f);
                float drag = 3 * mu / (density * diameter * speed * g.h * g.h);
                float strength = yield / (stress * g.h);
                float loss = clamp(1 - strength * dt / q) / (1 + dt * drag);
                loss = std::min(loss, 1.61f / q);
                g.motion = g.motion + u * (n * dt * std::min(1.f, 8 * g.h) * (1.f - .61f * loss));
                g.u = u * loss;
                vmax = std::max(vmax, q * loss);
            }
            // Lateral shear across the thin front. Each edge transfers
            // equal and opposite momentum using its reduced mass.
            for (int i : active) {
                auto &g = grid[i];
                for (int j : {i + 1, i + w}) {
                    auto &b = grid[j];
                    if (b.h <= 0)
                        continue;
                    V2 d = g.u - b.u;
                    float rate = n * d.norm() * speed / diameter;
                    float mu = viscosity / std::pow(1 + sq(.062f * rate), .39f);
                    float k = dt * mu * n * n / (density * diameter * speed);
                    V2 force = d * (k / ((.5f + 4 * k) * (g.h + b.h)));
                    g.delta = g.delta - force * b.h;
                    b.delta = b.delta + force * g.h;
                }
            }
            for (int i : active)
                grid[i].u = grid[i].u + grid[i].delta;
            gather(n * dt);
            t += dt;
            if (vmax < .006f)
                break;
        }
        scatter();
    }
};
