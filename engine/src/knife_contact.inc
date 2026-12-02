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
    const bool inclined_foot = tool.oil_smooth_knife();
    const double sin_tilt = std::abs(pose.lean);
    const double cos_tilt = std::sqrt(std::max(0., 1. - sin_tilt * sin_tilt));
    const double edge = sin_tilt;
    const double half_width = std::max(.5 * double(pitch), .5 * tool.width *
        (inclined_foot ? .1 : 1.));
    const double recession = card ? .65 : .85;
    const double face_fraction = compliant ? .44 - .26 * edge : 1. - recession * edge;
    const double toe_fraction = tool.knife_profile == knife_oil_smooth_v3
        ? .225 * (tool.depth / (.35 * tool.width)) : .225;
    const double projected_extent = inclined_foot ? tool.width *
        (toe_fraction * cos_tilt + 3. * sin_tilt) : tool.depth * face_fraction;
    const double projected_tilt = inclined_foot ? std::min(1., 2. * sin_tilt * sin_tilt) : 0.;
    const double fringe = 5. * projected_tilt;
    const double bead = 12. * projected_tilt;
    // The outermost wet film occupies a little more area than the loaded core.
    const double half_depth = std::max(.5 * double(pitch), .5 * projected_extent + .22 * fringe * pitch);
    const double offset = inclined_foot ? 1.414213562373095 * 1.6 * pitch * pose.lean
                                       : .5 * tool.depth * recession * pose.lean;
    const double cx = pose.x + offset * vx, cy = pose.y + offset * vy;
    const double sweep_x = step.touchdown ? 0. : pose.x - step.previous.x;
    const double sweep_y = step.touchdown ? 0. : pose.y - step.previous.y;
    // Sliding along a partly seated wet edge brings a symmetric portion
    // of the remaining blade length into contact with the paper.
    const double swept_distance = std::hypot(sweep_x,sweep_y);
    const double slide = swept_distance > 0. ? (sweep_x*vx+sweep_y*vy)/swept_distance : 0.;
    const double direction_bearing = slide * slide;
    const double free_half = inclined_foot
        ? std::max(0.,.5*tool.width-half_depth) : 0.;
    const double edge_reach = .875 * direction_bearing * free_half;
    // On a narrow projected foot, crosswise travel compresses and shifts the wet face.
    const double upright_half = std::max(.5 * double(pitch), .5 * (tool.width * toe_fraction));
    const double free_at_upright = std::max(double(pitch), .5 * tool.width - upright_half);
    const double free_fraction = std::clamp(free_half / free_at_upright, 0., 1.);
    const double seating = free_fraction * free_fraction * (3. - 2. * free_fraction);
    const double cross_motion = inclined_foot && swept_distance > 0. && direction_bearing < 1. - 1.e-10
        ? (1. - direction_bearing) * cos_tilt * cos_tilt * seating : 0.;
    const double cross_shift = 0.4875 * pitch * cross_motion;
    const double working_half = std::max(.5 * double(pitch), half_depth + -0.3525 * pitch * cross_motion);
    const double wet_span = working_half + edge_reach;
    const double extent_span = wet_span + std::abs(cross_shift);
    const double rx = std::abs(ux) * half_width + std::abs(vx) * extent_span + pitch;
    const double ry = std::abs(uy) * half_width + std::abs(vy) * extent_span + pitch;
    const int left = std::max(0, int(std::floor((std::min(cx, cx - sweep_x) - rx) / pitch)));
    const int right = std::min(w, int(std::ceil((std::max(cx, cx - sweep_x) + rx) / pitch)));
    const int top = std::max(0, int(std::floor((std::min(cy, cy - sweep_y) - ry) / pitch)));
    const int bottom = std::min(h, int(std::ceil((std::max(cy, cy - sweep_y) + ry) / pitch)));
    if (left >= right || top >= bottom)
        return;

    const double pressure = pose.pressure;
    // A moving crosswise face wets over a short bearing distance.
    // Evaluate the existing contact travel at the center of this sweep.
    double dry_fraction = 0.;
    if (cross_motion > 0.) {
        const double distance = std::max(0., step.bearing_travel - .5 * step.distance);
        const double wetting = std::clamp(distance / (tool.width * 0.23765625), 0., 1.);
        dry_fraction = cross_motion * (1. - wetting * wetting * (3. - 2. * wetting));
    }
    const double bearing_film = cross_motion * std::clamp(pressure / .84, 0., 1.);
    const double clearance = (1. - pressure) * (1. - pressure) * 55. +
                             (1. - edge) * (profiled ? 5. : 24.) * pressure;
    const double coating = card ? 3. + pressure * (44. - 28. * edge)
        : compliant ? 3. + pressure * (19. - 12. * edge)
        : 3. + pressure * (37. - 29. * edge) + 6.1 * bearing_film;
    const double plane = clearance + (.45 - .20 * edge) * coating;
    const double along_x = pose.x - step.previous.x;
    const double along_y = pose.y - step.previous.y;
    const double advance = std::hypot(along_x, along_y);
    const double transverse_length = std::max(2. * half_depth, 2. * pitch);
    const double length_along_travel = advance > 0. ? std::max(2. * pitch,
        2. * (std::abs(along_x * ux + along_y * uy) * half_width +
              std::abs(along_x * vx + along_y * vy) * half_depth) / advance) : transverse_length;
    const double original_exposure = step.distance / transverse_length;
    const double directional_exposure = step.distance / length_along_travel;
    const double travel_exposure = inclined_foot
        ? original_exposure + (directional_exposure - original_exposure)
        : original_exposure;
    const double blade_dwell = (step.touchdown ? .33 : 0.) + step.elapsed_ms / 48.;
    const double bearing = blade_dwell + travel_exposure;
    const double conductance = inclined_foot
        ? .55 * (1. + 12. * sin_tilt * sin_tilt) : .55;
    const double cross_renewal = std::max(.10, 1. + 0.7225 * bearing_film);
    const double wet_conductance = conductance * (1. - dry_fraction);
    const double release_rate = -std::expm1(-wet_conductance * cross_renewal * bearing);
    const double scrape_rate = -std::expm1(-(1. + 1.65 * edge) * (blade_dwell + original_exposure));
    const double load = std::clamp(tool.retained.amount / tool.capacity, 0., 1.);

    const double dx = pose.x - step.previous.x, dy = pose.y - step.previous.y;
    const double travel = std::hypot(dx, dy);
    const double mx = travel > 0. && !step.touchdown ? dx / travel : 0.;
    const double my = travel > 0. && !step.touchdown ? dy / travel : 0.;
    // Send paint beyond the leading contact zone by a short, fixed reach.
    // All requests are computed before transfer, so the new ridge does not
    // change which existing sites bear on the blade within this sample.
    const double reach = std::max(1., .65 * half_depth / pitch);
    const int tx = int(std::lround(mx * reach)), ty = int(std::lround(my * reach));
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
        local_y -= cross_shift;
        // A slight taper rounds the blade ends. The subcell ramp keeps the
        // edge footprint from disappearing between two material rows.
        const double cap = std::clamp((std::abs(local_x) / half_width - .78) / .22, 0., 1.);
        const double extra = edge_reach > 0.
            ? std::clamp((std::abs(local_y) - half_depth) / edge_reach, 0., 1.) : 0.;
        const double bearing = 1. - .5 * extra * extra * (3. - 2. * extra);
        return bearing * std::clamp(.5 + (half_width - std::abs(local_x)) / pitch, 0., 1.) *
               std::clamp(.5 + (wet_span * (1. - (card ? .08 : .45) * cap) - std::abs(local_y)) / pitch, 0., 1.);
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
            const double film = std::clamp(height - local_clearance + coating, 0., coating);
            // Release into the coating gap, with marginal bearing on raised
            // ground during a feather-light pass.
            double receiving_plane = local_plane;
            double local_release_rate = release_rate;
            if (edge_reach > 1.e-8) {
                // Seat the solid face at its original plane, while allowing
                // the asymmetric exterior lip to retain a thinner moving film.
                const double side = -a / half_width;
                const double ramp = std::clamp((side - .21) / .40, 0., 1.);
                const double heel = ramp * ramp * (3. - 2. * ramp);
                if (tool.knife_profile >= knife_oil_smooth_v2) {
                    // The heel ramp spans .21 to .61. Its midpoint leaves a loaded
                    // span of [-.41, 1] across the blade. A rounded bead meters
                    // release most rapidly at the center during brief contact.
                    const double u = std::clamp((a / half_width - .295) / .705, -1., 1.);
                    const double cross_section = (1. / 3. - u * u) * (1. - heel);
                    const double conductance_factor = std::exp(direction_bearing * cross_section);
                    local_release_rate = -std::expm1(-wet_conductance * cross_renewal * bearing * conductance_factor);
                }
                const double retained_pressure = std::max(pressure, step.held_lip_pressure);
                const double seated_pressure = tool.knife_profile == knife_oil_smooth_v3 ? .60 : .65;
                const double carrying = std::min(1., retained_pressure / seated_pressure) * direction_bearing;
                const double preserve = 1. - carrying * .93 * heel;
                receiving_plane = (local_plane + carrying * -5.) * preserve;
                // The finite film forms at the lip and depletes with travel.
                const double forming = -std::expm1(-step.bearing_time_ms / 130.9759615);
                const double depleting = std::exp(-step.bearing_travel / (tool.width * 1.6569712));
                const double wet_lip = forming * depleting;
                receiving_plane *= 1. - 0.8413702 * heel * heel * (1. - wet_lip);
            }
            if (fringe > 0. || bead > 0.) {
                const double cap = std::clamp((std::abs(a) / half_width - .78) / .22, 0., 1.);
                const double inset = (half_depth * (1. - .45 * cap) - std::abs(b)) / pitch;
                if (fringe > 0.) {
                    const double edge = std::clamp((inset + .5 - .9 * projected_tilt) / fringe, 0., 1.);
                    receiving_plane *= edge * edge * (3. - 2. * edge);
                }
                // Surface tension leaves a narrow bead just inside the free edge.
                const double bead_distance = (inset - (fringe + 1.75)) / 1.7;
                receiving_plane += bead * std::exp(-.5 * bead_distance * bead_distance);
                const double center_film = std::clamp((inset - fringe - 2.) / 6., 0., 1.);
                const double firm_bearing = std::clamp((pressure - .60) / .24, 0., 1.);
                receiving_plane += 3.5 * projected_tilt * center_film * firm_bearing;
            }
            if (bearing_film > 0.) {
                const double rim_fraction = std::clamp((std::abs(b - cross_shift) / working_half - .67) / .36, 0., 1.);
                receiving_plane -= 17.0 * bearing_film * rim_fraction * rim_fraction * (3. - 2. * rim_fraction);
            }
            receiving_plane *= 1. - 0.15 * dry_fraction;
            const double headroom = std::max(0., receiving_plane - height);
            const double excess = std::max(0., height - local_plane);
            double gap = std::min(film, headroom);
            if (inclined_foot && headroom > 0.) {
                // A loaded, unseated toe can bridge the clearance through wet oil
                // crests. Cap each bridge by the local receiving space. Once the
                // coat bears as a connected sheet, its direct displacement remains.
                const double separation = std::max(0., local_clearance - height);
                const double reach = coating / 0.40;
                const double bridge = coating * std::exp(-separation / reach)
                    * -std::expm1(-headroom / reach);
                gap = std::max(gap, bridge);
            }
            const double release = weight * local_release_rate * load_factor * gap * volume_per_um;
            const double target_a = a + pitch * (tx * ux + ty * uy);
            const double target_b = b + pitch * (tx * vx + ty * vy);
            const double front = std::max(0., weight - swept_coverage(target_a, target_b));
            const double moving_depth = std::min(excess, coating);
            const double push = pressure * (compliant ? 1.25 : .28 + .20 * edge) * push_rate * front *
                                moving_depth * volume_per_um;
            double scrape = pressure * (compliant ? .14 + .40 * edge : .18 + .82 * edge) * scrape_rate * weight * excess * volume_per_um;
            // Existing film above the feathered heel can return to the passing wet blade.
            // The ordinary scraper already claims oil above the bulk plane.
            if (edge_reach > 1.e-8) {
                const double heel_excess = std::max(0., std::min(height,local_plane) - receiving_plane);
                const double recovery = -std::expm1(-8.0 * direction_bearing * bearing);
                scrape += weight * pressure * recovery * heel_excess * volume_per_um;
            }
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
    std::sort(contacts.begin(), contacts.end(), [&](const Contact &a, const Contact &b) {
        return a.x * double(tx) + a.y * double(ty) > b.x * double(tx) + b.y * double(ty);
    });
    for (const Contact &site : contacts) {
        if (site.push > 0.)
            tool_push(site.x, site.y, site.x + tx, site.y + ty, site.push, step.time);
    }
}
