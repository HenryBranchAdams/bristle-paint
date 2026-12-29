// Pore profiles are generated in normalized material coordinates. Compression
// stretches those coordinates and closes shallow cavities without reseeding.
void sponge_contact(WetTool &tool, const WetToolStep &step) {
    const Pose &pose = step.pose;
    const double pressure = pose.pressure;
    const double dose = (step.touchdown ? 1. : 0.) + .003 * step.elapsed_ms
                        + 2.7 * step.distance / tool.depth;
    if (dose <= 0.)
        return;

    struct Pore { double u, v, inverse_width, inverse_depth, recess; };
    constexpr size_t interior_pores = 23;
    constexpr size_t pore_count = interior_pores + 7;
    std::array<Pore, pore_count> pores;
    uint32_t state = tool.pattern_seed;
    auto sample = [&]() {
        uint32_t bits = (state += 0x9e3779b9u);
        bits = (bits ^ (bits >> 16)) * 0x21f0aaadu;
        bits = (bits ^ (bits >> 15)) * 0x735a2d97u;
        return (bits ^ (bits >> 15)) / 4294967296.;
    };
    for (size_t i = 0; i < interior_pores; ++i) {
        const double u = 2. * sample() - 1.;
        const double v = 2. * sample() - 1.;
        const double scale = (i < 7 ? .26 : .105) * (.7 + .6 * sample());
        pores[i] = {u, v, 1. / scale, 1. / (scale * (.65 + .85 * sample())),
                    .62 + .54 * sample()};
    }

    // Chambers that intersect the edge interrupt the rim of a light print.
    const double phase = sample() * 2. * pi;
    for (size_t i = interior_pores; i < pores.size(); ++i) {
        const double angle = phase + (i - interior_pores) * (2. * pi / 7.) + .5 * sample();
        const double radius = .78 + .18 * sample();
        const double scale = .17 + .13 * sample();
        pores[i] = {radius * std::cos(angle), radius * std::sin(angle),
                    1. / scale, 1. / (scale * (.8 + .4 * sample())), .9 + .25 * sample()};
    }

    // A pore can only lower the surface inside its own ellipse. Index the
    // original pores by their bounds, then use the exact profile at contact.
    struct Candidates {
        uint8_t count = 0;
        uint8_t index[pore_count];
    };
    constexpr int cells = 8;
    Candidates candidates[cells][cells];
    auto bin = [](double x) { return std::clamp(int((x + 1.) * (.5 * cells)), 0, cells-1); };
    for (size_t i = 0; i < pores.size(); ++i) {
        const auto &pore = pores[i];
        int x0 = bin(pore.u - 1. / pore.inverse_width), x1 = bin(pore.u + 1. / pore.inverse_width);
        int y0 = bin(pore.v - 1. / pore.inverse_depth), y1 = bin(pore.v + 1. / pore.inverse_depth);
        for (int y = y0; y <= y1; ++y)
            for (int x = x0; x <= x1; ++x) {
                auto &cell = candidates[y][x];
                cell.index[cell.count++] = uint8_t(i);
            }
    }

    const double theta = pose.angle * pi / 180.;
    const double cs = std::cos(theta), sn = std::sin(theta);
    const double spread = .64 + .36 * pressure;
    const double half_width = .5 * tool.width * spread;
    const double half_depth = .5 * tool.depth * spread;
    const double reach_x = std::hypot(cs * half_width, sn * half_depth);
    const double reach_y = std::hypot(sn * half_width, cs * half_depth);
    const int left = std::max(0, int(std::floor((pose.x - reach_x) * pixels_per_unit)));
    const int right = std::min(w, int(std::ceil((pose.x + reach_x) * pixels_per_unit)));
    const int top = std::max(0, int(std::floor((pose.y - reach_y) * pixels_per_unit)));
    const int bottom = std::min(h, int(std::ceil((pose.y + reach_y) * pixels_per_unit)));
    if (left >= right || top >= bottom)
        return;

    const double starting_load = tool.load();
    const double fill = std::clamp(starting_load / tool.capacity, 0., 1.);
    const double print = 1.15 * dose * cell_area * pressure * fill;
    const double intake = 1.35 * dose * cell_area * pressure * (1. - fill);
    const double cut = oil_clock ? -std::expm1(-dose * (1. - fill)) : 0.;
    constexpr int max_samples = 8;
    const double pitch = 1. / pixels_per_unit;
    const double minor = std::min(half_width, half_depth) * pixels_per_unit;
    const int samples = std::clamp(int(std::ceil(5. / minor)), 1, max_samples);
    std::array<double, max_samples> offsets;
    for (int i = 0; i < samples; ++i) offsets[i] = (i + .5) / samples;
    // The farthest sample lies within a pixel's half diagonal. Stretch
    // by the smaller radius for a conservative bound in sponge space.
    const double limit = samples == 1 ? 1. : 1. + .75 / minor;
    const auto contact_at = [&](double u, double v, double radius2, double relief) {
        // Erode the perimeter into unequal lobes. Keep the same
        // material outline as pressure expands the footprint.
        const double silhouette = u*(u*u - 3.*v*v) + .6*v*(3.*u*u - v*v);
        const double edge = 1. - radius2 - .13 * (1. + .8 * silhouette);
        if (edge <= 0.)
            return 0.;
        double recess = 0.;
        const auto &cell = candidates[bin(v)][bin(u)];
        for (int i = 0; i < cell.count; ++i) {
            const auto &pore = pores[cell.index[i]];
            const double a = (u - pore.u) * pore.inverse_width;
            const double b = (v - pore.v) * pore.inverse_depth;
            recess = std::max(recess, pore.recess * (1. - a*a - b*b));
        }
        const double bearing = .23 + .48 * pressure + relief - recess;
        // Test contact here. Averaging first would dilute a firm
        // touch at a pixel corner into four touches too weak to print.
        return std::clamp(bearing * 2., 0., 1.) * std::min(1., edge * 4.);
    };
    const auto offer = [print](double contact) {
        return contact * print * std::clamp((contact - .26) / .5, 0., 1.);
    };
    std::vector<ToolContact> sites;
    sites.reserve(size_t(right - left) * (bottom - top));
    for (int y = top; y < bottom; ++y) {
        for (int x = left; x < right; ++x) {
            const double dx = (x+.5)*pitch - pose.x, dy = (y+.5)*pitch - pose.y;
            const double u = (cs*dx+sn*dy)/half_width, v = (-sn*dx+cs*dy)/half_depth;
            const double radius2 = u*u + v*v;
            if (radius2 >= limit*limit) continue;
            const double height = free_surface_um(canvas[size_t(y)*w+x]);
            const double relief = std::clamp(height / 210., -.32, .42);
            double weight = 0., release = 0.;
            if (samples == 1) {
                weight = contact_at(u, v, radius2, relief);
                release = offer(weight);
            } else {
                for (int row = 0; row < samples; ++row) {
                    for (int col = 0; col < samples; ++col) {
                        const double sx = (x + offsets[col]) * pitch - pose.x;
                        const double sy = (y + offsets[row]) * pitch - pose.y;
                        const double a = (cs * sx + sn * sy) / half_width;
                        const double b = (-sn * sx + cs * sy) / half_depth;
                        const double r2 = a*a + b*b;
                        if (r2 >= 1.) continue;
                        const double contact = contact_at(a, b, r2, relief);
                        weight += contact;
                        release += offer(contact);
                    }
                }
                weight /= samples * samples;
                release /= samples * samples;
            }
            if (weight <= 0.) continue;
            // Compression sets the depth. Contact time determines how
            // much of the oil within that depth can enter the sponge.
            const double reach = 1.35 * cell_area * pressure * weight;
            double collect = release > 0. ? 0. : weight * intake;
            if (oil_clock)
                collect = cut > 0. ? cut * tool_available(x,y,step.time,reach,true) : 0.;
            if (release <= 0. && collect <= 0.) continue;
            sites.push_back({x, y, release, collect, 0., 0., u, v});
        }
    }
    tool_exchange(tool, sites, step.time);
}
