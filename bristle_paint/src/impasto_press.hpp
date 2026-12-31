// Face-to-face transfer. In the common contact frame the second sheet
// faces down, so a mark crossing to it is reversed. Both beds are live.
// All transport below debits an existing wet stratum through Site::strip.
struct Press {
    Panel &a, &b;
    int x, y, w, h, bx, by;
    bool flip_y;
    float pitch, load, duration;
    V2 peel;
    struct Cell {
        float gap, wet, yield, contact, neck, delta;
        V2 velocity;
    };
    std::vector<Cell> cells;
    double squeezed = 0, drawn = 0, forward = 0, backward = 0, touched = 0;
    Press(Panel &a, Panel &b, int x, int y, int w, int h, int bx, int by, bool flip_y, float load, float ms,
          float angle)
        : a(a), b(b), x(x), y(y), w(w), h(h), bx(bx), by(by), flip_y(flip_y), pitch(a.pitch), load(load),
          duration(ms * .001f), peel{std::cos(angle), std::sin(angle)}, cells(size_t(w) * h) {}
    int canvas(int i) const { return (y + i / w) * a.w + x + i % w; }
    int sheet(int i) const {
        if (flip_y)
            return (by + h - 1 - i / w) * b.w + bx + i % w;
        return (by + i / w) * b.w + bx + w - 1 - i % w;
    }
    static Site read(const Panel &p, int i) { return p.bed[i]; }
    static float solid(const Site &c) { return c.ground + c.dry; }
    static void mark(Panel &p, int i) {
        p.dirty.include(i % p.w, i / p.w);
        p.bed[i].last_shear = p.elapsed;
    }
    void refresh(int i) {
        Site l = read(a, canvas(i)), r = read(b, sheet(i));
        auto &c = cells[i];
        c.wet = l.wet() + r.wet();
        c.yield = c.wet > 0 ? (a.resistance(l) * l.wet() + b.resistance(r) * r.wet()) / c.wet : 0;
    }

    // A pressure-controlled pad seats on the sum of the two reliefs.
    // Solve for its nominal plane, then drape over solid obstacles
    // with bounded slope. An explicit spacer instead sets the plane.
    float seat(float gap) {
        float peak = 0;
        for (int i = 0; i < w * h; i++) {
            refresh(i);
            float z = solid(read(a, canvas(i))) + solid(read(b, sheet(i)));
            cells[i].gap = z;
            peak = std::max(peak, z + cells[i].wet);
        }
        if (gap < 0) {
            double target = 132. * load * load * cells.size();
            float lo = 0, hi = peak;
            for (int it = 0; it < 20; it++) {
                float mid = (lo + hi) * .5f;
                double total = 0;
                for (const auto &c : cells)
                    total += std::max(0.f, c.gap + c.wet - mid);
                if (total < target)
                    hi = mid;
                else
                    lo = mid;
            }
            gap = (lo + hi) * .5f;
        }
        // During seating, neck temporarily holds the local solid height.
        for (auto &c : cells) {
            c.neck = c.gap;
            c.gap = std::max(gap, c.gap);
        }
        float bend = pitch * (.19f + .40f * load);
        for (int axis = 0; axis < 2; axis++) {
            int stride = axis ? w : 1, count = axis ? h : w;
            for (int j = 0; j < (axis ? w : h); j++) {
                int first = axis ? j : j * w;
                for (int k = 1; k < count; k++) {
                    int i = first + k * stride;
                    cells[i].gap = std::max(cells[i].gap, cells[i - stride].gap - bend);
                }
                for (int k = count - 2; k >= 0; k--) {
                    int i = first + k * stride;
                    cells[i].gap = std::max(cells[i].gap, cells[i + stride].gap - bend);
                }
            }
        }
        for (auto &c : cells) {
            c.gap = std::max(.5f, c.gap - c.neck);
            c.neck = 0;
        }
        return gap;
    }

