// Extended-source visibility on the native free surface. A ray stops at the
// edge of the canvas. A crop restricts receivers but never clips occluders.
struct ShadowOffset {
    int x, y;
    std::ptrdiff_t offset;
    double fx, fy, distance_um;
};

// Integral of the triangular basis used to interpolate between azimuth samples.
inline double angular_integral(double x) {
    if (x <= -1.) return 0.;
    if (x < 0.) return .5 * (1. + x) * (1. + x);
    if (x < 1.) return 1. - .5 * (1. - x) * (1. - x);
    return 1.;
}

struct ShadowRay {
    double angle, weight;
    std::vector<ShadowOffset> offsets;
};

inline std::vector<ShadowRay> shadow_source(double azimuth, double halfwidth) {
    if (halfwidth < 1e-5) return {{azimuth, 1., {}}};
    // Integrate the illuminated sector on a periodic angular grid. A full
    // circle has the same directions and weights at every center azimuth.
    if (halfwidth == 180.) azimuth = 0.;
    const int bins = int(std::ceil(360. / std::min(15., halfwidth / 2.)));
    const double step = 360. / bins;
    const double start = (azimuth - halfwidth) / step;
    const double end = (azimuth + halfwidth) / step;
    std::vector<ShadowRay> rays;
    for (int i = int(std::floor(start)); i <= int(std::ceil(end)); ++i) {
        const double weight = (angular_integral(end-i) - angular_integral(start-i)) / (end-start);
        if (weight <= 0) continue;
        const int bin = (i % bins + bins) % bins;
        const double angle = bin * step;
        const auto existing = std::find_if(rays.begin(), rays.end(), [angle](const ShadowRay &r) {
            return r.angle == angle;
        });
        if (existing == rays.end()) rays.push_back({angle, weight, {}});
        else existing->weight += weight;
    }
    return rays;
}

struct ShadowField {
    static constexpr int tile = 16;
    const float *height;
    int width, height_px, tiles_x;
    std::vector<float> peaks;
    float lowest, highest;

    ShadowField(const float *z, int w, int h) : height(z), width(w), height_px(h),
        tiles_x((w + tile - 1) / tile),
        peaks(size_t(tiles_x) * ((h + tile - 1) / tile)) {
        const int rows = (h + tile - 1) / tile;
        std::vector<float> minima(rows);
        render_rows(0, rows, tile * w, [&](int j) {
            float low = std::numeric_limits<float>::infinity();
            for (int i = 0; i < tiles_x; ++i) {
                // Independent column reductions let the compiler process
                // a whole row of a tile without a dependency per pixel.
                float lows[tile], highs[tile];
                std::fill_n(lows, tile, std::numeric_limits<float>::infinity());
                std::fill_n(highs, tile, -std::numeric_limits<float>::infinity());
                for (int y = j * tile; y < std::min(h, (j+1) * tile); ++y) {
                    const auto *row = z + size_t(y) * w + i * tile;
                    for (int x = 0; x < std::min(tile, w - i * tile); ++x) {
                        lows[x] = std::min(lows[x], row[x]);
                        highs[x] = std::max(highs[x], row[x]);
                    }
                }
                low = std::min(low, *std::min_element(lows, lows + tile));
                peaks[size_t(j) * tiles_x + i] = *std::max_element(highs, highs + tile);
            }
            minima[j] = low;
        });
        lowest = *std::min_element(minima.begin(), minima.end());
        highest = *std::max_element(peaks.begin(), peaks.end());
    }

