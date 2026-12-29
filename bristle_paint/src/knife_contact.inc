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
    // Tipping the blade exposes one edge. Laying it flat lets both
    // edges touch again, even where the compliant contact is narrower.
    const double contact_span = 1. - recession * edge;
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
    const double load = std::clamp(tool.load() / tool.capacity, 0., 1.);
    const double load_factor = std::sqrt(load);
    const double grip = pressure * (compliant ? .14 + .40 * edge : .18 + .82 * edge);
    const double spread = pressure * (compliant ? 1.25 : .28 + .20 * edge);
    const double release_dose = .55 * bearing * (oil_clock ? load_factor : 1.);
    const double scrape_dose = (1. + 1.65 * edge) * bearing * (oil_clock ? grip : 1.);
    const double release_rate = -std::expm1(-release_dose);
    const double scrape_rate = -std::expm1(-scrape_dose);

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
    const double advance = step.distance / std::max(push_distance, double(pitch));
    const double push_rate = spread * (oil_clock ? advance : -std::expm1(-advance));

    std::vector<ToolContact> contacts;
    // Unmapped legacy canvases have no micrometre calibration. Use the
    // starter oil thickness scale for contact on those canvases.
    const double thickness = paint_unit_um > 0. ? paint_unit_um : 40.;
    const double volume_per_um = cell_area / thickness;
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
    const double shift_a = pitch * (tx * ux + ty * uy);
    const double shift_b = pitch * (tx * vx + ty * vy);
    // Between the tapered ends the footprint is a trapezoid. Integrate from its
    // center to t so a smooth pull remains level between the two end ridges.
    const double core = std::min(.78 * half_width, half_width - .5 * pitch);
    const double flat = half_depth - .5 * pitch;
    const auto area = [&](double t) {
        const double x = std::abs(t);
        const double ramp = std::clamp((x - flat) / pitch, 0., 1.);
        return std::copysign(std::min(x, flat) + pitch * ramp * (1. - .5 * ramp), t);
    };
    struct Sweep { double weight, front; };
    const auto sweep = [&](double a, double b) -> Sweep {
        const double span = std::abs(sweep_b);
        if (oil_clock && span > 1e-5 * pitch && std::abs(a) + std::abs(sweep_a) + std::abs(shift_a) <= core) {
            const double center = (b + .5 * sweep_b) * (shift_b < 0. ? -1. : 1.);
            const double lo = center - .5 * span, hi = center + .5 * span;
            const double reach_b = std::abs(shift_b);
            if (lo >= -flat && hi + reach_b <= flat) return {1., 0.};
            // Only the part ahead of the midpoint can push a parcel out.
            const double start = std::max(lo, -.5 * reach_b);
            const double weight = std::clamp((area(hi) - area(lo)) / span, 0., 1.);
            const double front = hi <= start ? 0. :
                (area(hi) - area(start) - area(hi + reach_b) + area(start + reach_b)) / span;
            return {weight, std::clamp(front, 0., weight)};
        }
        // At the tapered corners sample both ends of each push together.
        const double p = coverage(a + .2113 * sweep_a, b + .2113 * sweep_b);
        const double q = coverage(a + .7887 * sweep_a, b + .7887 * sweep_b);
        const double weight = .5 * (p + q);
        if (weight <= 0.) return {};
        const double u = coverage(a + shift_a + .2113 * sweep_a, b + shift_b + .2113 * sweep_b);
        const double v = coverage(a + shift_a + .7887 * sweep_a, b + shift_b + .7887 * sweep_b);
        const double front = oil_clock ? .5 * (std::max(0., p - u) + std::max(0., q - v))
                                       : std::max(0., weight - .5 * (u + v));
        return {weight, front};
    };
    // A rotated blade can occupy a narrow strip of its bounding box.
    // Neither sweep sample nor the integrated core reaches beyond the
    // depth ramp plus travel. Keep a half-pixel guard for roundoff.
    const double depth_limit = half_depth + pitch + std::abs(sweep_b);
    for (int y = top; y < bottom; ++y) {
        for (int x = left; x < right; ++x) {
            const double px = (x + .5) * pitch - cx, py = (y + .5) * pitch - cy;
            const double a = px * ux + py * uy, b = px * vx + py * vy;
            if (std::abs(b) > depth_limit) continue;
            const auto [weight, front] = sweep(a, b);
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
            // Partial contact shortens the time under the blade. Apply that
            // to the rate before computing the amount that crosses the face.
            double feed = release_rate, lift = scrape_rate, slide = push_rate * front;
            if (oil_clock) {
                if (weight < 1. && gap > 0.) feed = -std::expm1(-weight * release_dose);
                if (weight < 1. && excess > 0.) lift = -std::expm1(-weight * scrape_dose);
                slide = std::min(1., slide);
            } else {
                feed = weight * release_rate * load_factor;
                lift = grip * scrape_rate * weight;
            }
            const double release = feed * gap * volume_per_um;
            const double scrape = oil_clock && excess > 0.
                ? lift * tool_available(x,y,step.time,excess * volume_per_um)
                : lift * excess * volume_per_um;
            const double push = slide * std::min(excess, coating) * volume_per_um;
            if (release > 0. || scrape > 0. || push > 0.)
                contacts.push_back({x, y, release, scrape, excess * volume_per_um, push,
                                    (a+.5*sweep_a)/half_width,
                                    std::clamp((b+.5*sweep_b)/half_depth,-1.,1.)*contact_span + recession*pose.lean});
        }
    }

    tool_exchange(tool, contacts, step.time);
    if (tx == 0 && ty == 0)
        return;
    // Process the front first so no parcel can be pushed twice in a step.
    if (oil_clock)
        contacts.erase(std::remove_if(contacts.begin(), contacts.end(),
            [](const auto &site) { return site.push <= 0.; }), contacts.end());
    std::sort(contacts.begin(), contacts.end(), [&](const auto &a, const auto &b) {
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
    for (const auto &site : contacts) {
        if (site.push <= 0.) continue;
        // Leave the part that would cross a canvas edge on the donor.
        double total = 0.;
        for (const auto &q : outlets)
            if (tool_site(site.x + q.x, site.y + q.y)) total += q.share;
        if (total <= 0.) continue;
        auto parcel = tool_take(site.x, site.y, site.push * total, step.time, unlimited,
                                oil_clock ? std::min(site.reach, coating * volume_per_um) : 0.);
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
