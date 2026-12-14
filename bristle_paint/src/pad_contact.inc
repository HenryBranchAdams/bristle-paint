// A compliant oval pad. Touchdown supplies one brief dose. A hold adds a
// time-dependent dose, and sliding adds a distance-dependent dose.
void pad_contact(WetTool &tool, const WetToolStep &step) {
    const Pose &pose = step.pose;
    if (pose.pressure <= 0 || tool.capacity <= 0)
        return;

    const double theta = pose.angle * pi / 180.;
    const double cs = std::cos(theta), sn = std::sin(theta);
    const double spread = .55 + .45 * pose.pressure;
    const double half_width = .5 * tool.width * spread;
    const double half_depth = .5 * tool.depth * spread * (1. - .35 * std::abs(pose.lean));
    const double bias = .18 * tool.depth * pose.lean;
    const double center_x = pose.x - sn * bias, center_y = pose.y + cs * bias;
    const double reach_x = std::hypot(cs * half_width, sn * half_depth);
    const double reach_y = std::hypot(sn * half_width, cs * half_depth);
    const int left = std::max(0, int(std::floor((center_x - reach_x) * pixels_per_unit)));
    const int right = std::min(w, int(std::ceil((center_x + reach_x) * pixels_per_unit)));
    const int top = std::max(0, int(std::floor((center_y - reach_y) * pixels_per_unit)));
    const int bottom = std::min(h, int(std::ceil((center_y + reach_y) * pixels_per_unit)));

    const double starting_load = tool.load();
    const double saturation = std::clamp(starting_load / tool.capacity, 0., 1.);
    const double dose = cell_area * pose.pressure *
        ((step.touchdown ? .65 : 0.) + .004 * step.elapsed_ms +
         3.4 * step.distance / tool.depth);
    const double intake = dose * (1. - saturation);
    const double contact = cell_area * pose.pressure;
    const double cut = oil_clock ? -std::expm1(-intake / contact) : 0.;
    // A loaded pad leaves a weak print where pickup fails to fill its demand.
    // Bound this step's release by what the pad was carrying on entry.
    const double print = dose * .10 * saturation * saturation;
    double printable = starting_load;

    const auto contact_weight = [&](double dx, double dy) {
        const double u = (cs * dx + sn * dy) / half_width;
        const double v = (-sn * dx + cs * dy) / half_depth;
        return std::clamp(1. - u * u - v * v, 0., 1.);
    };
    // A small footprint can sit between cell centers, especially on a coarse
    // canvas. Sample its area so the smallest supported pad can still dab.
    const bool subcell = std::min(half_width, half_depth) * pixels_per_unit < 1.5;

    std::vector<ToolContact> sites;
    double demand_sum = 0., offer_sum = 0.;
    for (int y = top; y < bottom; ++y) {
        for (int x = left; x < right; ++x) {
            const double dx = (x + .5) / pixels_per_unit - center_x;
            const double dy = (y + .5) / pixels_per_unit - center_y;
            double weight = 0.;
            if (subcell) {
                for (int row = 0; row < 4; ++row) {
                    for (int col = 0; col < 4; ++col) {
                        weight += contact_weight(dx + (col - 1.5) / (4 * pixels_per_unit),
                                                 dy + (row - 1.5) / (4 * pixels_per_unit));
                    }
                }
                weight /= 16.;
            } else {
                weight = contact_weight(dx, dy);
            }
            if (weight == 0)
                continue;

            const double request = intake * weight;
            if (oil_clock || tool.proportional_pickup) {
                const double reach = oil_clock ? contact * weight : request;
                const double demand = request > 0. ? (oil_clock ? cut : 1.) *
                    tool_available(x,y,step.time,reach,oil_clock) : 0.;
                // Compare pickup with the full press even when the pad
                // is nearly full. A last drop must not switch printing off.
                const double full = oil_clock ? dose * weight : request;
                const double unfilled = full > 0. ? std::clamp(1. - demand / full, 0., 1.) : 1.;
                const double offer = print * weight * unfilled;
                if (demand > 0 || offer > 0)
                    sites.push_back({x, y, offer, demand, reach, 0.,
                                     (cs*dx+sn*dy)/half_width, (-sn*dx+cs*dy+bias)*2./(tool.depth*spread)});
                demand_sum += demand;
                offer_sum += offer;
                continue;
            }
            const double collected = request > 0 ? tool_collect(tool, x, y, request, step.time) : 0.;
            const double unfilled = request > 0 ? std::clamp(1. - collected / request, 0., 1.) : 1.;
            const double offer = std::min(printable, print * weight * unfilled);
            if (offer > 0)
                printable -= tool_release(tool, x, y, offer, step.time);
        }
    }

    if (oil_clock) return tool_exchange(tool, sites, step.time);
    // Capacity is shared over the contact patch. Scarcity inside the pad
    // does not turn an otherwise wet site into a receiver for weak printing.
    if (demand_sum > 0) {
        const double share = std::min(1., (tool.capacity - starting_load) / demand_sum);
        for (const auto &site : sites)
            if (site.collect > 0)
                tool_collect(tool, site.x, site.y, site.reach, step.time, share*site.collect);
    }
    if (offer_sum > 0) {
        const double share = std::min(1., starting_load / offer_sum);
        for (const auto &site : sites)
            if (site.release > 0)
                tool_release(tool, site.x, site.y, share * site.release, step.time);
    }
}