    // Upper bound on how high any occluder can appear from this cell.
    // One horizontal and one vertical sweep find the maximum height minus
    // a drop per grid step. Manhattan distance is at most sqrt(2) times the
    // distance along a ray. Inside a quadrant it interpolates linearly, so
    // the same bound holds between samples. Keep 0.7 below 1/sqrt(2) to
    // leave room for roundoff. Use the original rays at grazing angles.
    std::vector<uint8_t> candidates(double rise, double bias, bool west, bool east, bool north, bool south) const {
        if (rise <= std::numeric_limits<float>::epsilon() * std::max(std::abs(lowest), std::abs(highest)))
            return {};
        const double drop = .7 * rise;
        std::vector<uint8_t> mask(size_t(width) * height_px);
        // If even the highest peak falls below every receiver in two
        // steps, the sweeps can only mark immediate neighbors. Visit the
        // casters instead when fewer than one tile in eight can contribute.
        const auto active = [&](float peak) { return double(peak) - drop > double(lowest) + bias; };
        if (double(highest) - drop - drop <= lowest &&
            size_t(std::count_if(peaks.begin(), peaks.end(), active)) * 8 < peaks.size()) {
            for (size_t t = 0; t < peaks.size(); ++t) {
                if (!active(peaks[t])) continue;
                const int x0 = int(t % tiles_x) * tile, y0 = int(t / tiles_x) * tile;
                for (int y = y0; y < std::min(y0 + tile, height_px); ++y)
                    for (int x = x0; x < std::min(x0 + tile, width); ++x) {
                        const size_t i = size_t(y) * width + x;
                        const double limit = double(height[i]) - drop;
                        if (limit <= double(lowest) + bias) continue;
                        auto mark = [&](size_t k) { mask[k] |= limit > double(height[k]) + bias; };
                        if (west && x + 1 < width) mark(i + 1);
                        if (east && x > 0) mark(i - 1);
                        if (north && y + 1 < height_px) mark(i + width);
                        if (south && y > 0) mark(i - width);
                    }
            }
            return mask;
        }
        // Beyond this many rows even the highest peak has dropped below
        // the lowest receiver. Start each band that far upstream (plus a
        // row for rounding), so long shadows cross worker boundaries.
        const double distance = (double(highest) - lowest) / drop;
        const int halo = std::min(height_px, 2 + int(std::min(distance, double(height_px))));
        const int rows = std::max(96, halo * 3);
        const int bands = (height_px + rows - 1) / rows;
        std::vector<double> scratch(size_t(bands) * width);
        render_rows(0, bands, (width * height_px) / bands, [&](int band) {
            const int begin = band * rows, end = std::min(begin + rows, height_px);
            double *row = scratch.data() + size_t(band) * width;
            auto sweep = [&](int start, int limit, int step) {
                for (int y = start; y != limit; y += step) {
                    size_t base = size_t(y) * width;
                    if (y == start || !(north || south))
                        std::copy_n(height + base, width, row);
                    else
                        for (int x = 0; x < width; ++x)
                            row[x] = std::max(double(height[base + x]), row[x] - drop);
                    if (west) for (int x = 1; x < width; ++x)
                        row[x] = std::max(row[x], row[x-1] - drop);
                    if (east) for (int x = width - 2; x >= 0; --x)
                        row[x] = std::max(row[x], row[x+1] - drop);
                    if (y < begin || y >= end) continue;
                    for (int x = 0; x < width; ++x)
                        mask[base + x] |= row[x] > double(height[base + x]) + bias;
                }
            };
            // A lamp straddling the horizontal needs one sweep from each side.
            if (north || !south) sweep(std::max(0, begin - halo), end, 1);
            if (south) sweep(std::min(height_px, end + halo) - 1, begin - 1, -1);
        }, 65536u);
        return mask;
    }

    double horizon(int x, int y, const std::vector<ShadowOffset> &ray,
                   double bias, double low_slope, double high_slope) const {
        const float *receiver = height + size_t(y) * width + x;
        const double base = *receiver + bias;
        constexpr size_t segment = 12;
        static_assert(segment < tile);
        double slope = low_slope;
        for (size_t i = 0; i < ray.size(); i += segment) {
            // Conservative bounds on a short, monotone segment and all four
            // bilinear neighbors. Flat tiles cost one comparison per segment.
            const auto &a = ray[i];
            const size_t end = std::min(i + segment, ray.size());
            const auto &b = ray[end - 1];
            const double cutoff = base + slope * a.distance_um;
            if (highest <= cutoff) break;
            const int x0 = std::max(0, x + std::min(a.x, b.x));
            const int y0 = std::max(0, y + std::min(a.y, b.y));
            const int x1 = std::min(width - 1, x + std::max(a.x, b.x) + 1);
            const int y1 = std::min(height_px - 1, y + std::max(a.y, b.y) + 1);
            if (x0 > x1 || y0 > y1) break;
            // Each sample advances at most one pixel per axis. A segment
            // including the bilinear neighbors can touch at most 2×2 tiles.
            const auto *first = peaks.data() + size_t(y0 / tile) * tiles_x;
            const auto *last = peaks.data() + size_t(y1 / tile) * tiles_x;
            const float peak = std::max({first[x0 / tile], first[x1 / tile],
                                         last[x0 / tile], last[x1 / tile]});
            if (peak <= cutoff) continue;
            // Only a segment touching a canvas boundary needs to
            // validate each bilinear neighborhood against that boundary.
            const bool interior = x0 > 0 && x1 < width - 1 && y0 > 0 && y1 < height_px - 1;
            for (size_t j = i; j < end; ++j) {
                const auto &p = ray[j];
                int right = 1, below = width;
                if (!interior) {
                    const int left = x + p.x, top = y + p.y;
                    if (left < 0 || top < 0 || left + p.fx > width - 1 || top + p.fy > height_px - 1)
                        return slope;
                    if (left == width - 1) right = 0;
                    if (top == height_px - 1) below = 0;
                }
                const float *upper = receiver + p.offset;
                const float *lower = upper + below;
                const double h0 = (1 - p.fx) * upper[0] + p.fx * upper[right];
                const double h1 = (1 - p.fx) * lower[0] + p.fx * lower[right];
                slope = std::max(slope, ((1 - p.fy) * h0 + p.fy * h1 - base) / p.distance_um);
                if (slope >= high_slope && slope > low_slope) return slope;
            }
        }
        return slope;
    }
};