    // A yielded channel between two plates has mobility proportional
    // to gap cubed. Use a regularized Bingham threshold for arrest.
    // In one axis q_i is the depth of oil crossing the face to i+1.
    // The implicitly compressed depth is y_i = h_i - gap_i + q_{i-1} - q_i.
    // Positive y is supported by the compliant pad (stiffness K).
    // Minimize the convex incremental work, divided by K,
    //   sum [ max(y,0)^2 / 2 + q^2 / (2D) + T sqrt(q^2 + e^2) ].
    // The Hessian is tridiagonal even for a stroke many cells deep.
    // Neither yield nor the length travelled depends on a pixel count.
    struct Face {
        double depth, inv, threshold, q, step, upper;
    };
    std::vector<Face> line;
    void solve(int n) {
        double eps = 2.8 / pitch;
        auto work = [&](double scale) {
            double f = 0, prev = 0;
            for (int j = 0; j < n; j++) {
                const auto &s = line[j];
                double q = s.q + scale * s.step;
                double y = std::max(0., s.depth + prev - q);
                f += .5 * (y * y + s.inv * q * q) + s.threshold * std::sqrt(q * q + eps * eps);
                prev = q;
            }
            return f;
        };
        double initial = work(0);
        for (int pass = 0; pass < 10; pass++) {
            double left = line[0].depth - line[0].q;
            double c = 0, r = 0;
            for (int i = 0; i + 1 < n; i++) {
                auto &s = line[i];
                double right = line[i + 1].depth + s.q - line[i + 1].q;
                double x = s.q * s.q + eps * eps;
                double yield = s.threshold / std::sqrt(x);
                double rhs = std::max(0., left) - std::max(0., right) - (s.inv + yield) * s.q;
                double ll = left > 0, rr = right > 0;
                double diag = s.inv + yield * eps * eps / x + ll * (1 - c) + rr;
                r = s.step = (rhs + ll * r) / diag;
                c = s.upper = rr / diag;
                left = right;
            }
            double delta = 0;
            for (int i = n - 2; i >= 0; i--) {
                auto &s = line[i];
                s.step += s.upper * line[i + 1].step;
                delta = std::max(delta, std::abs(s.step));
            }
            if (delta < 1e-5)
                break;
            double scale = 1, cost = work(scale);
            while (cost > initial && scale > .0005)
                cost = work(scale *= .5);
            if (cost >= initial)
                break;
            for (int i = 0; i + 1 < n; i++)
                line[i].q += scale * line[i].step;
            initial = cost;
        }
    }
    static double slide(Panel &p, int from, int to, float amount) {
        if (amount <= 0)
            return 0;
        Oil moved = p.bed[from].strip(p.store, amount);
        if (moved.h() <= 0)
            return 0;
        Site &dest = p.bed[to];
        dest.open(p.store, p.stroke);
        dest.top.add(moved);
        mark(p, from);
        mark(p, to);
        p.moved += moved.h();
        return moved.h();
    }
    double move(int from, int to, float q) {
        if (q <= 1e-5f)
            return 0;
        int i = canvas(from), j = sheet(from);
        float v = read(a, i).wet(), u = read(b, j).wet();
        if (v + u <= 0)
            return 0;
        float f = std::min(1.f, q / (v + u));
        return slide(a, i, canvas(to), f * v) + slide(b, j, sheet(to), f * u);
    }
    void squeeze(bool vertical, float dt) {
        int stride = vertical ? w : 1, n = vertical ? h : w;
        if (n < 2)
            return;
        line.resize(n);
        // Effective stiffness in Pa/µm, and depth of the moving part of
        // the wedge during compression. Pad and wetting constants here
        // are estimates, not measured rheograms of the tube paints.
        float stiffness = 17 + 94 * load;
        auto slit = [](const Cell &c) {
            return std::min(c.wet, c.gap + .35f * std::max(0.f, c.wet - c.gap));
        };
        for (int row = 0; row < (vertical ? w : h); ++row) {
            int first = vertical ? row : row * w;
            bool loaded = false;
            for (int j = 0; j < n; ++j) {
                const auto &c = cells[first + j * stride];
                line[j] = {double(c.wet - c.gap), 0, 0, 0, 0, 0};
                loaded |= c.wet > c.gap;
            }
            if (!loaded)
                continue;
            for (int j = 0; j + 1 < n; j++) {
                const auto &c = cells[first + j * stride], &d = cells[first + (j + 1) * stride];
                float lo = std::min(slit(c), slit(d)), hi = std::max(slit(c), slit(d));
                float depth = std::clamp(.65f * hi + .35f * lo, .1f, 450.f);
                float resistance = (c.yield * c.wet + d.yield * d.wet) / std::max(.01f, c.wet + d.wet);
                double mobility = stiffness * dt * depth * sq(depth) / (12 * a.viscosity * sq(pitch));
                line[j].inv = 1 / std::clamp(mobility, 1e-9, 1e6);
                line[j].threshold = 2 * resistance * pitch / (depth * stiffness);
            }
            solve(n);
            // Follow a signed flux in travel order. Oil received on one
            // face can fund an outgoing flux several cells downstream.
            for (int j = 0; j + 1 < n; j++)
                if (line[j].q > 0)
                    squeezed += move(first + j * stride, first + (j + 1) * stride, float(line[j].q));
            for (int j = n - 2; j >= 0; j--)
                if (line[j].q < 0)
                    squeezed += move(first + (j + 1) * stride, first + j * stride, -float(line[j].q));
        }
        for (int i = 0; i < w * h; i++)
            refresh(i);
    }

