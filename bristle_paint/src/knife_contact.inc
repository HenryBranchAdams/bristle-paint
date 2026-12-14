// A rigid blade bears on a broad face at low lean and a narrow, offset
// strip at high lean. Clearances are qualitative values in micrometres.
void knife_contact(WetTool &tool, const WetToolStep &step) {
    const Pose &pose = step.pose;
    const bool card = tool.knife_profile == 1;
    const bool compliant = tool.knife_profile == 2;
    const bool profiled = card || compliant;
    const double angle = pose.angle * pi / 180.;
    const double ux = std::cos(angle), uy = std::sin(angle);
    const double vx = -uy, vy = ux;
    const double edge = std::abs(pose.lean);
    const double half_width = std::max(.5 * double(pitch), .5 * tool.width);
    const double recession = card ? .65 : .85;
    const double face_fraction = compliant ? .44 - .26 * edge : 1. - recession * edge;
    const double half_depth = std::max(.5 * double(pitch), .5 * tool.depth * face_fraction);
    const double offset = .5 * tool.depth * recession * pose.lean;
    const double cx = pose.x + offset * vx, cy = pose.y + offset * vy;
    const double sweep_x = step.touchdown ? 0. : pose.x - step.previous.x;
    const double sweep_y = step.touchdown ? 0. : pose.y - step.previous.y;
    const double rx = std::abs(ux) * half_width + std::abs(vx) * half_depth + pitch;
    const double ry = std::abs(uy) * half_width + std::abs(vy) * half_depth + pitch;
    const int left = std::max(0, int(std::floor((std::min(cx, cx - sweep_x) - rx) / pitch)));
    const int right = std::min(w, int(std::ceil((std::max(cx, cx - sweep_x) + rx) / pitch)));
    const int top = std::max(0, int(std::floor((std::min(cy, cy - sweep_y) - ry) / pitch)));
    const int bottom = std::min(h, int(std::ceil((std::max(cy, cy - sweep_y) + ry) / pitch)));
    if (left >= right || top >= bottom)
        return;

    const double pressure = pose.pressure;
    const double clearance = (1. - pressure) * (1. - pressure) * 55. +
                             (1. - edge) * (profiled ? 5. : 24.) * pressure;
    const double coating = card ? 3. + pressure * (44. - 28. * edge)
        : compliant ? 3. + pressure * (19. - 12. * edge)
        : 3. + pressure * (37. - 29. * edge);
    const double plane = clearance + (.45 - .20 * edge) * coating;
    const double bearing = (step.touchdown ? .33 : 0.) + step.elapsed_ms / 48. +
                           step.distance / std::max(2. * half_depth, 2. * pitch);
    const double release_rate = -std::expm1(-.55 * bearing);
    const double scrape_rate = -std::expm1(-(1. + 1.65 * edge) * bearing);
    const double load = std::clamp(tool.retained.amount / tool.capacity, 0., 1.);

    const double dx = pose.x - step.previous.x, dy = pose.y - step.previous.y;
    const double travel = std::hypot(dx, dy);
    const double mx = travel > 0. && !step.touchdown ? dx / travel : 0.;
    const double my = travel > 0. && !step.touchdown ? dy / travel : 0.;
    // Send paint beyond the leading contact zone by a short, fixed reach.
    // All requests are computed before transfer, so the new ridge does not
    // change which existing sites bear on the blade within this sample.
    const double reach = std::max(1., .65 * half_depth / pitch);
    const double tx = oil_clock ? mx * reach : std::round(mx * reach);
    const double ty = oil_clock ? my * reach : std::round(my * reach);
    const double push_distance = std::hypot(tx, ty) * pitch;
    const double push_rate = -std::expm1(-step.distance / std::max(push_distance, double(pitch)));

    struct Contact {
        int x, y;
        double release, scrape, push;
    };
    std::vector<Contact> contacts;
    double requested_release = 0.;
    // Unmapped legacy canvases have no micrometre calibration. Use the
    // starter oil thickness scale for contact on those canvases.
    const double thickness = paint_unit_um > 0. ? paint_unit_um : 40.;
    const double volume_per_um = cell_area / thickness;
    const double load_factor = std::sqrt(load);
    // The support excludes mobile paint, so the blade cannot ride the bank
    // it is pushing. The rigid card translates with the supported center.
    // Each part of the yielding edge can deflect from that datum.
    const float now = float(step.time);
    const auto support = [&](const Cell &cell) {
        if (paint_unit_um > 0.)
            return firm_surface_um(cell, now);
        return thickness * std::max(0., RidgeFlow::height(cell) - mobile_depth(cell, now));
    };
    const auto support_at = [&](double x, double y) {
        const double gx = std::clamp(x / pitch - .5, 0., double(w - 1));
        const double gy = std::clamp(y / pitch - .5, 0., double(h - 1));
        const int ix = int(gx), iy = int(gy);
        const int nx = std::min(ix + 1, w - 1), ny = std::min(iy + 1, h - 1);
        const double fx = gx - ix, fy = gy - iy;
        const double top_support = (1. - fx) * support(canvas[size_t(iy) * w + ix])
            + fx * support(canvas[size_t(iy) * w + nx]);
        const double bottom_support = (1. - fx) * support(canvas[size_t(ny) * w + ix])
            + fx * support(canvas[size_t(ny) * w + nx]);
        return (1. - fy) * top_support + fy * bottom_support;
    };
    const double datum = profiled ? support_at(cx - .5 * sweep_x, cy - .5 * sweep_y) : 0.;
    const double flex = tool.profile_flex_um * pressure;
    const auto coverage = [&](double local_x, double local_y) {
        // A slight taper rounds the blade ends. The subcell ramp keeps the
        // edge footprint from disappearing between two material rows.
        const double cap = std::clamp((std::abs(local_x) / half_width - .78) / .22, 0., 1.);
        return std::clamp(.5 + (half_width - std::abs(local_x)) / pitch, 0., 1.) *
               std::clamp(.5 + (half_depth * (1. - (card ? .08 : .45) * cap) - std::abs(local_y)) / pitch, 0., 1.);
    };
    const double sweep_a = sweep_x * ux + sweep_y * uy;
    const double sweep_b = sweep_x * vx + sweep_y * vy;
    // Approximate the bearing area over the advance instead of sampling
    // just its endpoint, especially when a narrow edge crosses a cell.
    const auto swept_coverage = [&](double a, double b) {
        return .5 * (coverage(a + .2113 * sweep_a, b + .2113 * sweep_b) +
                     coverage(a + .7887 * sweep_a, b + .7887 * sweep_b));
    };
    for (int y = top; y < bottom; ++y) {
        for (int x = left; x < right; ++x) {
            const double px = (x + .5) * pitch - cx, py = (y + .5) * pitch - cy;
            const double a = px * ux + py * uy, b = px * vx + py * vy;
            const double weight = swept_coverage(a, b);
            if (weight <= 0.)
                continue;
            const Cell &cell = canvas[size_t(y) * w + x];
            const double height = paint_unit_um > 0. ? free_surface_um(cell)
                                                     : thickness * RidgeFlow::height(cell);
            const double datum_shift = compliant
                ? datum + std::clamp(support(cell) - datum, -flex, flex) : datum;
            const double local_plane = profiled ? datum_shift + plane : plane;
            const double local_clearance = profiled ? datum_shift + clearance : clearance;
            const double excess = std::max(0., height - local_plane);
            const double film = std::clamp(height - local_clearance + coating, 0., coating);
            // Release into the coating gap, with marginal bearing on raised
            // ground during a feather-light pass.
            const double gap = std::min(film, std::max(0., local_plane - height));
            const double release = weight * release_rate * load_factor * gap * volume_per_um;
            const double target_a = a + pitch * (tx * ux + ty * uy);
            const double target_b = b + pitch * (tx * vx + ty * vy);
            const double front = std::max(0., weight - swept_coverage(target_a, target_b));
            const double moving_depth = std::min(excess, coating);
            const double push = pressure * (compliant ? 1.25 : .28 + .20 * edge) * push_rate * front *
                                moving_depth * volume_per_um;
            const double scrape = pressure * (compliant ? .14 + .40 * edge : .18 + .82 * edge) * scrape_rate * weight * excess * volume_per_um;
            if (release > 0. || scrape > 0. || push > 0.)
                contacts.push_back({x, y, release, scrape, push});
            requested_release += release;
        }
    }

    // Share a dwindling load across the footprint rather than favoring the
    // cells visited first. Scrape before pushing so the new front survives.
    const double release_scale = requested_release > tool.retained.amount
        ? tool.retained.amount / requested_release : 1.;
    for (const Contact &site : contacts) {
        if (site.release > 0.)
            tool_release(tool, site.x, site.y, site.release * release_scale, step.time);
    }
    for (const Contact &site : contacts) {
        if (site.scrape > 0.)
            tool_collect(tool, site.x, site.y, site.scrape, step.time);
    }
    if (tx == 0 && ty == 0)
        return;
    // Process the front first so no parcel can be pushed twice in a step.
    if (oil_clock)
        contacts.erase(std::remove_if(contacts.begin(), contacts.end(),
            [](const Contact &site) { return site.push <= 0.; }), contacts.end());
    std::sort(contacts.begin(), contacts.end(), [&](const Contact &a, const Contact &b) {
        return a.x * tx + a.y * ty > b.x * tx + b.y * ty;
    });
    // Split the square across its off-axis corners. The triangle containing
    // the endpoint gives the right center of mass without returning any
    // paint to the source, even for a one-pixel diagonal. Integer reaches
    // still have just one outlet, as in older journals.
    const int x0 = int(tx), y0 = int(ty);
    const int x1 = x0 + (tx < 0 ? -1 : 1), y1 = y0 + (ty < 0 ? -1 : 1);
    const double fx = std::abs(tx - x0), fy = std::abs(ty - y0);
    const bool far = fx + fy > 1.;
    struct Outlet { int x, y; double share; };
    const Outlet outlets[] = {
        {x1, y0, far ? 1. - fy : fx},
        {x0, y1, far ? 1. - fx : fy},
        {far ? x1 : x0, far ? y1 : y0, std::abs(1. - (fx + fy))}
    };
    for (const Contact &site : contacts) {
        if (site.push <= 0.) continue;
        // Leave the part that would cross a canvas edge on the donor.
        double total = 0.;
        for (const auto &q : outlets)
            if (tool_site(site.x + q.x, site.y + q.y)) total += q.share;
        if (total <= 0.) continue;
        auto parcel = tool_take(site.x, site.y, site.push * total, step.time);
        if (parcel.amount <= 0.) continue;
        for (const auto &q : outlets) {
            const int x = site.x + q.x, y = site.y + q.y;
            if (q.share > 0. && tool_site(x, y))
                receive_displacement(x, y, parcel, q.share / total / cell_area, true, now, 0, 0);
        }
        paper_paint += parcel.amount;
        squeezed_volume += parcel.amount;
        squeezed_donor += parcel.tag;
    }
}