inline void cast_oil_shadow(const float *height, int width, int height_px, uint8_t *rgb,
                            int x, int y, int w, int h, double pitch, double azimuth,
                            double halfwidth, double low, double high, double direct, double bias) {
    if (direct == 0 || low == 90) return;
    const ShadowField field(height, width, height_px);
    const double rise = double(field.highest) - field.lowest - bias;
    if (rise <= 0) return;
    const double radians = std::acos(-1.) / 180.;
    const double low_slope = std::tan(low * radians), high_slope = std::tan(high * radians);
    const double floor_weight = std::pow(std::sin(low * radians), 2);
    const double weight_range = std::pow(std::sin(high * radians), 2) - floor_weight;
    double reach = std::hypot(width - 1., height_px - 1.);
    if (low_slope > 0) reach = std::min(reach, rise / (pitch * low_slope));
    if (reach < .5) return;
    bool west = false, east = false, north = false, south = false;
    auto rays = shadow_source(azimuth, halfwidth);
    for (auto &ray : rays) {
        const double angle = ray.angle * radians;
        double dx = std::cos(angle), dy = std::sin(angle);
        if (std::abs(dx) < 1e-14) dx = 0;
        if (std::abs(dy) < 1e-14) dy = 0;
        west |= dx < 0; east |= dx > 0;
        north |= dy < 0; south |= dy > 0;
        for (double d = .5; d <= reach; d += d < 8 ? .5 : 1.) {
            const int ix = int(std::floor(dx * d)), iy = int(std::floor(dy * d));
            ray.offsets.push_back({ix, iy, std::ptrdiff_t(iy) * width + ix,
                                   dx * d - ix, dy * d - iy, d * pitch});
        }
    }
    // A tight crop can trace its few rays directly using the full height field.
    std::vector<uint8_t> mask;
    if (size_t(w) * h * 16 >= size_t(width) * height_px)
        mask = field.candidates(pitch * low_slope, bias, west, east, north, south);
    render_rows(y, h, w, [&](int row) {
        const uint8_t *candidates = mask.empty() ? nullptr : mask.data() + size_t(row) * width;
        for (int col = x; col < x + w; ++col) {
            // Masks contain only 0 and 1. Skip a whole clear run at once.
            if (candidates && !candidates[col]) {
                const auto *next = static_cast<const uint8_t *>(std::memchr(candidates + col, 1, x + w - col));
                if (!next) break;
                col = int(next - candidates);
            }
            auto *pixel = rgb + 3 * (size_t(row - y) * w + col - x);
            double blocked = 0;
            for (const auto &ray : rays) {
                const double s = field.horizon(col, row, ray.offsets, bias, low_slope, high_slope);
                if (s <= low_slope) continue;
                // Integrate cosine-weighted solid angle from the lower edge
                // of the emitter to the horizon. A point source is binary.
                const double s2 = s * s;
                blocked += ray.weight * (weight_range > 0
                    ? std::clamp((s2 / (1 + s2) - floor_weight) / weight_range, 0., 1.)
                    : 1.);
            }
            if (blocked == 0) continue;
            const double gain = 1 - direct * blocked;
            for (int k = 0; k < 3; ++k) pixel[k] = srgb.encode(srgb.decoded[pixel[k]] * gain);
        }
    }, 16384u);
}
