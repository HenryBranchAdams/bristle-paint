// Extended-source visibility on the native free surface. A ray stops at the
// edge of the canvas. A crop restricts receivers but never clips occluders.
struct ShadowOffset {
    int x, y;
    double fx, fy, distance_um;
};

struct ShadowField {
    static constexpr int tile = 16;
    const float *height;
    int width, height_px, tiles_x;
    std::vector<float> peaks;
    float lowest, highest;

    ShadowField(const float *z, int w, int h) : height(z), width(w), height_px(h),
        tiles_x((w + tile - 1) / tile),
        peaks(size_t(tiles_x) * ((h + tile - 1) / tile), -std::numeric_limits<float>::infinity()),
        lowest(z[0]), highest(z[0]) {
        for (int y = 0; y < h; ++y) {
            for (int x = 0; x < w; ++x) {
                const float value = z[size_t(y) * w + x];
                float &peak = peaks[size_t(y / tile) * tiles_x + x / tile];
                peak = std::max(peak, value);
                lowest = std::min(lowest, value);
                highest = std::max(highest, value);
            }
        }
    }

    double horizon(int x, int y, const std::vector<ShadowOffset> &ray,
                   double bias, double low_slope, double high_slope) const {
        const double base = height[size_t(y) * width + x] + bias;
        double slope = low_slope;
        for (size_t i = 0; i < ray.size(); i += 12) {
            // Conservative bounds on a short, monotone segment and all four
            // bilinear neighbors. Flat tiles cost one comparison per segment.
            const auto &a = ray[i];
            const size_t end = std::min(i + 12, ray.size());
            const auto &b = ray[end - 1];
            const double cutoff = base + slope * a.distance_um;
            if (highest <= cutoff) break;
            const int x0 = std::max(0, x + std::min(a.x, b.x));
            const int y0 = std::max(0, y + std::min(a.y, b.y));
            const int x1 = std::min(width - 1, x + std::max(a.x, b.x) + 1);
            const int y1 = std::min(height_px - 1, y + std::max(a.y, b.y) + 1);
            if (x0 > x1 || y0 > y1) break;
            float peak = -std::numeric_limits<float>::infinity();
            for (int ty = y0 / tile; ty <= y1 / tile; ++ty)
                for (int tx = x0 / tile; tx <= x1 / tile; ++tx)
                    peak = std::max(peak, peaks[size_t(ty) * tiles_x + tx]);
            if (peak <= cutoff) continue;
            for (size_t j = i; j < end; ++j) {
                const auto &p = ray[j];
                const int left = x + p.x, top = y + p.y;
                if (left < 0 || top < 0 || left + p.fx > width - 1 || top + p.fy > height_px - 1)
                    break;
                const int right = std::min(left + 1, width - 1);
                const int bottom = std::min(top + 1, height_px - 1);
                const float *upper = height + size_t(top) * width;
                const float *lower = height + size_t(bottom) * width;
                const double h0 = (1 - p.fx) * upper[left] + p.fx * upper[right];
                const double h1 = (1 - p.fx) * lower[left] + p.fx * lower[right];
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
    const int count = halfwidth == 0 ? 1 : 5;
    std::vector<std::vector<ShadowOffset>> rays(count);
    for (int i = 0; i < count; ++i) {
        const double angle = (azimuth + (count == 1 ? 0 : halfwidth * (i * .5 - 1))) * radians;
        double dx = std::cos(angle), dy = std::sin(angle);
        if (std::abs(dx) < 1e-14) dx = 0;
        if (std::abs(dy) < 1e-14) dy = 0;
        for (double d = .5; d <= reach; d += d < 8 ? .5 : 1.) {
            const int ix = int(std::floor(dx * d)), iy = int(std::floor(dy * d));
            rays[i].push_back({ix, iy, dx * d - ix, dy * d - iy, d * pitch});
        }
    }
    for (int row = y; row < y + h; ++row) {
        for (int col = x; col < x + w; ++col, rgb += 3) {
            double blocked = 0;
            for (const auto &ray : rays) {
                const double s = field.horizon(col, row, ray, bias, low_slope, high_slope);
                if (s <= low_slope) continue;
                // Integrate cosine-weighted solid angle from the lower edge
                // of the emitter to the horizon. A point source is binary.
                const double s2 = s * s;
                blocked += weight_range > 0
                    ? std::clamp((s2 / (1 + s2) - floor_weight) / weight_range, 0., 1.)
                    : 1.;
            }
            if (blocked == 0) continue;
            const double gain = 1 - direct * blocked / count;
            for (int k = 0; k < 3; ++k) rgb[k] = srgb.encode(srgb.decoded[rgb[k]] * gain);
        }
    }
}
