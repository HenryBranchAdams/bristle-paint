// Reference camera for close examination of a relief. Distances at the
// ABI are in millimetres, internally in relief grid pitches. Radiance is
// relative to a perfect diffuser at the target of a unit lamp.
struct Emitter {
    float azimuth, elevation, distance, width, height, roll, x, y, power, bar;
    int columns, rows;
    const float *spectrum;
};
struct Room {
    const Emitter *lights;
    int count, bounces;
    float camera, aperture, subsurface;
    uint32_t seed;
};
inline V3 cross(V3 a, V3 b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
struct Window {
    struct Axis {
        float span, gap, clear;
        int count;
        float position(float u) const {
            return u * clear + std::min(count - 1, int(u * count)) * gap - .5f * span;
        }
        bool open(float x) const {
            x += .5f * span;
            if (x < 0 || x > span)
                return false;
            float pitch = (span + gap) / count;
            return gap == 0 || x - int(x / pitch) * pitch <= pitch - gap;
        }
    };
    V3 center, x, y, axis, white{1, 1, 1};
    Axis u, v;
    const float *spectrum;
    float area, gain, power;
    // Project the clipped spherical polygon onto the unit disk. Each
    // edge contributes half its arc times the z component of its pole.
    double projected(V3 c, float w, float h) const {
        struct Corner {
            double x, y, z;
        };
        auto vertex = [&](double u, double v) -> Corner {
            return {c.x + x.x * u + y.x * v, c.y + x.y * u + y.y * v, c.z + x.z * u + y.z * v};
        };
        Corner verts[4] = {vertex(-w, -h), vertex(w, -h), vertex(w, h), vertex(-w, h)};
        Corner clip[6];
        int n = 0;
        for (int j = 0; j < 4; j++) {
            auto a = verts[j], b = verts[(j + 1) % 4];
            if (a.z > 0)
                clip[n++] = a;
            if ((a.z > 0) != (b.z > 0)) {
                double t = a.z / (a.z - b.z);
                clip[n++] = {a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, 0.};
            }
        }
        double sum = 0;
        for (int k = 0; k < n; k++) {
            auto a = clip[k], b = clip[(k + 1) % n];
            double xx = double(a.y) * b.z - double(a.z) * b.y;
            double yy = double(a.z) * b.x - double(a.x) * b.z;
            double zz = double(a.x) * b.y - double(a.y) * b.x;
            double l = std::sqrt(xx * xx + yy * yy + zz * zz);
            double ab = double(a.x) * b.x + double(a.y) * b.y + double(a.z) * b.z;
            if (l > 0)
                sum += std::atan2(l, ab) * zz / l;
        }
        return .5 * sum;
    }
    Window(const Emitter &w, float mm, float scale) : spectrum(w.spectrum) {
        float rad = pi / 180, a = w.azimuth * rad, e = w.elevation * rad, r = w.roll * rad;
        axis = direction(a, e);
        V3 horizontal = direction(a + .5f * pi, 0), up = cross(axis, horizontal);
        x = horizontal * std::cos(r) + up * std::sin(r);
        y = up * std::cos(r) - horizontal * std::sin(r);
        V3 offset = axis * (w.distance * mm);
        center = offset + V3{w.x * mm - .5f, w.y * mm - .5f, 0};
        u = {w.width * mm, w.bar * mm, (w.width - w.bar * (w.columns - 1)) * mm, w.columns};
        v = {w.height * mm, w.bar * mm, (w.height - w.bar * (w.rows - 1)) * mm, w.rows};
        area = u.clear * v.clear;
        double energy = 0;
        for (int j = 0; j < v.count; j++)
            for (int i = 0; i < u.count; i++) {
                V3 mid = offset + x * u.position((i + .5f) / u.count) + y * v.position((j + .5f) / v.count);
                energy += projected(mid, .5f * u.clear / u.count, .5f * v.clear / v.count);
            }
        if (std::max(u.span, v.span) < .0001f * w.distance * mm)
            energy = area * axis.z / dot(offset, offset);
        if (!(energy > 0))
            throw std::domain_error("degenerate area light");
        power = w.power * scale;
        gain = float(power * pi / energy);
        if (spectrum) {
            white = {};
            for (int k = 0; k < 93; k += 3)
                white = white + V3{spectrum[k], spectrum[k + 1], spectrum[k + 2]};
        }
    }
    // Multiply every solid-angle density by pi to cancel the Lambertian pi.
    float draw(V3 p, float a, float b, V3 &wi) const {
        V3 d = center - p + x * u.position(a) + y * v.position(b);
        float r = dot(d, d);
        if (r < 1e-10f || d.z <= 0)
            return 0;
        wi = d * (1 / std::sqrt(r));
        float cs = dot(wi, axis);
        return cs > 0 ? pi * r / (area * cs) : 0;
    }
    float density(V3 p, V3 wi) const {
        float cs = dot(wi, axis);
        if (cs <= 0 || wi.z <= 0)
            return 0;
        float d = dot(center - p, axis) / cs;
        V3 foot = (p - center) + wi * d;
        if (d <= 0 || !u.open(dot(foot, x)) || !v.open(dot(foot, y)))
            return 0;
        return pi * d * d / (area * cs);
    }
};

// Equal-area samples of the visible GGX cap, following Dupuy & Benyoub
// (2023), https://arxiv.org/abs/2306.05044. Smith masking is correlated.
struct Lobe {
    V3 n, v, t, b;
    float a, nv, gv;
    Lobe(V3 normal, V3 view, float alpha) : n(normal), v(view), a(alpha) {
        t = normalize(std::abs(n.x) < .8f ? V3{0, n.z, -n.y} : V3{n.y, -n.x, 0});
        b = cross(n, t);
        nv = clamp(dot(v, n));
        gv = smith(nv);
    }
    float smith(float cosine) const { return std::sqrt(sq(a) + (1 - sq(a)) * sq(cosine)); }
    V3 cosine(float u, float angle) const {
        return n * std::sqrt(1 - u) + (t * std::cos(angle) + b * std::sin(angle)) * std::sqrt(u);
    }
    V3 visible(float u, float angle, V3 &half) const {
        V3 stretched = (v * a + n * ((1 - a) * nv)) * (1 / gv);
        float z = 1 - u * (1 + clamp(dot(n, stretched)));
        float r = std::sqrt(std::max(0.f, 1 - z * z));
        V3 sum = stretched + (t * std::cos(angle) + b * std::sin(angle)) * r + n * z;
        half = normalize(sum * a + n * ((1 - a) * dot(n, sum)));
        return half * (2 * dot(v, half)) - v;
    }
    float density(V3 m) const {
        float c = clamp(dot(n, m));
        return sq(a / ((1 - c * c) + sq(a * c))) * (.5f / (gv + nv));
    }
    float weight(V3 m, float nl) const {
        return fresnel(dot(v, m)) * (nv + gv) * nl / (gv * nl + smith(nl) * nv);
    }
    // Diffuse exit loss at both ends, with a hemispherical correction.
    float escape() const { return (.962f * 21 / 20) * (1 - fifth(1 - gv)); }
};

// A rank-one lattice with a generator chosen for this sample count.
// Score the short frequencies aliased to DC, weighted by the inverse
// product of their squared orders. Choose independent cyclic shifts
// per pixel and lobe. When a ray reaches another vertex (including
// the lens), permute sample indices as well. Rotating the same point
// set alone leaves the two successive integrals correlated at high spp.
struct Lattice {
    int n;
    std::vector<V2> points;
    std::vector<uint16_t> shuffles;
    explicit Lattice(int count) : n(count), points(n), shuffles(n * 256) {
        int step = 1;
        double error = std::numeric_limits<double>::infinity();
        for (int a = 1; a <= n / 2; a++) {
            if (std::gcd(a, n) != 1)
                continue;
            double cost = 0;
            for (int k = 1; k <= n / 2; k++) {
                int y = (k * a) % n;
                double f = 1. / (k * std::min(y, n - y));
                cost += f * f;
            }
            if (cost < error) {
                step = a;
                error = cost;
            }
        }
        for (int i = 0; i < n; i++)
            points[i] = {float(i) / n, float((i * step) % n) / n};
        for (int j = 0; j < 256; j++) {
            auto *order = shuffles.data() + j * n;
            for (int i = 0; i < n; i++) {
                int x = int((uint64_t(hash(i + j * 9331u)) * (i + 1)) >> 32);
                order[i] = order[x];
                order[x] = uint16_t(i);
            }
        }
    }
    int index(int i, uint32_t key) const { return shuffles[(key >> 24) * n + i]; }
};

struct Sequence {
    const Lattice &table;
    int sample;
    uint32_t key;
    static float shift(float t, uint32_t k) {
        float f = t + float(k >> 8) * 0x1p-24f;
        return std::min(.99999988f, f - std::floor(f));
    }
    V2 pair(uint32_t k) const {
        uint32_t h = key + k * 0xba5edb01u;
        auto p = table.points[sample];
        return {shift(p.x, hash(h)), shift(p.y, hash(h + 137))};
    }
    Sequence fork(uint32_t tag) const {
        auto h = hash(key + tag);
        return {table, table.index(sample, h), h};
    }
};
inline float powerWeight(float p, float q) {
    if (p >= q)
        return 1 / (1 + sq(q / p));
    float a = sq(p / q);
    return a / (a + 1);
}

// Next-event estimation for each emitter, plus a visible-normal sample
// and a cosine sample. Only the former competes with the explicit
// emitter sampler. Secondary surface reflections are transported as RGB;
// colored lamps are integrated against all 31 bands at each encounter.
struct Studio {
    const Plate &s;
    const Light &l;
    const Room &room;
    Intersector trace;
    Lattice table;
    std::vector<Window> windows;
    float mm;
    Studio(const Plate &surface, const Light &options, const Room &setup)
        : s(surface), l(options), room(setup), trace(s), table(l.samples), mm(1000 / s.pitch) {
        for (int i = 0; i < room.count; i++)
            if (l.fill < 1 && room.lights[i].power > 0)
                windows.emplace_back(room.lights[i], mm, 1 - l.fill);
    }
    // Daylight reflected from studio walls with a dark camera bay around
    // the normal. Its cosine-weighted average over a flat card is fill.
    static constexpr float overhead = .085f, rim = 2 * (1 - overhead);
    float sky(float z) const { return z > 0 ? l.fill * (overhead + rim * (1 - sq(clamp(z)))) : 0; }
    // Integrate over the intersection of the upper two hemispheres.
    // Integral(z² * n.w) / pi = (1+n.z)²/8. Use this smooth term as
    // a control variate and sample only the occlusion and Fresnel loss.
    float ambient(float nz) const {
        float g = .5f * (1 + nz);
        return l.fill * g * (overhead + rim - .5f * rim * g);
    }
    Scatter scatter;
    Scatter::Incident incident(int i, int j, const Lattice &lattice) const {
        V3 n;
        float z = s.evaluate(i, j, &n);
        V3 at{float(i), float(j), z};
        V2 uv{at.x, at.y};
        V3 skyColor = s.surface[j * s.w + i].pigment;
        V3 ref = skyColor * l.fill, sum{};
        uint32_t key = hash((j * s.w + i) ^ hash(room.seed + 4682));
        for (size_t k = 0; k < windows.size(); ++k) {
            auto &w = windows[k];
            V3 pigment = w.spectrum ? s.observe(uv, w.spectrum) : skyColor;
            ref = ref + pigment * w.power;
            float flux = 0;
            for (int a = 0; a < lattice.n; ++a) {
                auto q = Sequence{lattice, a, key}.pair(k);
                V3 wi;
                float pdf = w.draw(at, q.x, q.y, wi);
                if (pdf <= 0)
                    continue;
                float nl = clamp(dot(wi, n));
                if (nl > 0 && !trace.bounce(at, wi))
                    flux += w.gain / pdf * nl * (1 - fifth(1 - nl));
            }
            sum = sum + pigment * flux;
        }
        if (l.fill > 0) {
            float flux = lattice.n * ambient(n.z);
            Lobe lobe(n, n, 1);
            for (int a = 0; a < lattice.n; ++a) {
                auto q = Sequence{lattice, a, key}.pair(13);
                V3 wi = lobe.cosine(q.x, 2 * pi * q.y);
                if (wi.z <= 0)
                    continue;
                float loss = trace.bounce(at, wi) ? 1 : fifth(1 - clamp(dot(n, wi)));
                flux -= loss * sky(wi.z);
            }
            sum = sum + skyColor * std::max(0.f, flux);
        }
        return {sum * (1.f / lattice.n), ref, z, 1 / n.z};
    }
    template <class Plane> void prepare(V3 center, V3 eye, const Plane &plane) {
        if (room.subsurface <= 0 || s.paths.empty() || (windows.empty() && l.fill == 0))
            return;
        int left = s.w, right = 0, top = s.h, bottom = 0;
        bool whole = false;
        for (int i : {-1, 1})
            for (int j : {-1, 1}) {
                V3 p = center + plane(.5f * i * l.width, .5f * j * l.height);
                for (int x : {-1, 1})
                    for (int y : {-1, 1}) {
                        float a = room.aperture * .5f * mm;
                        V3 ray = room.camera > 0 ? center - p + eye * (room.camera * mm) + plane(x * a, y * a)
                                                 : eye;
                        if (!(ray.z > .0001f)) {
                            whole = true;
                            continue;
                        }
                        for (float z : {s.ceiling, s.floor}) {
                            V3 q = p + ray * ((z - p.z) / ray.z);
                            auto u = int(std::clamp(q.x, 0.f, s.w - 1.f));
                            auto v = int(std::clamp(q.y, 0.f, s.h - 1.f));
                            left = std::min(left, u);
                            right = std::max(right, u + 1);
                            top = std::min(top, v);
                            bottom = std::max(bottom, v + 1);
                        }
                    }
            }
        int halo = whole ? std::max(s.w, s.h) : int(std::ceil(room.subsurface * 450 / s.pitch)) + 6;
        left = std::max(0, left - halo);
        right = std::min(s.w, right + halo);
        top = std::max(0, top - halo);
        bottom = std::min(s.h, bottom + halo);
        Lattice lattice(std::clamp(l.samples, 8, 64));
        scatter.compute(s, room.subsurface, left, top, right - left, bottom - top,
                        [&](int x, int y) { return incident(x, y, lattice); });
    }
    V3 shade(V2 uv, V3 view, const Sequence &seq, int depth, int count) const {
        V3 normal;
        float z = s.evaluate(uv.x, uv.y, &normal);
        V3 at{uv.x, uv.y, z};
        Sample surface = s.sample(uv.x, uv.y);
        Lobe brdf(normal, view, surface.alpha);
        if (brdf.nv <= 0)
            return {};
        V3 result{}, diffuse{}, direct{};
        std::array<V3, 8> albedo;
        for (size_t i = 0; i < windows.size(); i++)
            albedo[i] = windows[i].spectrum ? s.observe(uv, windows[i].spectrum) : surface.pigment;
        float exit = brdf.escape();
        float base = ambient(normal.z);
        for (int j = 0; j < count; j++) {
            auto rng = count > 1 ? Sequence{table, j, seq.key} : seq;
            V2 uv2;
            for (size_t k = 0; k < windows.size(); k++) {
                const auto &light = windows[k];
                auto q = rng.pair(k);
                V3 wi;
                float pdf = light.draw(at, q.x, q.y, wi);
                if (pdf <= 0)
                    continue;
                float nl = clamp(dot(wi, normal));
                if (nl <= 0 || trace.bounce(at, wi))
                    continue;
                float strength = light.gain / pdf;
                direct = direct + albedo[k] * (strength * nl * (1 - fifth(1 - nl)));
                if (l.gloss <= 0)
                    continue;
                V3 m = normalize(wi + view);
                float p = brdf.density(m);
                float reflected = brdf.weight(m, nl) * powerWeight(pdf, p);
                result = result + light.white * (l.gloss * strength * p * reflected);
            }
            if (l.fill > 0 || depth > 0) {
                auto q = rng.pair(13);
                V3 wi = brdf.cosine(q.x, 2 * pi * q.y);
                float loss = fifth(1 - clamp(dot(normal, wi)));
                float dome = sky(wi.z);
                if (trace.bounce(at, wi, depth ? &uv2 : nullptr)) {
                    if (depth)
                        diffuse = diffuse + shade(uv2, wi * (-1), rng.fork(37), depth - 1, 1) * (1 - loss);
                    loss = 1;
                }
                float light = base - loss * dome;
                direct = direct + surface.pigment * light;
            }
            if (l.gloss > 0) {
                auto q = rng.pair(17);
                V3 m;
                V3 wi = brdf.visible(q.x, 2 * pi * q.y, m);
                float nl = clamp(dot(wi, normal));
                if (nl <= 0)
                    continue;
                float coeff = l.gloss * brdf.weight(m, nl);
                if (trace.bounce(at, wi, depth ? &uv2 : nullptr)) {
                    if (depth)
                        result = result + shade(uv2, wi * (-1), rng.fork(41), depth - 1, 1) * coeff;
                } else {
                    float env = sky(wi.z);
                    V3 light{env, env, env};
                    float p = brdf.density(m);
                    for (const auto &window : windows) {
                        float pdf = window.density(at, wi);
                        if (pdf > 0)
                            light = light + window.white * (window.gain * powerWeight(p, pdf));
                    }
                    result = result + light * coeff;
                }
            }
        }
        auto light = scatter.lookup(uv);
        return (result + (diffuse * surface.pigment + direct * light.local) * exit) * (1.f / count) +
               light.spread * exit;
    }
    void print(uint8_t *out, int nx, int ny) {
        const float deg = pi / 180;
        V3 axis = l.tilt == 0 ? V3{0, 0, 1} : direction(l.bearing * deg, (90 - l.tilt) * deg);
        V3 focus{l.x - .5f, l.y - .5f, 0};
        focus.z = std::isnan(l.focus_um)
                      ? s.evaluate(std::clamp(focus.x, 0.f, s.w - 1.f), std::clamp(focus.y, 0.f, s.h - 1.f))
                      : l.focus_um / s.pitch;
        // Rotate a film-plane displacement by the minimal rotation from
        // the painting normal to the optical axis (zero camera roll).
        auto plane = [&](float x, float y) {
            float z = x * axis.x + y * axis.y;
            return V3{x - z * axis.x / (1 + axis.z), y - z * axis.y / (1 + axis.z), -z};
        };
        prepare(focus, axis, plane);
        auto expose = [&](float value) {
            value *= l.exposure;
            if (value > .78f)
                value = 1 - .22f * .22f / (value - .56f);
            value = clamp(value);
            return uint8_t(.5f + 255 * (value <= .0031308f ? 12.92f * value
                                                           : 1.055f * std::pow(value, 1 / 2.4f) - .055f));
        };
        const float sx = l.width / nx, sy = l.height / ny;
        int lens = room.aperture > 0 ? l.samples : 1;
        render_rows(
            0, ny, nx,
            [&](int j) {
                for (int i = 0; i < nx; i++) {
                    V3 sum{};
                    for (int by = 0; by < l.aa; by++)
                        for (int bx = 0; bx < l.aa; bx++) {
                            V3 pos = focus + plane((i + (bx + .5f) / l.aa - .5f * nx) * sx,
                                                   (j + (by + .5f) / l.aa - .5f * ny) * sy);
                            uint32_t key = hash((uint32_t(j) * nx + i) ^ hash(room.seed + bx + by * l.aa));
                            for (int b = 0; b < lens; b++) {
                                Sequence rng{table, b, key};
                                V3 v = axis;
                                if (room.camera > 0) {
                                    V3 toLens = focus - pos + axis * (mm * room.camera);
                                    if (room.aperture > 0) {
                                        auto q = rng.fork(51).pair(21);
                                        float r = std::sqrt(q.x) * mm * .5f * room.aperture, a = q.y * 2 * pi;
                                        toLens = toLens + plane(r * std::cos(a), r * std::sin(a));
                                    }
                                    v = normalize(toLens);
                                }
                                if (!(v.z >= .01f)) {
                                    sum = sum + V3{.008f, .007f, .006f};
                                    continue;
                                }
                                V2 p{pos.x - v.x * pos.z / v.z, pos.y - v.y * pos.z / v.z};
                                if (!trace.camera(p, v)) {
                                    sum = sum + V3{.008f, .007f, .006f};
                                } else
                                    sum = sum + shade(p, v, rng, room.bounces, l.samples / lens);
                            }
                        }
                    V3 c = sum * (1.f / (lens * sq(float(l.aa))));
                    uint8_t *pixel = out + 3 * (j * nx + i);
                    pixel[0] = expose(c.x);
                    pixel[1] = expose(c.y);
                    pixel[2] = expose(c.z);
                }
            },
            256);
    }
};
