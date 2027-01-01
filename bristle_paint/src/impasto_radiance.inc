// A spatially varying irradiance also samples the spread of each
// column's return. Match the long-wavelength derivative of the slab
// response. For a sideways wave number k, the internal admittance
// changes from Y to Y + conductivity * k^2 at first order. Thus
//   r(k) = t (1-Y(k))/(t+Y(k)) = r(0) (1 - length^2 k^2) + ...
// Retain -dr/d(k^2) divided by r, integrated in three broad spectral
// bands. Positive observer weights keep each transport length real.
// On drying, retain these moments. The buried contribution passes
// through the new film twice. Lengths squared are in um^2 before
// applying the lateral coupling.
V3 footprint(int index, const Column &column) const {
    V3 old = bed.moment(index);
    if (bed[index].wet() <= 0)
        return old;
    constexpr float t = pigments == 20 ? .51f / 1.49f : 1.f;
    V3 num{}, den{};
    for (int k = 0; k < 31; k++) {
        const auto &path = column.paths;
        float base = column.reflectance[k];
        float y = (1 - base) / (1 + base);
        float weight = t * (1 + t) / sq(t + y);
        float transfer = 0;
        if (bed.dried) {
            const auto *base = bed.spectrum(index);
            float r = base ? (*base)[k] * (1.f / 65535) : palette.paper[k];
            float load = (1 - r) / (1 + r);
            transfer = path.transmission[k] * (t + load) * (1 - load) / (1 + t);
        }
        float strength = std::min(path.conductivity[k], 2 * sq(path.depth[k]));
        auto v = palette.observer[k];
        V3 color{std::max(0.f, v.x), std::max(0.f, v.y), std::max(0.f, v.z)};
        den = den + color * Palette::external(base);
        num = num + color * (old * transfer + V3{strength, strength, strength}) * weight;
    }
    auto ratio = [](float a, float b) { return std::min(40000.f, a / std::max(1e-6f, b)); };
    return {ratio(num.x, den.x), ratio(num.y, den.y), ratio(num.z, den.z)};
}

