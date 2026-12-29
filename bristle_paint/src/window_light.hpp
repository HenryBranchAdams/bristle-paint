// Orthographic print under a broad studio window. Slopes and their spread
// come from the deposited surface. Only the cotton is reconstructed at the
// scan pitch. Pigment, film thickness and brush edges are never resampled.
struct WindowLight {
    double ux, uy, lx, ly, lz, hx, hy, hz, fill, scale, depth, reference;
    WindowLight(double pitch, double azimuth, double elevation, double ambient,
                double slope_gain, double wet_depth) {
        const double radians = std::acos(-1.) / 180.;
        ux = std::cos(azimuth * radians);
        uy = std::sin(azimuth * radians);
        lx = ux * std::cos(elevation * radians);
        ly = uy * std::cos(elevation * radians);
        lz = std::sin(elevation * radians);
        hz = std::sqrt(.5 * (1. + lz));
        hx = lx / (2. * hz);
        hy = ly / (2. * hz);
        fill = ambient;
        scale = slope_gain / pitch;
        depth = wet_depth;
        reference = std::max(.2, fill + (1. - fill) * lz);
    }

    double specular(double sx, double sy, double xx, double xy, double yy,
                    double alpha, double incident, double view) const {
        if (incident <= 0.) return 0.;
        // Approximate the window's angular extent with an ellipse in
        // half-vector space. Its wider axis runs across the light direction.
        constexpr double breadth = .058, width = .135;
        constexpr double delta = width * width - breadth * breadth;
        const double along = alpha * alpha + breadth * breadth;
        // Add the slope covariance of a pixel footprint (H H^T, where H
        // is the height Hessian). Cap extreme steps at a brush's cut edge
        // so the smaller axis stays resolved in the determinant.
        const double limit = std::max({1., std::abs(xx), std::abs(xy), std::abs(yy)});
        const double variance = .093 / (limit * limit);
        const double a = along + delta * uy * uy + variance * (xx * xx + xy * xy);
        const double b = -delta * ux * uy + variance * (xx + yy) * xy;
        const double c = along + delta * ux * ux + variance * (yy * yy + xy * xy);
        const double det = a * c - b * b;
        const double halfway = std::clamp((incident + view) / (2. * hz), 0., 1.);
        const double rx = hx + hz * sx, ry = hy + hz * sy;
        const double inv = (c * rx * rx + a * ry * ry - 2. * b * rx * ry)
                         / (det * std::max(1.e-20, rx * rx + ry * ry));
        const double q = halfway * halfway + (1. - halfway * halfway) * inv;
        const double k = (1. + alpha) * (1. + alpha) * .125;
        const double smith = incident / ((incident * (1. - k) + k) * (view * (1. - k) + k));
        const double spec = smith / (std::sqrt(det) * q * q);
        // Subtract the response of level paint in the same light. This
        // keeps dark passages dark, including under a high, broad source.
        const double base = hz * hz + (1. - hz * hz) / along;
        const double level = (lz / (lz * (1. - k) + k)) / (std::sqrt(along * (along + delta)) * base * base);
        return .0136 * std::max(0., spec - level);
    }

    void shade(uint8_t *pixel, const double z[3][3], double thickness, double alpha) const {
        const double tl = z[0][0], t = z[0][1], tr = z[0][2];
        const double l = z[1][0], center = z[1][1], r = z[1][2];
        const double bl = z[2][0], d = z[2][1], br = z[2][2];
        const double sx = ((tr - tl) + 2. * (r - l) + (br - bl)) * scale / 8.;
        const double sy = ((bl - tl) + 2. * (d - t) + (br - tr)) * scale / 8.;
        const double xx = (r - 2. * center + l) * scale;
        const double yy = (t - 2. * center + d) * scale;
        const double xy = (br - bl - tr + tl) * scale * .25;
        const double oil = -std::expm1(-thickness / depth);
        const double view = 1. / std::sqrt(1. + sx * sx + sy * sy);
        const double incident = (lz - lx * sx - ly * sy) * view;
        const double pit = std::max(0., xx) + std::max(0., yy);
        const double cavity = .25 * pit * pit / (2. + pit * pit);
        const double key = (1. - fill) * (.75 + .25 * oil);
        double light = std::max(fill * .72, 1. + key * ((std::max(0., incident) - lz) / reference - cavity));
        const double spec = oil > 0. ? (1. - fill) * oil *
            specular(sx, sy, xx, xy, yy, alpha, incident, view) / reference : 0.;
        // Compress positive diffuse gain once for all three components
        // before adding the neutral reflection in linear light.
        const double peak = srgb.decoded[std::max({pixel[0], pixel[1], pixel[2]})];
        if (light > 1.) {
            const double room = 1. - peak;
            light = 1. + (light - 1.) * room / (room + peak * (light - 1.));
        }
        const double reflection = spec / (1. + spec);
        for (int k = 0; k < 3; ++k) {
            const double pigment = srgb.decoded[pixel[k]] * light;
            pixel[k] = srgb.encode(pigment + reflection * (1. - pigment));
        }
    }
};

// A separable tent over the repeated samples of the cotton scan. Use the
// shadow buffer for the horizontal pass before writing the combined relief.
void window_ground(const Engine &e, float *scratch, float *cotton, int nx, int ny) {
    if (nx == 1 && ny == 1) {
        render_rows(0, e.h, e.w, [&](int y) {
            const size_t offset = size_t(y) * e.w;
            for (int x = 0; x < e.w; ++x) cotton[offset + x] = e.canvas[offset + x].ground_um;
        });
        return;
    }
    render_rows(0, e.h, e.w, [&](int y) {
        const size_t offset = size_t(y) * e.w;
        for (int x = 0; x < e.w; ++x) {
            double sum = 0.;
            for (int i = 1 - nx; i < nx; ++i)
                sum += (nx - std::abs(i)) * e.canvas[offset + std::clamp(x + i, 0, e.w - 1)].ground_um;
            scratch[offset + x] = float(sum / (nx * nx));
        }
    });
    render_rows(0, e.h, e.w, [&](int y) {
        for (int x = 0; x < e.w; ++x) {
            double sum = 0.;
            for (int j = 1 - ny; j < ny; ++j)
                sum += (ny - std::abs(j)) * scratch[size_t(std::clamp(y + j, 0, e.h - 1)) * e.w + x];
            cotton[size_t(y) * e.w + x] = float(sum / (ny * ny));
        }
    });
}