    void contact() {
        float wetting = ramp(load / .16f) * (1 - std::exp(-duration / .047f));
        for (auto &c : cells) {
            float over = c.wet - c.gap;
            if (over > 0) {
                float adhesion = wetting * (1 - std::exp(-over / (3.8f + .0035f * c.yield)));
                c.contact = std::max(c.contact, adhesion);
            }
        }
    }

    // A receding air front draws still-connected ligaments towards the
    // sealed interior. Follow contact area through an opening strain,
    // re-solving suction as the necks thin. Flow is confined to touched
    // cells. A rolling lift also pulls the ligaments along the peel.
    void separate() {
        int step = std::max(1, int(std::round(31 / pitch)));
        int nx = (w + step - 1) / step, ny = (h + step - 1) / step;
        LiftField field(nx, ny);
        double bridge = 0, mass = 0;
        for (auto &c : cells) {
            c.neck = c.contact;
            bridge += c.neck;
            mass += c.neck * c.wet;
        }
        if (bridge <= 0)
            return;
        float radius = std::clamp(float(2 * mass / bridge), 95.f, 610.f);
        constexpr float strain = .17f;
        for (int pass = 0; pass < 6; pass++) {
            for (auto &s : field.c)
                s.amount = 0;
            for (int i = 0; i < w * h; ++i) {
                int k = (i / w / step + 1) * field.stride + i % w / step + 1;
                field.c[k].amount += cells[i].neck / sq(float(step));
            }
            field.solve(std::max(1.f, radius / (pitch * step)), pass ? 1 : 2);
            for (int i = 0; i < w * h; ++i) {
                Cell &c = cells[i];
                if (c.contact <= 0)
                    continue;
                V2 pos{.5f + (i % w + .5f) / step, .5f + (i / w + .5f) / step};
                V2 flow = field.flow(pos) * float(step);
                float pin = 1 / (1 + c.yield / 700);
                float pull = std::min(220.f, c.wet) * .82f / pitch;
                c.velocity = (flow + peel * pull) * (pin * strain);
                c.delta = 0;
            }
            auto flux = [&](int i, int j, float v) {
                if (v < 0)
                    std::swap(i, j);
                Cell &c = cells[i], &d = cells[j];
                if (c.neck <= 0 || d.neck <= 0)
                    return;
                float q = std::min(.21f, std::abs(v)) * c.neck * ramp(d.neck * 6);
                drawn += move(i, j, q * c.wet * .58f);
                c.delta -= q;
                d.delta += q;
            };
            for (int i = 0; i < w * h; ++i) {
                Cell &c = cells[i];
                if (c.neck <= 0)
                    continue;
                if (i % w + 1 < w)
                    flux(i, i + 1, .5f * (c.velocity.x + cells[i + 1].velocity.x));
                if (i + w < w * h)
                    flux(i, i + w, .5f * (c.velocity.y + cells[i + w].velocity.y));
            }
            for (int i = 0; i < w * h; ++i) {
                auto &c = cells[i];
                if (c.contact > 0) {
                    c.neck = clamp((c.neck + c.delta) * std::exp(-strain));
                    refresh(i);
                }
            }
        }
    }

