// A finite-volume oil panel. Lengths in the plane are in cell pitches,
// elevations in micrometres. One unit of inventory is 1 um * cell area.
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <memory>
#include <mutex>
#include <new>
#include <numeric>
#include <stdexcept>
#include <string>
#include <system_error>
#include <thread>
#include <type_traits>
#include <vector>
#ifdef __linux__
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>
#endif

namespace impasto {
#include "parallel_rows.hpp"
// The journal version chooses the solver before growing the first tuft.
// Archives v1 and v2 keep their original quadrature and material transport.
#ifdef BP_FIBRES
constexpr bool fibres = true;
#else
constexpr bool fibres = false;
#endif
#ifdef BP_SWEPT
constexpr bool swept_toe = true;
#else
constexpr bool swept_toe = false;
#endif
constexpr float pi = 3.14159265358979323846f;
inline float clamp(float x) {
    return std::clamp(x, 0.f, 1.f);
}
inline float ramp(float x) {
    x = clamp(x);
    return x * x * (3 - 2 * x);
}
inline float sq(float x) {
    return x * x;
}
inline float mix(float x, float y, float a) {
    return x + (y - x) * a;
}
inline uint32_t hash(uint32_t n) {
    n ^= n >> 16;
    n *= 0x7feb352du;
    n ^= n >> 15;
    n *= 0x846ca68bu;
    return n ^ (n >> 16);
}
inline float random_signed(uint32_t n) {
    return float(hash(n) >> 8) * (1.f / 8388608.f) - 1;
}
inline float noise(float x, uint32_t seed) {
    int i = int(std::floor(x));
    return mix(random_signed(seed + i), random_signed(seed + i + 1), ramp(x - i));
}
inline float field(float x, float y, uint32_t seed) {
    int j = int(std::floor(y));
    auto row = [&](int k) { return noise(x, seed + uint32_t(k) * 0x9e3779b9u); };
    return mix(row(j), row(j + 1), ramp(y - j));
}
struct V2 {
    float x, y;
    V2 operator+(V2 b) const { return {x + b.x, y + b.y}; }
    V2 operator-(V2 b) const { return {x - b.x, y - b.y}; }
    V2 operator*(float a) const { return {x * a, y * a}; }
    float norm() const { return std::sqrt(x * x + y * y); }
};
struct V3 {
    float x, y, z;
    V3 operator+(V3 b) const { return {x + b.x, y + b.y, z + b.z}; }
    V3 operator-(V3 b) const { return {x - b.x, y - b.y, z - b.z}; }
    V3 operator*(float a) const { return {x * a, y * a, z * a}; }
    V3 operator*(V3 b) const { return {x * b.x, y * b.y, z * b.z}; }
};
inline float dot(V3 a, V3 b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
inline V3 normalize(V3 a) {
    return a * (1 / std::sqrt(dot(a, a)));
}
inline V3 mix(V3 a, V3 b, float t) {
    return a + (b - a) * t;
}

// No RGB averaging during transport. Each entry is extensive, so even
// splitting a partially mixed filament takes only a scalar multiplication.
// Specialize the transport vector for either the measured historical
// palette or the five Winton paints plus a nine-term RGB expansion.
#ifdef BP_REVIGO
constexpr int pigments = 20;
#else
constexpr int pigments = 14;
#endif
struct Oil {
    // Keep the volume of studio metamers as well as their nine
    // spectral coefficients. They must move as one constituent.
    static constexpr int size = 2 + pigments + (pigments == 14);
    static constexpr int tubes = pigments == 14 ? 5 : pigments;
    std::array<float, size> v{};
    float colorant() const {
        float q = 0;
        for (int i = 2; i < 2 + tubes; i++)
            q += v[i];
        if constexpr (pigments == 14)
            q += v[size - 1];
        return q;
    }
    float h() const { return v[0]; }
    float strength() const { return h() > 0 ? v[1] / h() : 0; }
    void add(const Oil &a, float f = 1) {
        for (size_t k = 0; k < v.size(); ++k)
            v[k] += a.v[k] * f;
    }
    Oil take(float q) {
        if (q >= h()) {
            Oil part = *this;
            *this = {};
            return part;
        }
        if (q <= 0)
            return {};
        Oil part;
        float f = q / h();
        for (size_t k = 0; k < v.size(); ++k) {
            part.v[k] = v[k] * f;
            v[k] -= part.v[k];
        }
        return part;
    }
};
using Spectrum = std::array<float, 31>;
#include "impasto_diffusion.hpp"
struct Palette {
    // For a requested opaque RGB color, R(lambda) is a smooth linear
    // combination of the primaries. K=c(1-R)^2 and S=2cR give that R at
    // infinite thickness. Expanding the square leaves only six K terms,
    // including cross terms. Mixtures retain exactly those moments.
    float k[pigments][31]{}, s[pigments][31]{};
    V3 observer[31], basis[31];
    Spectrum paper;
    Palette(const float *rows, V3 ground) {
        for (int j = 0; j < 31; ++j) {
#ifdef BP_REVIGO
            observer[j] = {rows[0], rows[1], rows[2]};
            basis[j] = {rows[3], rows[4], rows[5]};
            float q = clamp(dot(ground, basis[j]));
            // Store the internal reflectance of each interface until
            // the whole stratigraphy has been combined.
            paper[j] = q / (.51f + .49f * q);
            for (int i = 0; i < pigments; ++i) {
                k[i][j] = rows[6 + i];
                s[i][j] = rows[6 + pigments + i];
            }
            rows += 6 + 2 * pigments;
#else
            observer[j] = {rows[10], rows[11], rows[12]};
            basis[j] = {rows[13], rows[14], rows[15]};
            paper[j] = clamp(dot(ground, basis[j]));
            // Tube absorption and scattering are relative. The um scale
            // here, like the extinction of an RGB load, is an estimate.
            for (int i = 0; i < 5; ++i) {
                k[i][j] = rows[i] / 26;
                s[i][j] = rows[i + 5] / 26;
            }
            int slot = 8;
            for (int a = 0; a < 3; ++a) {
                s[5 + a][j] = rows[13 + a];
                for (int b = a; b < 3; ++b)
                    k[slot++][j] = (a == b ? 1 : 2) * rows[13 + a] * rows[13 + b];
            }
            rows += 16;
#endif
        }
    }
    void coat(Spectrum &back, const Oil &m, Paths *paths = nullptr) const {
        if (m.h() <= 0)
            return;
        Spectrum ka{}, sc{};
        for (int i = 0; i < pigments; ++i) {
            float f = m.v[2 + i];
            if (f == 0)
                continue;
            for (int j = 0; j < 31; ++j) {
                ka[j] += k[i][j] * f;
                sc[j] += s[i][j] * f;
            }
        }
        // Two-flux slab on a reflecting backing, evaluated bottom to top.
        for (int j = 0; j < 31; ++j) {
            float a = std::max(0.f, ka[j]), b = std::max(0.f, sc[j]), d = std::sqrt(a * (a + 2 * b));
            float t = d < .0001f ? 1.f : (d > 8 ? 1.f : std::tanh(d)) / d;
            float g = back[j], x = a * t, y = (1 - g) * b * t;
            if (paths)
                paths->cross(j, m.h(), a, b, d, t, g);
            back[j] = clamp((g * (1 - x) + y) / (1 + x + y));
        }
    }
    static float external(float r) {
        // The separate dielectric lobe supplies the specular component.
        if constexpr (pigments == 20)
            return .51f * r / (1 - .49f * r);
        return r;
    }
    V3 color(const Spectrum &light) const {
        V3 c{};
        for (int i = 0; i < 31; ++i)
            c = c + observer[i] * external(light[i]);
        return {clamp(c.x), clamp(c.y), clamp(c.z)};
    }
};
#include "impasto_depot.hpp"
#include "impasto_worklist.hpp"
#include "impasto_pages.hpp"
// Additional wet coats are sparse. A site stores only its newest pass
// inline. Scraping takes material from the top down, whereas the optical
// solve walks up from the dry ground. Neither operation needs a recursive
// stack or assumes a maximum number of repaints.
#include "impasto_strata.hpp"
struct Site {
    double last_shear = -std::numeric_limits<double>::infinity();
    Oil top;
    float ground = 0, dry = 0, buried = 0, dry_alpha = .53f;
    uint32_t mark = 0, head = 0, base = 0;
    float wet() const { return top.h() + buried; }
    float height() const { return ground + dry + wet(); }
    void open(Coats &store, uint32_t stroke) {
        if (mark == stroke)
            return;
        if (top.h() > 0) {
            head = store.push(head, top);
            if (!base)
                base = head;
            buried = store[head].depth;
            top = {};
        }
        mark = stroke;
    }
    float strength(const Coats &store, uint32_t skip = 0) const {
        // A new bead is already in top. A passing tine shears the exposed
        // paint below the bead rather than sampling its own fresh load.
        return (mark != skip && top.h() > 0) || !head ? top.strength() : store[head].strength();
    }
    float amount(const Coats &store, int k) const {
        float q = top.v[k];
        for (auto i = head; i; i = store[i].below)
            q += store.oil(i).v[k];
        return q;
    }
    Oil strip(Coats &store, float q, bool skim = false) {
        Oil lifted;
        if (!skim)
            lifted = top.take(q);
        while (head && lifted.h() < q) {
            auto &a = store[head];
            Oil taken = store.take(head, a, q - lifted.h());
            lifted.add(taken);
            if (a.h() > 0) {
                a.depth = a.h() + (a.below ? store[a.below].depth : 0.f);
                break;
            }
            store.discard(head);
            if (!head)
                base = 0;
        }
        buried = head ? store[head].depth : 0;
        return lifted;
    }
};

#include "impasto_bed.hpp"
// A yarn passes over every other crossing in a plain weave. Vary its
// gauge and centreline on scales longer than its diameter, then cover
// the crossing with a finer tooth. This is the contact bed itself.
float linen(float x, float y, float pitch, uint32_t seed) {
    float u = (x + 98 * field(x / 4200, y / 3100, seed) + 33 * field(x / 1750, y / 1540, seed + 1)) / 510;
    float v =
        (y + 107 * field(x / 3900, y / 5200, seed + 2) + 34 * field(x / 1120, y / 1480, seed + 3)) / 558;
    float a = u + .074f * noise(u, seed + 4), b = v + .091f * noise(v, seed + 5);
    float warp = std::cos(pi * a), weft = std::cos(pi * b);
    float crimp = warp * weft;
    float thread1 = (27 + 12 * noise(a, seed + 6)) * sq(warp) + 18 * crimp;
    float thread2 = (31 + 9 * noise(b, seed + 7)) * sq(weft) - 16 * crimp;
    float coarse = std::max(thread1, thread2) - 23 + 12 * field(x / 1670, y / 1560, seed + 8);
    float fiber = mix(field(x / 360, y / 56, seed + 9), field(x / 47, y / 350, seed + 10), .5f + .5f * crimp);
    float tooth = 14 * field(x / 129, y / 105, seed + 11) + 10 * field(x / 58, y / 69, seed + 12);
    return coarse + 13 * fiber + tooth + 8 * field(x / 29, y / 35, seed + 13) * std::min(1.f, 45 / pitch);
}

#ifdef BP_REVIGO
#include "impasto_match.hpp"
#endif
#include "impasto_brush.hpp"
#include "impasto_boundary.hpp"
#include "impasto_light.hpp"
#include "impasto_rays.hpp"
#include "impasto_scatter.hpp"
#include "impasto_studio.hpp"

#include "impasto_stokes.hpp"
#include "impasto_lift.hpp"
#include "impasto_impact.hpp"
struct Panel {
    int w, h;
    struct Bounds {
        int x0 = INT32_MAX, y0 = INT32_MAX, x1 = 0, y1 = 0;
        void include(int x, int y) {
            x0 = std::min(x0, x);
            y0 = std::min(y0, y);
            x1 = std::max(x1, x + 1);
            y1 = std::max(y1, y + 1);
        }
    } dirty;
    int origin_x = 0, origin_y = 0, full_width = 0;
    float pitch, grind, lateral;
    float viscosity = Stokes::mu, tension = Stokes::gamma, thixotropy = .68f, recovery = 1.65f;
    double elapsed = 0;
    float stroke_time = 0;
    // Damage is 1 just after complete disruption of the pigment
    // network. Store an equivalent time of last complete shear so
    // quiescent recovery needs no work on the untouched canvas.
    float damaged(const Site &c, double t) const {
        float age = float(std::max(0., t - c.last_shear)) / recovery;
        return age > 17 ? 0 : std::exp(-age);
    }
    float resistance(const Site &c, uint32_t skip = 0) const {
        return c.strength(store, skip) * (1 - thixotropy * damaged(c, elapsed + stroke_time));
    }
    uint32_t seed, stroke = 0;
    Palette palette;
    Bed bed;
    Coats store;
    std::vector<Brush> brushes;
    double supplied = 0, wiped = 0, picked = 0, moved = 0, missed = 0;
    Panel(int width, int height, float pitch_um, uint32_t initial, V3 paper, float tooth, float grind_um,
          float coupling, const float *rows)
        : w(width), h(height), pitch(pitch_um), grind(grind_um), lateral(coupling), seed(initial),
          palette(rows, paper), bed(w * h) {
        prepare_layers();
        locate(0, 0, 0, tooth);
    }
    void prepare_layers() {
        if (bed.wet.depot || !bed.scratch.empty())
            store.chunks.depot = std::make_shared<Depot>(bed.scratch);
    }
    void cool(bool force = false) const {
        if (store.chunks.depot)
            store.chunks.depot->cool(force);
    }
    void locate(int x0, int y0, int full, float tooth) {
        origin_x = x0;
        origin_y = y0;
        full_width = full;
        if (tooth > 0) {
            bed.linen = std::make_shared<std::vector<float>>(bed.size());
            render_rows(0, h, w, [&](int y) {
                for (int x = 0; x < w; x++)
                    (*bed.linen)[y * w + x] =
                        tooth * linen((x0 + x + .5f) * pitch, (y0 + y + .5f) * pitch, pitch, seed);
            });
        }
    }
    uint32_t global(int i) const {
        if (!full_width)
            return uint32_t(i);
        return uint32_t(origin_y + i / w) * uint32_t(full_width) + uint32_t(origin_x + i % w);
    }
    Spectrum reflectance(int i, Paths *paths = nullptr) const {
        Spectrum light;
        if (const auto *base = bed.spectrum(i)) {
            for (int j = 0; j < 31; ++j)
                light[j] = (*base)[j] * (1.f / 65535);
        } else
            light = palette.paper;
        if (const auto *cells = bed.wet.read(i / Bed::block)) {
            const Site &c = (*cells)[i % Bed::block];
            for (auto id = c.base; id; id = store[id].above)
                palette.coat(light, store.oil(id), paths);
            palette.coat(light, c.top, paths);
        }
        return light;
    }
#include "impasto_radiance.inc"
    // Estimate the unresolved slope distribution at the free interface.
    // Only the top few grain diameters can interrupt the continuous oil
    // skin. A thin wash inherits some roughness from the underlying paint.
    // This is a closure for GGX alpha, not a measured gloss calibration.
    float roughness(const Site &c, bool set) const {
        if (c.wet() <= 0)
            return c.dry_alpha;
        float depth = 2.4f + 1.2f * grind;
        float rest = 1, variance = 0;
        auto expose = [&](const Oil &m) {
            if (m.h() < 1e-6f)
                return;
            float weight = rest * (m.h() > 8 * depth ? 1 : 1 - std::exp(-m.h() / depth));
            float packing = std::min(.75f, solids * m.colorant() / m.h());
            float lock = m.strength() / (m.strength() + 260);
            // Below the resolution of the grid, exposed aggregate caps
            // broaden the lobe. Stiff paste retains more of their imprint.
            float grit = grind / (grind + 6);
            float protrusion = packing * grit * (1 + lock) * pitch / (pitch + grind);
            float texture = packing * (set ? .34f : .085f) + protrusion * (set ? .73f : .40f);
            float alpha = std::min(.7f, (set ? .061f : .036f) + texture);
            variance += weight * sq(alpha);
            rest -= weight;
        };
        expose(c.top);
        for (auto id = c.head; id && rest > .001f; id = store[id].below)
            expose(store.oil(id));
        return std::sqrt(variance + rest * sq(c.dry_alpha));
    }
    void dry() {
        dirty = {0, 0, w, h};
        // A broad first pass can use more scratch than a full fixed
        // layer. Release its work arrays before allocating new spectra.
        active.shrink_to_fit();
        streaks.shrink_to_fit();
        accessible.clear();
        accessible.shrink_to_fit();
        map.pages.clear();
        auto record = [&](Bed::Solid &base, Bed::Spectra &light, int i, const Spectrum &r, V3 radius) {
            int k = i % Bed::block;
            auto &c = (*bed.wet.read(i / Bed::block))[k];
            base.dry[k] = c.dry + c.wet();
            base.alpha[k] = roughness(c, true);
            if (base.moments)
                (*base.moments)[k] = radius;
            for (int j = 0; j < 31; ++j)
                light[k][j] = uint16_t(65535 * r[j] + .5f);
        };
        if (lateral > 0) {
            // Tiles read through a halo. Keep their common base in
            // place until every affected page has been exposed.
            auto next = bed.base;
            std::vector<std::unique_ptr<Bed::Spectra>> bands(next.size());
            for (size_t j = 0; j < next.size(); j++)
                if (bed.wet.read(j)) {
                    bands[j] = std::make_unique<Bed::Spectra>();
                    next[j] = std::make_shared<Bed::Solid>();
                    next[j]->moments = std::make_unique<Bed::Moments>();
                }
            illuminate(lateral, [&](int i, const Spectrum &r, V3 radius) {
                if (bed.wet.read(i / Bed::block))
                    record(*next[i / Bed::block], *bands[i / Bed::block], i, r, radius);
            });
            for (size_t j = 0; j < next.size(); ++j)
                if (bands[j])
                    next[j]->light = std::make_shared<FixedLight>(FixedLight::predict(*bands[j]));
            bed.base.swap(next);
            for (auto &s : bed.wet.slots)
                s.data.reset();
        } else {
            // No lateral coupling. Replace one wet page at a time.
            std::atomic<bool> failed{false};
            auto replace = [&](int j) {
                if (!bed.wet.read(j) || failed.load())
                    return;
                try {
                    // A cell depends only on its own previously dried
                    // spectrum. Reuse a page unless another fork reads it.
                    auto next = bed.base[j] && bed.base[j].unique() ? bed.base[j] : std::make_shared<Bed::Solid>();
                    Bed::Spectra bands{};
                    for (int k = 0; k < bed.extent(j); k++) {
                        int i = j * Bed::block + k;
                        record(*next, bands, i, reflectance(i), {});
                    }
                    next->light = std::make_shared<FixedLight>(FixedLight::predict(bands));
                    bed.base[j] = std::move(next);
                    bed.wet.slots[j].data.reset();
                } catch (const std::bad_alloc &) {
                    failed.store(true);
                }
            };
            // A large cold stack can be far larger than the visible
            // surface. Retire the completed stripes as the next one dries.
            const int count = int(bed.base.size());
            const int batch = bed.scratch.empty() ? count : 4096;
            for (int first = 0; first < count; first += batch) {
                render_rows(first, std::min(batch, count - first), Bed::block, replace);
                if (failed.load())
                    throw std::bad_alloc();
                cool(true);
            }
        }
        // The empty part of the support also goes through the original
        // 16-bit backing quantization upon the first drying.
        if (!bed.dried)
            for (float &x : palette.paper)
                x = uint16_t(65535 * x + .5f) * (1.f / 65535);
        bed.dried = true;
        cool(true);
        store = Coats();
        if (bed.wet.depot)
            bed.wet.depot = std::make_shared<Depot>();
        prepare_layers();
    }
#include "impasto_trial.inc"
#include "impasto_flow.inc"
#include "impasto_grains.inc"
#include "impasto_peel.inc"
#include "impasto_contact.inc"
#include "impasto_edge.inc"
#include "impasto_flick.inc"
};
#include "impasto_checkpoint.hpp"
#include "impasto_press.hpp"
} // namespace impasto
#include "impasto_ffi.inc"
