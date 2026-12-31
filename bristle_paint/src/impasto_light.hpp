#include "impasto_relief.hpp"

struct Light {
    float azimuth, elevation, radius, fill, gloss;
    float x, y, width, height, tilt, bearing, exposure;
    float focus_um;
    int samples, aa;
    const float *spectrum;
};
inline V3 direction(float az, float el) {
    return {std::cos(az) * std::cos(el), std::sin(az) * std::cos(el), std::sin(el)};
}
inline float fifth(float x) {
    return sq(sq(x)) * x;
}
inline float fresnel(float x) {
    return .038f + .962f * fifth(1 - clamp(x));
}

struct Lamp {
    struct Ray {
        V3 wi, h, delta;
        float f;
    };
    V3 v, white{1, 1, 1};
    const float *spectrum;
    float ambient, spec, normalizer;
    std::vector<Ray> rays;
    Lamp(const Light &light) {
        const float deg = pi / 180, az = light.azimuth * deg, el = light.elevation * deg;
        v = light.tilt == 0 ? V3{0, 0, 1} : direction(light.bearing * deg, (90 - light.tilt) * deg);
        V3 l = direction(az, el);
        ambient = light.fill;
        spectrum = light.spectrum;
        if (spectrum) {
            white = {};
            for (int k = 0; k < 93; k += 3)
                white = white + V3{spectrum[k], spectrum[k + 1], spectrum[k + 2]};
        }
        spec = light.gloss;
        V3 a = direction(az + pi * .5f, 0), b = direction(az, el + pi * .5f);
        normalizer = 0;
        for (int j = 0; j < light.samples; ++j) {
            float c =
                1 - (1 - std::cos(light.radius * deg)) * (light.samples == 1 ? 0 : (j + .5f) / light.samples);
            float r = std::sqrt(std::max(0.f, 1 - c * c)), t = j * 2.39996323f;
            V3 wi = l * c + a * (r * std::cos(t)) + b * (r * std::sin(t));
            if (wi.z <= 0)
                continue;
            V3 h = normalize(v + wi);
            float dh = std::max(1e-7f, std::max(std::abs(wi.x), std::abs(wi.y)));
            rays.push_back({wi, h, wi * (1 / dh), fresnel(dot(v, h))});
            normalizer += wi.z;
        }
        normalizer = (1 - ambient) / std::max(1e-5f, normalizer);
    }
};

