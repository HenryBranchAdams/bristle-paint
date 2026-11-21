// Included after Cell in the bristle kernel. The clock is in seconds, lateral
// distances in material units, and the film is stored as paint per unit area.
struct RidgeFlow {
    struct Node {
        double pressure = 0, east = 0, south = 0;
        double lower = 0, upper = 0, outflow_scale = 1;
        double wet() const { return lower + upper; }
    };
    // Extensive quantities for an upwind update. The mobile and stationary
    // fractions keep their inventory when differently aged coats meet.
    struct Mixture {
        double amount = 0, wet = 0, film = 0, red = 0, green = 0, blue = 0, tag = 0;
        void add(const Paint &p, float film_depth, double q, double mobile_part) {
            if (q <= 0 || p.amount <= 0)
                return;
            amount += q;
            wet += mobile_part;
            film += q * std::clamp(double(film_depth) / p.amount, 0., 1.);
            red += q * p.color.r;
            green += q * p.color.g;
            blue += q * p.color.b;
            tag += q * p.color.tracer;
        }
        void store(Paint &p, double &roundoff, float &thin, float &at, double time, double lifetime) const {
            if (amount <= 0) {
                p = {};
                roundoff = 0;
                thin = 0;
                at = 0;
                return;
            }
            p.amount = float(amount);
            roundoff = amount - p.amount;
            p.color = {float(red / amount), float(green / amount), float(blue / amount),
                       float(std::clamp(tag / amount, 0., 1.))};
            thin = float(std::min(film, amount));
            at = timestamp(amount, wet, time, lifetime);
        }
    };
    int w = 0, h = 0, x0 = 0, y0 = 0, x1 = -1, y1 = -1;
    double dx = 1, coefficient = 0, yield = 0, time = 0, moved = 0;
    double ground_to_depth = 0;
    uint64_t steps = 0, limited_donors = 0;
    std::vector<Node> nodes;
    std::vector<Cell> rows[2];

    bool enabled() const { return coefficient > 0; }
    void configure(int width, int height, double pitch, double rate, double threshold) {
        w = width;
        h = height;
        dx = pitch;
        coefficient = rate;
        yield = threshold;
        x0 = w;
        y0 = h;
        nodes.resize(size_t(w) * h);
        for (auto &row : rows)
            row.resize(w);
    }
    void mark(int x, int y) {
        if (enabled()) {
            x0 = std::min(x0, x);
            x1 = std::max(x1, x);
            y0 = std::min(y0, y);
            y1 = std::max(y1, y);
        }
    }
    static double mobile(double q, double at, double now, double lifetime) {
        if (q <= 0)
            return 0;
        double age = std::max(0., (now - at) / lifetime);
        return age >= 12. ? 0. : q * std::exp(-age);
    }
    static float timestamp(double q, double available, double now, double lifetime) {
        if (available <= 0)
            return float(now - 13. * lifetime);
        return float(now + lifetime * std::log(std::min(1., available / q)));
    }
    size_t index(int x, int y) const { return size_t(y) * w + x; }
    static double lower(const Cell &c) { return double(c.exposed.amount) + c.exposed_roundoff; }
    static double upper(const Cell &c) { return double(c.pass.amount) + c.pass_roundoff; }
    static double height(const Cell &c) { return double(c.bound) + lower(c) + upper(c); }
    double free_surface(const Cell &c) const { return height(c) + c.ground_um * ground_to_depth; }