    // Withdraw successive strata from the face, then attach them in
    // arrival order on the facing sheet. A black glaze on white can
    // thus be buried *under* the white in the print.
    static float lift(Panel &p, int i, float depth, std::vector<Oil> &out) {
        out.clear();
        if (depth <= 0)
            return 0;
        auto &c = p.bed[i];
        float total = 0;
        while (total < depth && c.wet() > 0) {
            float top = c.top.h() > 0 ? c.top.h() : p.store[c.head].oil.h();
            Oil m = c.strip(p.store, std::min(top, depth - total));
            if (m.h() <= 0)
                break;
            total += m.h();
            out.push_back(m);
        }
        if (total > 0) {
            mark(p, i);
            p.moved += total;
        }
        return total;
    }
    static void receive(Panel &p, int i, const std::vector<Oil> &paint) {
        for (const auto &m : paint) {
            auto &c = p.bed[i];
            c.mark = 0;
            c.open(p.store, p.stroke);
            c.top = m;
            mark(p, i);
        }
    }
    void split() {
        std::vector<Oil> ab, ba;
        for (int i = 0; i < w * h; ++i) {
            auto &c = cells[i];
            if (c.contact <= 0 || c.wet <= 0)
                continue;
            int u = canvas(i), v = sheet(i);
            Site l = read(a, u), r = read(b, v);
            // Cohesive fracture of a connected film near its midplane.
            // Pinned pigment remains on each support. A small amount
            // of interfacial paint trades places even for equal films.
            float split = .425f + .065f * c.neck;
            float share = .17f * std::min(l.wet(), r.wet()) * (.36f + .64f * c.neck);
            float delta = split * (l.wet() - r.wet());
            float qa = c.contact * (std::max(0.f, delta) + share);
            float qb = c.contact * (std::max(0.f, -delta) + share);
            forward += lift(a, u, qa, ab);
            backward += lift(b, v, qb, ba);
            receive(a, u, ba);
            receive(b, v, ab);
            touched += c.contact;
        }
    }
    void run(float spacer, double *out) {
        a.dirty = b.dirty = {};
        a.elapsed += duration;
        b.elapsed = a.elapsed;
        float gap = seat(spacer);
        if (load > 0) {
            ++a.stroke;
            if (&a != &b)
                ++b.stroke;
            // Most lateral escape takes place during closing, while
            // ridges still prop the sheet off the ground. Resolve two
            // separations along the approach rather than applying the
            // low final-gap mobility to the entire press.
            double excess = 0, moment = 0;
            for (const auto &c : cells) {
                double over = std::max(0.f, c.wet - c.gap);
                excess += over;
                moment += over * over;
            }
            float travel = excess > 0 ? std::min(160.f, float(.51 * moment / excess)) : 0;
            for (auto &c : cells)
                c.gap += travel;
            contact();
            squeeze(false, .36f * duration);
            squeeze(true, .36f * duration);
            for (auto &c : cells)
                c.gap -= travel;
            contact();
            squeeze(true, .64f * duration);
            squeeze(false, .64f * duration);
            contact();
            separate();
            split();
        }
        out[0] = forward;
        out[1] = backward;
        out[2] = touched;
        out[3] = gap;
        out[4] = squeezed;
        out[5] = drawn;
    }
};