struct Sample {
    V3 pigment;
    float alpha;
    V3 bounce;
    float sky;
};
struct Plate : Relief {
    float pitch;
    std::vector<Sample> surface;
    using Bands = std::array<uint16_t, 31>;
    std::vector<Bands> bands;
    std::vector<V3> paths;
    Plate(int w, int h, float pitch, bool spectral)
        : Relief(w, h), pitch(pitch), surface(size_t(w) * h), bands(spectral ? size_t(w) * h : 0) {}
    // Observe the finished layer stack, before RGB gamut clipping. The
    // filter affects the lamp only. The diffuse sky remains daylight.
    V3 observe(V2 p, const float *spectrum) const {
        float x = std::clamp(p.x, 0.f, w - 1.f), y = std::clamp(p.y, 0.f, h - 1.f);
        int i = int(x), j = int(y);
        auto *a = &bands[j * w + i];
        auto *b = a + (j + 1 < h ? w : 0);
        int right = i + 1 < w;
        V3 sum{};
        for (int k = 0; k < 31; k++) {
            float q = a[0][k];
            if (x != i || y != j)
                q = mix(mix(q, a[right][k], x - i), mix(b[0][k], b[right][k], x - i), y - j);
            const float *s = spectrum + 3 * k;
            sum = sum + V3{s[0], s[1], s[2]} * (q / 65535);
        }
        return sum;
    }
    void build(int left, int top, int width, int height) {
        // For moving steel the reflectance changes only at touched sites.
        // Refresh the diffuse integral over its complete stencil. Direct
        // rays may cross the whole panel, so rebuild all geometric bounds.
        pyramid.clear();
        floor = ceiling = 0;
        prepare();
        // For the broad diffuse source approximate the horizon integral.
        // Weight of a blocked sector above a horizontal patch is sin²(el).
        // Retain some of that incident energy as one diffuse color bounce.
        constexpr int reach = 61;
        int right = std::min(w, left + width + reach), bottom = std::min(h, top + height + reach);
        left = std::max(0, left - reach);
        top = std::max(0, top - reach);
        render_rows(top, bottom - top, right - left, [&](int j) {
            constexpr int ring[8][2] = {{1, 0}, {1, 1}, {0, 1}, {-1, 1}, {-1, 0}, {-1, -1}, {0, -1}, {1, -1}};
            for (int i = left; i < right; ++i) {
                auto &s = surface[j * w + i];
                float block = 0;
                V3 bounce{};
                float g = cell(i, j);
                for (auto &dir : ring) {
                    float slope = 0;
                    int blocker = j * w + i;
                    for (int d : {1, 2, 4, 7, 12, 21, 36, reach}) {
                        int x = i + dir[0] * d, y = j + dir[1] * d;
                        if (x < 0 || y < 0 || x >= w || y >= h)
                            break;
                        float m = (cell(x, y) - g) / d;
                        if (m > slope) {
                            slope = m;
                            blocker = y * w + x;
                        }
                    }
                    float q = sq(slope) / (sq(slope) + (dir[0] && dir[1] ? 2 : 1));
                    block += q;
                    bounce = bounce + surface[blocker].pigment * q;
                }
                s.sky = 1 - block * .125f;
                s.bounce = bounce * (.62f / 8);
            }
        });
    }
    void build() { build(0, 0, w, h); }
    Sample sample(float x, float y) const {
        x = std::clamp(x, 0.f, w - 1.f);
        y = std::clamp(y, 0.f, h - 1.f);
        int i = int(x), j = int(y);
        auto interp = [](const Sample &a, const Sample &b, float t) {
            return Sample{mix(a.pigment, b.pigment, t), mix(a.alpha, b.alpha, t), mix(a.bounce, b.bounce, t),
                          mix(a.sky, b.sky, t)};
        };
        const auto *a = &surface[j * w + i];
        if (x == i && y == j)
            return *a;
        auto *b = a + (j + 1 < h ? w : 0);
        int right = i + 1 < w;
        return interp(interp(a[0], a[right], x - i), interp(b[0], b[right], x - i), y - j);
    }
    V3 shade(V2 p, const Lamp &lamp) const {
        Sample c = sample(p.x, p.y);
        V3 n;
        float h = evaluate(p.x, p.y, &n);
        float nv = std::max(.0001f, dot(n, lamp.v)), a2 = sq(c.alpha);
        float gv = std::sqrt(a2 + (1 - a2) * sq(nv));
        float diffuse = 0, specular = 0;
        if (lamp.normalizer > 0)
            for (const auto &ray : lamp.rays) {
                float nl = dot(n, ray.wi);
                if (nl <= 0 || !visible({p.x, p.y, h}, ray.delta))
                    continue;
                // Dielectric interface. Height-correlated Smith masking
                // and GGX distribution. Divide by the same pi as diffuse.
                diffuse += nl * (1 - fifth(1 - nl));
                float nh = clamp(dot(n, ray.h));
                float distribution = a2 / sq(1 - (1 - a2) * sq(nh));
                float gl = std::sqrt(a2 + (1 - a2) * sq(nl));
                specular += .5f * distribution * ray.f * nl / (gv * nl + gl * nv);
            }
        V3 direct = lamp.spectrum ? observe(p, lamp.spectrum) : c.pigment;
        float d = lamp.ambient * (.65f + .35f * n.z) * c.sky;
        V3 sky = V3{d, d, d} + c.bounce * lamp.ambient;
        // Grazing rays at the paint-air interface see the environment in
        // reflection. Integrate over the rough lobe, including the sky,
        // instead of letting the diffuse Fresnel exit loss go to black.
        float edge = fifth(1 - clamp(gv));
        V3 color = (direct * (diffuse * lamp.normalizer) + c.pigment * sky) * (1 - edge);
        float s = specular * lamp.normalizer * lamp.spec;
        float reflected = .038f + .962f * edge;
        float viewSky = ramp((2 * nv * n.z - lamp.v.z + .35f) / .8f);
        V3 reflectedSky = mix(sky * .31f, sky, viewSky);
        return color + lamp.white * s + reflectedSky * (reflected * lamp.spec);
    }
    void print(uint8_t *out, int nx, int ny, const Light &l) const {
        Lamp lamp(l);
        V3 v = lamp.v;
        float focus = std::isnan(l.focus_um)
                          ? evaluate(std::clamp(l.x - .5f, 0.f, w - 1.f), std::clamp(l.y - .5f, 0.f, h - 1.f))
                          : l.focus_um / pitch;
        auto expose = [&](float value) {
            value *= l.exposure;
            if (l.samples && value > .78f)
                value = 1 - .22f * .22f / (value - .56f);
            value = clamp(value);
            return uint8_t(.5f + 255 * (value <= .0031308f ? 12.92f * value
                                                           : 1.055f * std::pow(value, 1 / 2.4f) - .055f));
        };
        float sx = l.width / nx, sy = l.height / ny;
        render_rows(
            0, ny, nx,
            [&](int j) {
                for (int i = 0; i < nx; ++i) {
                    V3 sum{};
                    for (int by = 0; by < l.aa; ++by)
                        for (int bx = 0; bx < l.aa; ++bx) {
                            float x = (i + (bx + .5f) / l.aa - .5f * nx) * sx;
                            float y = (j + (by + .5f) / l.aa - .5f * ny) * sy;
                            float stretch = ((x * v.x + y * v.y) / (1 + v.z) - focus) / v.z;
                            V2 p{x + l.x - .5f + stretch * v.x, y + l.y - .5f + stretch * v.y};
                            if (l.tilt && !hit(p, v)) {
                                sum = sum + V3{.008f, .007f, .006f};
                                continue;
                            }
                            p.x = std::clamp(p.x, -.5f, w - .5f);
                            p.y = std::clamp(p.y, -.5f, h - .5f);
                            if (l.samples)
                                sum = sum + shade(p, lamp);
                            else
                                sum = sum +
                                      (lamp.spectrum ? observe(p, lamp.spectrum) : sample(p.x, p.y).pigment);
                        }
                    V3 c = sum * (1.f / sq(float(l.aa)));
                    uint8_t *p = out + 3 * (j * nx + i);
                    p[0] = expose(c.x);
                    p[1] = expose(c.y);
                    p[2] = expose(c.z);
                }
            },
            1024);
    }
};