    double prepare(const std::vector<Cell> &canvas, double lifetime) {
        double peak = 0;
        // One extra pressure cell is needed for the transverse stress at a face.
        for (int y = std::max(0, y0 - 1); y <= std::min(h - 1, y1 + 1); ++y) {
            for (int x = std::max(0, x0 - 1); x <= std::min(w - 1, x1 + 1); ++x) {
                size_t i = index(x, y);
                const Cell &c = canvas[i];
                Node &n = nodes[i];
                n.pressure = (4 * free_surface(c) - free_surface(canvas[x > 0 ? i - 1 : i]) -
                              free_surface(canvas[x + 1 < w ? i + 1 : i]) -
                              free_surface(canvas[y > 0 ? i - w : i]) -
                              free_surface(canvas[y + 1 < h ? i + w : i])) / (dx * dx);
                n.lower = mobile(lower(c), c.exposed_at, time, lifetime);
                n.upper = mobile(upper(c), c.pass_at, time, lifetime);
                peak = std::max(peak, n.wet());
            }
        }
        return peak;
    }
    double face(double wet, double other_wet, double normal, double transverse) const {
        if (wet <= 0 || other_wet <= 0 || normal == 0)
            return 0;
        double mean = .5 * (wet + other_wet);
        double drive = std::hypot(normal, transverse);
        double stress = mean * drive;
        if (stress <= yield)
            return 0;
        double b = yield / stress;
        return coefficient * mean * mean * mean * normal * (1 - b) * (1 - b) * (1 + .5 * b);
    }
    bool faces() {
        bool any = false;
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                size_t i = index(x, y);
                Node &n = nodes[i];
                n.east = n.south = 0;
                if (n.wet() <= 0)
                    continue;
                auto gx = [&](size_t j) {
                    return (nodes[x > 0 ? j - 1 : j].pressure - nodes[x + 1 < w ? j + 1 : j].pressure) / (2 * dx);
                };
                auto gy = [&](size_t j) {
                    return (nodes[y > 0 ? j - w : j].pressure - nodes[y + 1 < h ? j + w : j].pressure) / (2 * dx);
                };
                if (x < x1 && nodes[i + 1].wet() > 0)
                    n.east = face(n.wet(), nodes[i + 1].wet(), (n.pressure - nodes[i + 1].pressure) / dx,
                                  .5 * (gy(i) + gy(i + 1)));
                if (y < y1 && nodes[i + w].wet() > 0)
                    n.south = face(n.wet(), nodes[i + w].wet(), (n.pressure - nodes[i + w].pressure) / dx,
                                   .5 * (gx(i) + gx(i + w)));
                any = any || n.east != 0 || n.south != 0;
            }
        }
        return any;
    }
    void limit_outflow(double dt) {
        // Each draining cell has one available inventory for all outgoing faces.
        // Apply its common factor on the shared faces before either side is updated.
        bool any = false;
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                size_t i = index(x, y);
                Node &n = nodes[i];
                n.outflow_scale = 1;
                double out = std::max(0., n.east) + std::max(0., n.south);
                if (x > x0) out += std::max(0., -nodes[i - 1].east);
                if (y > y0) out += std::max(0., -nodes[i - w].south);
                if (dt * out > .95 * dx * n.wet()) {
                    n.outflow_scale = .95 * dx * n.wet() / (dt * out);
                    ++limited_donors;
                    any = true;
                }
            }
        }
        if (!any)
            return;
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x <= x1; ++x) {
                size_t i = index(x, y);
                Node &n = nodes[i];
                if (n.east != 0)
                    n.east *= n.east > 0 ? n.outflow_scale : nodes[i + 1].outflow_scale;
                if (n.south != 0)
                    n.south *= n.south > 0 ? n.outflow_scale : nodes[i + w].outflow_scale;
            }
        }
    }
    void transport(std::vector<Cell> &canvas, double dt, double lifetime) {
        const double factor = dt / dx;
        const int width = x1 - x0 + 1;
        for (int y = y0; y <= y1; ++y) {
            Cell *row = rows[y % 2].data();
            std::copy_n(&canvas[index(x0, y)], width, row + x0);
            for (int x = x0; x <= x1; ++x) {
                size_t i = index(x, y);
                const Node &n = nodes[i];
                if (n.wet() <= 0)
                    continue;
                // Positive entries arrive from the adjacent donor. Halo cells
                // and domain walls send zero. Two row buffers keep donors immutable.
                const size_t nb[] = {x > x0 ? i - 1 : i, x < x1 ? i + 1 : i,
                                     y > y0 ? i - w : i, y < y1 ? i + w : i};
                const double flux[] = {x > x0 ? nodes[i - 1].east : 0, -n.east,
                                       y > y0 ? nodes[i - w].south : 0, -n.south};
                const Cell &c = canvas[i];
                uint32_t epoch = c.contact;
                double outgoing = 0, incoming = 0;
                for (int j = 0; j < 4; ++j) {
                    if (flux[j] > 0) {
                        incoming += factor * flux[j];
                        if (nodes[nb[j]].upper > 0)
                            epoch = std::max(epoch, canvas[nb[j]].contact);
                    } else {
                        outgoing -= factor * flux[j];
                    }
                }
                if (outgoing == 0 && incoming == 0)
                    continue;
                moved += outgoing * dx * dx;
                double lower_out = outgoing * n.lower / n.wet(), upper_out = outgoing - lower_out;
                Mixture exposed, pass;
                exposed.add(c.exposed, c.exposed_film, lower(c) - lower_out, n.lower - lower_out);
                (c.contact == epoch ? pass : exposed).add(c.pass, c.pass_film, upper(c) - upper_out,
                                                        n.upper - upper_out);
                for (int j = 0; j < 4; ++j) {
                    if (flux[j] <= 0)
                        continue;
                    const Cell &source = canvas[nb[j]];
                    const Node &donor = nodes[nb[j]];
                    double q = flux[j] * factor;
                    double lower = q * donor.lower / donor.wet(), upper = q - lower;
                    exposed.add(source.exposed, source.exposed_film, lower, lower);
                    (source.contact == epoch ? pass : exposed).add(source.pass, source.pass_film, upper, upper);
                }
                Cell &dst = row[x];
                exposed.store(dst.exposed, dst.exposed_roundoff, dst.exposed_film, dst.exposed_at, time, lifetime);
                pass.store(dst.pass, dst.pass_roundoff, dst.pass_film, dst.pass_at, time, lifetime);
                dst.rubbed *= float(std::max(0., 1 - outgoing / height(c)));
                if (epoch != c.contact) {
                    dst.contact = epoch;
                    // Newly advected paint belongs to this pass until the next
                    // distinct brush contact. The next mechanical touch records its distance.
                    dst.last_touch = std::numeric_limits<float>::infinity();
                }
            }
            if (y > y0)
                std::copy_n(rows[(y - 1) % 2].data() + x0, width, &canvas[index(x0, y - 1)]);
        }
        std::copy_n(rows[y1 % 2].data() + x0, width, &canvas[index(x0, y1)]);
    }
    void advance(std::vector<Cell> &canvas, double target, double lifetime,
                 void (*observe_ms)(double) = nullptr, double interval_ms = 0) {
        if (!enabled() || target <= time)
            return;
        const double start = time;
        double next_ms = interval_ms;
        while (time < target && x0 <= x1) {
            double peak = prepare(canvas, lifetime);
            if (peak == 0 || !faces())
                break; // With no intervening contact, aging can only reduce the driving wall stress.
            double stable = .022 * dx * dx * dx * dx / (coefficient * peak * peak * peak);
            double dt = std::min({target - time, stable, .05 * lifetime});
            limit_outflow(dt);
            transport(canvas, dt, lifetime);
            time += dt;
            ++steps;
            if (observe_ms && time < target) {
                double ms = (time - start) * 1000.;
                if (ms >= next_ms) {
                    observe_ms(ms);
                    next_ms = (std::floor(ms / interval_ms) + 1) * interval_ms;
                }
            }
        }
        time = target;
    }
};
