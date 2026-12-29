// Included after Cell in the bristle kernel. The clock is in seconds, lateral
// distances in material units, and the film is stored as paint per unit area.
struct RidgeFlow {
    struct Node {
        double pressure = 0, east = 0, south = 0;
        double lower = 0, upper = 0, outflow_scale = 1;
        double buried = 0;
        double wet() const { return lower + upper + buried; }
    };
    // Extensive quantities for an upwind update. The mobile and stationary
    // fractions keep their inventory when differently aged coats meet.
    struct Mixture {
        double amount = 0, wet = 0, film = 0, tag = 0, exposure = 0;
        std::array<double, Recipe{}.size()> parts{};
        float workable_until = 0;
        void add_color(const Tint &color, double q) {
            amount += q;
            tag += q * color.tracer;
            exposure += q * color.exposure;
            for (size_t i = 0; i < parts.size(); ++i) parts[i] += q * color.parts[i];
        }
        void add(const Paint &p, float film_depth, double q, double mobile_part) {
            if (q <= 0 || p.amount <= 0)
                return;
            if (mobile_part>0) workable_until=std::max(workable_until,p.workable_until);
            add_color(p.color, q);
            wet += mobile_part;
            film += q * std::clamp(double(film_depth) / p.amount, 0., 1.);
        }
        void add_fraction(const Mixture &p,double share) {
            if (share>0 && p.wet>0) workable_until=std::max(workable_until,p.workable_until);
            amount+=share*p.amount;
            wet+=share*p.wet;
            film+=share*p.film;
            for (size_t i = 0; i < parts.size(); ++i) parts[i] += share * p.parts[i];
            tag+=share*p.tag;
            exposure+=share*p.exposure;
        }
        Tint color() const {
            Tint result;
            for (size_t i = 0; i < parts.size(); ++i) result.parts[i] = float(parts[i] / amount);
            result.tracer = float(std::clamp(tag / amount, 0., 1.));
            result.exposure = std::clamp(exposure / amount, 0., 1.);
            return result;
        }
        void store(Paint &p, double &roundoff, float &thin, float &at, double time, double lifetime) const {
            if (amount <= 0) {
                p = {};
                roundoff = 0;
                thin = 0;
                at = 0;
                return;
            }
            p.workable_until=workable_until;
            p.amount = float(amount);
            roundoff = amount - p.amount;
            p.color = color();
            thin = float(std::min(film, amount));
            at = timestamp(amount, wet, time, lifetime);
        }
    };
    int w = 0, h = 0, x0 = 0, y0 = 0, x1 = -1, y1 = -1;
    double dx = 1, coefficient = 0, yield = 0, time = 0, moved = 0;
    double ground_to_depth = 0, depth_to_length = 0;
    double timestep_fraction = 1, maximum_face_sum = 0;
    bool face_mobility_step = false;
    uint64_t steps = 0, limited_donors = 0;
    std::vector<Node> nodes;
    // Faces require wet paint on both sides. A flow step cannot extend a
    // mark, so each scanline can use its own conservative contact window.
    struct Span {
        int left, right;
        void include(Span s) {
            left = std::min(left, s.left);
            right = std::max(right, s.right);
        }
    };
    bool use_row_windows = true;
    std::vector<Span> touched;
    Span window(int y, int halo = 0) const {
        Span s{x0, x1};
        if (use_row_windows) {
            s = touched[y];
            for (int d = 1; d <= halo; ++d) {
                if (y >= d) s.include(touched[y - d]);
                if (y + d < h) s.include(touched[y + d]);
            }
            if (s.left > s.right) return s;
        }
        return {std::max(0, s.left - halo), std::min(w - 1, s.right + halo)};
    }
    std::vector<Cell> rows[2];
    // Cells incident to a nonzero flux, in the original row-major reduction order.
    std::vector<int> flowing_columns;
    std::vector<size_t> row_start;
    std::function<void(Cell&,float)> settle_before_mix;
    std::function<void(size_t)> demote_fixed_pass;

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
        touched.assign(h, {w, -1});
        row_start.resize(size_t(h) + 1);
        for (auto &row : rows)
            row.resize(w);
    }
    void mark(int x, int y) {
        if (enabled()) {
            touched[y].include({x, x});
            x0 = std::min(x0, x);
            x1 = std::max(x1, x);
            y0 = std::min(y0, y);
            y1 = std::max(y1, y);
        }
    }
    static double mobile(double q, double at, double now, double lifetime) {
        if (q <= 0)
            return 0;
        if (now<=at) return q;
        double age = (now - at) / lifetime;
        return age >= 12. ? 0. : q * std::exp(-age);
    }
    static double available(const Paint &paint, double q, double at, double now, double lifetime) {
        if (paint.workable_until>0 && float(now)>=paint.workable_until) return 0;
        return mobile(q,at,now,lifetime);
    }
    static float timestamp(double q, double available, double now, double lifetime) {
        if (available <= 0)
            return float(now - 13. * lifetime);
        return available>=q ? float(now) : float(now + lifetime * std::log(available / q));
    }
    size_t index(int x, int y) const { return size_t(y) * w + x; }
    static double lower(const Cell &c) { return double(c.exposed.amount) + c.exposed_roundoff; }
    static double upper(const Cell &c) { return double(c.pass.amount) + c.pass_roundoff; }
    static double undercoat(const Cell &c) { return double(c.buried.amount) + c.buried_roundoff; }
    static double height(const Cell &c) { return double(c.bound) + lower(c) + upper(c) + undercoat(c); }
    double free_surface(const Cell &c) const { return height(c) + c.ground_um * ground_to_depth; }

    // Checkpoints retain only the outer rectangle. Recover conservative
    // row windows from the inventories, including sub-float remainders.
    void restore_windows(const std::vector<Cell> &canvas) {
        if (!enabled() || !use_row_windows) return;
        touched.assign(h, {w, -1});
        for (int y = y0; y <= y1; ++y)
            for (int x = x0; x <= x1; ++x) {
                const Cell &c = canvas[index(x, y)];
                if (lower(c) > 0 || upper(c) > 0 || undercoat(c) > 0)
                    touched[y].include({x, x});
            }
    }

    // Slope is measured in physical units. Components are returned in model depth
    // units so the existing capillary rate and yield threshold keep their units.
    double normalized_difference(double along, double cross) const {
        const double scale = depth_to_length / dx;
        return along / std::sqrt(1 + scale * scale * (along * along + cross * cross));
    }
    template<class Height> double graph_east(const Height &z, int x, int y) const {
        if (x + 1 == w) return 0;
        const size_t here = index(x, y);
        const size_t north = y > 0 ? here - w : here;
        const size_t south = y + 1 < h ? here + w : here;
        const double cross = .25 * ((z(south) - z(north)) + (z(south + 1) - z(north + 1)));
        return normalized_difference(z(here + 1) - z(here), cross);
    }
    template<class Height> double graph_south(const Height &z, int x, int y) const {
        if (y + 1 == h) return 0;
        const size_t here = index(x, y);
        const size_t west = x > 0 ? here - 1 : here;
        const size_t east = x + 1 < w ? here + 1 : here;
        const double cross = .25 * ((z(east) - z(west)) + (z(east + w) - z(west + w)));
        return normalized_difference(z(here + w) - z(here), cross);
    }
    double small_slope_pressure(const std::vector<Cell> &canvas, int x, int y) const {
        const size_t i = index(x, y);
        return (4 * free_surface(canvas[i]) - free_surface(canvas[x > 0 ? i - 1 : i]) -
                free_surface(canvas[x + 1 < w ? i + 1 : i]) -
                free_surface(canvas[y > 0 ? i - w : i]) -
                free_surface(canvas[y + 1 < h ? i + w : i])) / (dx * dx);
    }
    double pressure_at(const std::vector<Cell> &canvas, int x, int y) const {
        if (depth_to_length == 0) return small_slope_pressure(canvas, x, y);
        auto z = [&](size_t i) { return free_surface(canvas[i]); };
        const double west = x > 0 ? graph_east(z, x - 1, y) : 0;
        const double north = y > 0 ? graph_south(z, x, y - 1) : 0;
        return (west - graph_east(z, x, y) + north - graph_south(z, x, y)) / (dx * dx);
    }
    void prepare_graph(const std::vector<Cell> &canvas, int top, int bottom) {
        // Pressure needs one cell beyond a wet face, and its curvature
        // needs another. Reuse the pressure/flux workspace for both.
        for (int y = std::max(0, top - 1); y <= std::min(h - 1, bottom + 1); ++y) {
            const auto extent = window(y, 2);
            for (int x = extent.left; x <= extent.right; ++x) {
                const size_t i = index(x,y);
                nodes[i].pressure = free_surface(canvas[i]);
            }
        }
        auto z = [&](size_t i) { return nodes[i].pressure; };
        for (int y = top; y <= bottom; ++y) {
            const auto extent = window(y, 1);
            for (int x = std::max(0, extent.left - 1); x <= extent.right; ++x)
                nodes[index(x,y)].east = graph_east(z, x, y);
        }
        for (int y = std::max(0, top - 1); y <= bottom; ++y) {
            auto extent = window(y, 1);
            if (y < bottom) extent.include(window(y + 1, 1));
            for (int x = extent.left; x <= extent.right; ++x)
                nodes[index(x,y)].south = graph_south(z, x, y);
        }
        for (int y = top; y <= bottom; ++y) {
            const auto extent = window(y, 1);
            for (int x = extent.left; x <= extent.right; ++x) {
                const size_t i = index(x,y);
                Node &n = nodes[i];
                const double west = x > 0 ? nodes[i-1].east : 0;
                const double north = y > 0 ? nodes[i-w].south : 0;
                n.pressure = (west - n.east + north - n.south) / (dx * dx);
            }
        }
    }
    double prepare(const std::vector<Cell> &canvas, double lifetime) {
        double peak = 0;
        // One extra pressure cell is needed for the transverse stress at a face.
        const int top = std::max(0, y0 - 1), bottom = std::min(h - 1, y1 + 1);
        if (depth_to_length > 0) prepare_graph(canvas, top, bottom);
        for (int y = top; y <= bottom; ++y) {
            const auto extent = window(y, 1);
            for (int x = extent.left; x <= extent.right; ++x) {
                size_t i = index(x, y);
                const Cell &c = canvas[i];
                Node &n = nodes[i];
                if (depth_to_length == 0) n.pressure = small_slope_pressure(canvas, x, y);
                // Clear the halo too. It may hold normals from the graph pass.
                n.east = n.south = 0;
                if (face_mobility_step) n.outflow_scale = 0;
                n.lower = available(c.exposed, lower(c), c.exposed_at, time, lifetime);
                n.upper = available(c.pass, upper(c), c.pass_at, time, lifetime);
                n.buried = available(c.buried, undercoat(c), c.buried_at, time, lifetime);
                peak = std::max(peak, n.wet());
            }
        }
        return peak;
    }
    void count_mobility(Node &a, Node &b) {
        // Include quiet and currently unyielded faces. A perturbation can make
        // them flow. Both cells receive the same Newtonian upper mobility.
        const double mean = .5 * (a.wet() + b.wet());
        const double mobility = mean * mean * mean;
        a.outflow_scale += mobility;
        b.outflow_scale += mobility;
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
        maximum_face_sum = 0;
        for (int y = y0; y <= y1; ++y) {
            const auto extent = window(y);
            for (int x = extent.left; x <= extent.right; ++x) {
                size_t i = index(x, y);
                Node &n = nodes[i];
                if (n.wet() <= 0)
                    continue;
                auto gx = [&](size_t j) {
                    return (nodes[x > 0 ? j - 1 : j].pressure - nodes[x + 1 < w ? j + 1 : j].pressure) / (2 * dx);
                };
                auto gy = [&](size_t j) {
                    return (nodes[y > 0 ? j - w : j].pressure - nodes[y + 1 < h ? j + w : j].pressure) / (2 * dx);
                };
                if (x < x1 && nodes[i + 1].wet() > 0) {
                    n.east = face(n.wet(), nodes[i + 1].wet(), (n.pressure - nodes[i + 1].pressure) / dx,
                                  .5 * (gy(i) + gy(i + 1)));
                    if (face_mobility_step) count_mobility(n, nodes[i + 1]);
                }
                if (y < y1 && nodes[i + w].wet() > 0) {
                    n.south = face(n.wet(), nodes[i + w].wet(), (n.pressure - nodes[i + w].pressure) / dx,
                                   .5 * (gx(i) + gx(i + w)));
                    if (face_mobility_step) count_mobility(n, nodes[i + w]);
                }
                if (face_mobility_step) maximum_face_sum = std::max(maximum_face_sum, n.outflow_scale);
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
            const auto extent = window(y);
            for (int x = extent.left; x <= extent.right; ++x) {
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
            const auto extent = window(y);
            for (int x = extent.left; x <= extent.right; ++x) {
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
        // An incoming pigment must never inherit the wet fraction of settled paint,
        // or reactivate its tracer. Split off the stationary share before advection.
        flowing_columns.clear();
        for (int y = y0; y <= y1; ++y) {
            row_start[y] = flowing_columns.size();
            const auto extent = window(y);
            for (int x = extent.left; x <= extent.right; ++x) {
                size_t i = index(x, y);
                if (nodes[i].east || nodes[i].south || (x>x0 && nodes[i-1].east) ||
                    (y>y0 && nodes[i-w].south)) {
                    flowing_columns.push_back(x);
                    if (settle_before_mix)
                        settle_before_mix(canvas[i],float(time));
                }
            }
        }
        row_start[y1+1] = flowing_columns.size();
        auto commit_row = [&](int y) {
            for (size_t pos=row_start[y]; pos<row_start[y+1]; ++pos) {
                int x=flowing_columns[pos];
                canvas[index(x,y)] = rows[y % 2][x];
            }
        };
        for (int y = y0; y <= y1; ++y) {
            Cell *row = rows[y % 2].data();
            for (size_t pos=row_start[y]; pos<row_start[y+1]; ++pos) {
                int x=flowing_columns[pos];
                size_t i = index(x, y);
                row[x] = canvas[i];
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
                double buried_out = outgoing * n.buried / n.wet();
                double lower_out = outgoing * n.lower / n.wet(), upper_out = outgoing - lower_out - buried_out;
                Mixture buried, exposed, pass;
                buried.add(c.buried,c.buried_film,undercoat(c)-buried_out,n.buried-buried_out);
                exposed.add(c.exposed, c.exposed_film, lower(c) - lower_out, n.lower - lower_out);
                (c.contact == epoch ? pass : exposed).add(c.pass, c.pass_film, upper(c) - upper_out,
                                                        n.upper - upper_out);
                for (int j = 0; j < 4; ++j) {
                    if (flux[j] <= 0)
                        continue;
                    const Cell &source = canvas[nb[j]];
                    const Node &donor = nodes[nb[j]];
                    double q = flux[j] * factor;
                    double deep = q * donor.buried / donor.wet();
                    double lower = q * donor.lower / donor.wet(), upper = q - lower - deep;
                    buried.add(source.buried,source.buried_film,deep,deep);
                    exposed.add(source.exposed, source.exposed_film, lower, lower);
                    (source.contact == epoch ? pass : exposed).add(source.pass, source.pass_film, upper, upper);
                }
                if (epoch!=c.contact && demote_fixed_pass) demote_fixed_pass(i);
                Cell &dst = row[x];
                buried.store(dst.buried,dst.buried_roundoff,dst.buried_film,dst.buried_at,time,lifetime);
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
                commit_row(y-1);
        }
        commit_row(y1);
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
            double stable = face_mobility_step ?
                .088 * dx * dx * dx * dx / (coefficient * maximum_face_sum) :
                .022 * dx * dx * dx * dx / (coefficient * peak * peak * peak);
            double dt = std::min(target - time, timestep_fraction * std::min(stable, .05 * lifetime));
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