// Balance the net vertical current with lateral fluxes between
// participating layers. For internal reflectance r the column load
// is Y=(1-r)/(1+r), and the boundary admittance is t=(1-f)/(1+f)
// for internal interface reflectance f. Under uniform illumination
// (t+Y)F + sum G_ij(F_i-F_j) = 1+t. The external diffuse return is
// t(F-1). Symmetric positive G preserves the maximum principle.
//
// This approximates lateral exchange in the material. The directional
// surface light, visibility and dielectric reflection are evaluated
// separately at observation time.
template <class Output> void illuminate(float coupling, const Output &write,
                                           int left = 0, int top = 0, int width = 0, int height = 0) const {
    if (!width)
        width = w;
    if (!height)
        height = h;
    // Reading the full optical field must not pin every buried coat.
    // Each stripe still uses the same exterior stencil on either side.
    if (!bed.scratch.empty() && width * height > 524288 && height > 1) {
        int rows = std::max(1, 524288 / width);
        for (int y = top; y < top + height; y += rows) {
            illuminate(coupling, write, left, y, width, std::min(rows, top + height - y));
            cool(true);
        }
        return;
    }
    if (coupling == 0) {
        render_rows(top, height, width, [&](int y) {
            for (int i = y * w + left; i < y * w + left + width; ++i)
                write(i, reflectance(i), V3{});
        });
        return;
    }
    const int sweeps = std::clamp(int(std::ceil(128 / pitch)), 2, 18);
    constexpr int span = 136;
    constexpr float t = pigments == 20 ? .51f / 1.49f : 1.f;
    int nx = (width + span - 1) / span, ny = (height + span - 1) / span;
    std::atomic<bool> failed{false};
    // Jacobi has finite propagation per sweep. A halo as wide as the
    // iteration count makes tile boundaries invisible, including when
    // the shape of the work queue or the thread count changes.
    render_rows(
        0, ny * nx, span * span,
        [&](int tile) {
            if (failed.load())
                return;
            try {
                int x0 = left + (tile % nx) * span, y0 = top + (tile / nx) * span;
                int x1 = std::min(left + width, x0 + span), y1 = std::min(top + height, y0 + span);
                int l = std::max(0, x0 - sweeps), r = std::min(w, x1 + sweeps);
                int a = std::max(0, y0 - sweeps), b = std::min(h, y1 + sweeps);
                int width = r - l, height = b - a, count = width * height;
                std::vector<Column> col(count);
                for (int j = a; j < b; ++j)
                    for (int i = l; i < r; ++i) {
                        auto &cell = col[(j - a) * width + (i - l)];
                        cell.reflectance = reflectance(j * w + i, &cell.paths);
                        cell.height = bed[j * w + i].height();
                        cell.moment = footprint(j * w + i, cell);
                    }
                // A zero halo represents a closed boundary (no edge flux).
                struct Face {
                    float right, down, src, inv, load, depth;
                };
                const int stride = width + 2, size = stride * (height + 2);
                std::vector<Face> fields(size);
                std::vector<float> prev(size), next(size);
                for (int k = 0; k < 31; ++k) {
                    for (int j = 0; j < height; j++)
                        for (int i = 0; i < width; i++) {
                            const auto &c = col[j * width + i];
                            int m = (j + 1) * stride + i + 1;
                            float depth = c.paths.depth[k];
                            auto &f = fields[m];
                            // The ballistic limit bounds the footprint of a
                            // weakly scattering layer by its own thickness.
                            f.load = std::min(c.paths.conductivity[k], 2 * sq(depth));
                            f.depth = depth;
                            float base = c.reflectance[k];
                            f.inv = t + (1 - base) / (1 + base);
                            f.src = 1 + t;
                            prev[m] = f.src / f.inv;
                        }
                    for (int j = 0; j < height; j++)
                        for (int i = 0; i < width; i++) {
                            int m = (j + 1) * stride + i + 1;
                            int u = j * width + i;
                            Face &f = fields[m];
                            auto contact = [&](int step, int offset) {
                                auto &g = fields[m + step];
                                float dz = col[u].height - col[u + offset].height;
                                float high = dz >= 0 ? f.depth : g.depth;
                                float overlap = high / (high + std::abs(dz) + 1e-6f);
                                return (2 * coupling / sq(pitch)) * overlap *
                                       (f.load * g.load / (f.load + g.load + 1e-9f));
                            };
                            f.right = i + 1 < width ? contact(1, 1) : 0;
                            f.down = j + 1 < height ? contact(stride, width) : 0;
                            f.inv = 1 / (f.inv + f.right + f.down + fields[m - 1].right +
                                         fields[m - stride].down);
                        }
                    for (int pass = 0; pass < sweeps; pass++) {
                        for (int j = 0; j < height; j++) {
                            int left = (j + 1) * stride + 1;
                            for (int m = left; m < left + width; m++) {
                                const Face &f = fields[m];
                                float sum =
                                    f.src + fields[m - 1].right * prev[m - 1] + f.right * prev[m + 1] +
                                    fields[m - stride].down * prev[m - stride] + f.down * prev[m + stride];
                                next[m] = mix(prev[m], sum * f.inv, .76f);
                            }
                        }
                        std::swap(prev, next);
                    }
                    for (int j = y0 - a; j < y1 - a; j++)
                        for (int i = x0 - l; i < x1 - l; i++) {
                            float f = prev[(j + 1) * stride + i + 1];
                            auto &c = col[j * width + i];
                            if (c.paths.conductivity[k] > 0) {
                                // Recover internal reflectance before setting
                                // another film over this one.
                                float u = clamp(t * (f - 1));
                                c.reflectance[k] = u / (t * 2 / (1 + t) + (1 - t) / (1 + t) * u);
                            }
                        }
                }
                for (int j = y0; j < y1; ++j)
                    for (int i = x0; i < x1; ++i) {
                        auto &c = col[(j - a) * width + i - l];
                        write(j * w + i, c.reflectance, c.moment);
                    }
            } catch (const std::bad_alloc &) {
                failed.store(true);
            }
        },
        span * span);
    if (failed.load())
        throw std::bad_alloc();
}
