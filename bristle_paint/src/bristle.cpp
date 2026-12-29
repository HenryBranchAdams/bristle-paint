// A flat brush, finite paint carried on individual hairs, and an accessible wet surface.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <limits>
#include <memory>
#include <new>
#include <numeric>
#include <system_error>
#include <vector>
#include <thread>
#include <unordered_map>

namespace {
struct TransferCurve {
    double decoded[256], boundaries[255];
    // Even in the linear toe, adjacent rounding thresholds are more than
    // 1/4096 apart. Each bin therefore needs at most one exact comparison.
    static constexpr int bins = 4096;
    uint8_t lower[bins + 1];
    static double linear(double encoded) {
        return encoded <= .04045 ? encoded / 12.92 : std::pow((encoded + .055) / 1.055, 2.4);
    }
    // Carry even a wash too faint to see in an eight-bit print.
    static float glazed(float value, float depth) {
        if (depth <= 0) return value;
        const double light = linear(value) * std::exp(-2. * depth);
        return float(light <= .0031308 ? 12.92 * light : 1.055 * std::pow(light, 1. / 2.4) - .055);
    }
    TransferCurve() {
        for (int i = 0; i < 256; ++i) decoded[i] = linear(i / 255.);
        for (int i = 0; i < 255; ++i) boundaries[i] = linear((i + .5) / 255.);
        int code = 0;
        for (int i = 0; i <= bins; ++i) {
            // Keep the final threshold for encode, even in all-white bins.
            while (code < 254 && boundaries[code] <= double(i) / bins) ++code;
            lower[i] = uint8_t(code);
        }
    }
    uint8_t encode(double value) const {
        // As with upper_bound, ties round up and NaN falls through to white.
        const double light = value < 1. ? std::max(0., value) : 1.;
        const int code = lower[int(light * bins)];
        return uint8_t(code + (light >= boundaries[code]));
    }
};
const TransferCurve srgb;
#include "parallel_rows.hpp"
#include "cast_shadow.hpp"

constexpr float pi = 3.14159265358979323846f;
float unit(float x) {
    return std::clamp(x, 0.f, 1.f);
}
float ease(float x) {
    x = unit(x);
    return x * x * (3.f - 2.f * x);
}
float blend(float a, float b, float t) {
    return a + (b - a) * t;
}
struct Color {
    float r = 0, g = 0, b = 0;
};
Color mix(Color a, Color b, float f) {
    return {blend(a.r, b.r, f), blend(a.g, b.g, f), blend(a.b, b.b, f)};
}

// The last component is clear medium by volume. The first four are
// pigment volume fractions (or three RGB densities) per unit of mixture.
// The tracer labels paint for observations and never changes its appearance.
using Recipe = std::array<float, 5>;
struct Tint {
    Recipe parts;
    float tracer;
    double exposure = 0; // Progress toward touch-dry, carried with this paint.
    Tint(Recipe parts = {}, float tracer = 0) : parts(parts), tracer(tracer) {}
};
Tint mix(Tint a, Tint b, float f) {
    for (size_t i = 0; i < a.parts.size(); ++i)
        a.parts[i] = blend(a.parts[i], b.parts[i], f);
    a.tracer = blend(a.tracer, b.tracer, f);
    a.exposure += (b.exposure-a.exposure)*f;
    return a;
}
uint32_t hash32(uint32_t n) {
    n ^= n >> 16;
    n *= 0x7feb352du;
    n ^= n >> 15;
    n *= 0x846ca68bu;
    return n ^ (n >> 16);
}
float random01(uint32_t n) {
    return float(hash32(n) >> 8) / 16777216.f;
}
float field(int x, int y, uint32_t seed) {
    return random01(uint32_t(x) * 0x9e3779b1u + uint32_t(y) * 0x85ebca77u + seed);
}
float noise(float x, float y, uint32_t seed) {
    int i = int(std::floor(x)), j = int(std::floor(y));
    float a = ease(x - i), b = ease(y - j);
    return blend(blend(field(i, j, seed), field(i + 1, j, seed), a),
                 blend(field(i, j + 1, seed), field(i + 1, j + 1, seed), a), b);
}
Color rgb(uint32_t c) {
    return {float((c >> 16) & 255) / 255.f, float((c >> 8) & 255) / 255.f, float(c & 255) / 255.f};
}
// Three-channel optical density is a mixing approximation. Coating coverage is evaluated separately.
float density(float x) {
    return -std::log((x + .02f) / 1.02f);
}
Tint pigment(Color c) {
    return {{density(c.r), density(c.g), density(c.b)}};
}
#include "oil_spectrum.hpp"
struct CoatingResponse {
    float depth_scale;
    bool uniform_extinction;
    const OilSpectrum *palette;
    bool oil_clock;
    CoatingResponse(float scale = 1, bool uniform = false, const OilSpectrum *oils = nullptr, bool oil = false)
        : depth_scale(scale), uniform_extinction(uniform), palette(oils), oil_clock(oil) {}
    bool finite() const { return palette && !palette->backing.empty(); }
};
struct Tables {
    float trans[4097];
    Tables() {
        for (int i = 0; i <= 4096; ++i)
            trans[i] = std::exp(-i / 512.f);
    }
    float exp_minus(float x) const {
        if (x >= 8.f)
            return 0.f;
        float q = std::max(0.f, x) * 512.f;
        int i = int(q);
        return blend(trans[i], trans[i + 1], q - i);
    }
    Color appearance(const Recipe &d, const OilSpectrum *palette) const {
        if (d[4] >= 1.f) return {1,1,1};
        if (palette) return palette->reflectance(d);
        const float scale = 1.f/(1.f-d[4]);
        return {unit(1.02f * exp_minus(d[0]*scale) - .02f), unit(1.02f * exp_minus(d[1]*scale) - .02f),
                unit(1.02f * exp_minus(d[2]*scale) - .02f)};
    }
    struct Layer {
        Color color, transmission;
        Color over(Color under) const {
            return {blend(color.r, under.r, transmission.r), blend(color.g, under.g, transmission.g),
                    blend(color.b, under.b, transmission.b)};
        }
    };
    Layer layer(Recipe paint, float amount, float film, CoatingResponse response) const {
        if (paint[4] >= 1.f) return {{},{1,1,1}};
        Color color = appearance(paint, response.palette);
        float depth = response.depth_scale * 3.9f * (1.f-paint[4]);
        if (response.uniform_extinction) {
            float t = exp_minus(depth * amount);
            return {color, {t, t, t}};
        }
        // Three-band approximation for the return through a thin layer.
        if (response.palette) paint = pigment(color).parts;
        else if (paint[4]>0) for (int i=0; i<3; ++i) paint[i]/=1.f-paint[4];
        film = std::clamp(film, 0.f, amount);
        float mean = .02f + (paint[0] + paint[1] + paint[2]) / 3.f;
        auto transmit = [&](float absorption) {
            float relative = (.02f + absorption) / mean;
            float selective = relative * relative;
            float body_depth = (amount - film) * (.20f + .80f * selective);
            float film_depth = film * (.22f + .78f * selective);
            return exp_minus(depth * (body_depth + film_depth));
        };
        return {color, {transmit(paint[0]), transmit(paint[1]), transmit(paint[2])}};
    }
    Color coat(Color under, const Recipe &paint, float amount, float film = 0, CoatingResponse response = {}) const {
        return amount > 0 ? layer(paint, amount, film, response).over(under) : under;
    }
};
const Tables optics;
struct Paint {
    float amount = 0;
    // Absolute cutoff of the youngest constituent on the canvas. Zero uses
    // the original effective timestamp rule. Brush stores have no drying law.
    float workable_until = 0;
    Tint color{};
    Paint(float q = 0, Tint ink = {}, float until = 0) : amount(q), workable_until(until), color(ink) {}
    void add(float q, Tint c) {
        if (q <= 0)
            return;
        float total = amount + q;
        color = amount > 0 ? mix(color, c, q / total) : c;
        amount = total;
    }
    float remove(float q) {
        q = std::min(q, amount);
        amount -= q;
        return q;
    }
};
#include "feed.hpp"
#include "pickup_rate.hpp"
struct Cell {
    Color base;          // Paper plus pigment already bound to it.
    float tooth = 0;
    Paint exposed, pass, buried; // Earlier coat, active contact and workable underpaint.
    float exposed_at = 0, pass_at = 0, last_touch = 0, bound = 0, bed = 0;
    float ground_um = 0; // Relative to the coupon's working datum. Stored separately from paint inventory.
    float rubbed = 0; // Part of the surface inventory lying on crowns from light rubbing.
    float exposed_film = 0, pass_film = 0; // Thin fraction of the two coats, already in their inventories.
    float bound_tracer = 0;
    uint32_t contact = 0;
    float glaze_at = 0;
    double exposed_roundoff = 0, pass_roundoff = 0; // Sub-float material retained between conservative steps.
    float buried_at = 0, buried_film = 0;
    double buried_roundoff = 0;
    float glaze_um = 0; // Translucent glaze/varnish layer thickness above free_surface_um.
    float glaze_abs[3] = {0, 0, 0}; // Per-channel Beer-Lambert optical absorption (tau) in the glaze layer.
    void glaze(float now,float thickness,float red,float green,float blue) {
        glaze_at = now;
        glaze_um += thickness;
        glaze_abs[0] += red;
        glaze_abs[1] += green;
        glaze_abs[2] += blue;
    }
    void set_glaze(OilSpectrum::Film *light) {
        if (light) OilSpectrum::glaze(*light,glaze_abs);
        else base = {srgb.glazed(base.r, glaze_abs[0]), srgb.glazed(base.g, glaze_abs[1]), srgb.glazed(base.b, glaze_abs[2])};
        glaze_at = glaze_um = 0;
        for (float &depth : glaze_abs) depth = 0;
    }
};
#include "ridge.hpp"
#include "aging.hpp"
#include "layers.hpp"
// Positive accepted deposits only. Time is relative to the current gesture.
struct ReleaseTiming {
    double volume=0, time_moment=0, last_ms=0, clearance_moment=0, above_surface=0, at_break=0;
    void record(double amount,double ms,double clearance,bool breaking=false) {
        if (amount<=0) return;
        volume+=amount;
        time_moment+=amount*ms;
        last_ms=ms;
        clearance_moment+=amount*clearance;
        if (clearance>0) above_surface+=amount;
        if (breaking) at_break+=amount;
    }
};

// A wet contact line can remain attached to a point on the support while the
// hair rises. Capacity is a limit on transferable volume, not extra paint.
// Pigment stays in the brush until the substrate accepts it.
struct WetFoot {
    float x = 0, y = 0, capacity = 0, delivered = 0, share = 0, demand = 0;
    bool attached = false, breaking = false;
    uint16_t reserved = 0; // Keep the checkpoint free of uninitialised padding.
    void release(float fraction) {
        demand = std::max(0.f, capacity * share * fraction - delivered);
    }
};
struct Hair {
    int ordinal = 0;
    float u, v, radius, reach, grip, wick, flex, tip_capacity, belly_capacity, skin_capacity, skin_share,
        phase;
    // Residual displacement in ferrule coordinates. Store root history only for
    // the optional contact model. A new touchdown can occur anywhere.
    float bend_across = 0, bend_front = 0, root_x = 0, root_y = 0, solid_approach = 0;
    float recess = 0; // Free tip height in units of the full normal indentation.
    float x = 0, y = 0;
    float sweep_from_x = 0, sweep_from_y = 0, peel_contact = 0;
    float bridge_threshold = 0, film = 0, outer = 0, compression = 0, deflection = 0;
    float exterior_share = 1;
    float rim_side = 1;
    float lateral_out = 0;
    Paint lateral_in;
    WetFoot foot;
    float nominal_approach = 0;
    Paint belly, tip, skin, pocket; // Picked-up color may also sit between touching hairs.
    float tip_overlap = 0;
    bool bridged_left = false, down = false, sheltered = false;
    bool mechanical_contact = false; // Distinguishes a pressed tip from a stretched liquid bridge.
    bool immersed_only = false;
    uint8_t reserved[7]{};
    double center_clearance_um = 0; // At the predicted hair center before this pose exchanges paint.
    void update_bend(float x, float y, float cs, float sn, float approach, bool pressed,
                     float indentation, float limit) {
        if (down && mechanical_contact && pressed) {
            float dx = x-root_x, dy = y-root_y;
            float travel = std::hypot(dx,dy);
            // A 45-degree withdrawal accommodates one unit of tangential
            // travel per unit of normal clearance. Only excess slip drives set.
            float clearance = std::max(0.f, nominal_approach-approach)*indentation;
            if (travel > clearance) {
                float fraction = (1.f-clearance/travel)*solid_approach;
                bend_across -= fraction*(cs*dx+sn*dy);
                bend_front -= fraction*(-sn*dx+cs*dy);
                float magnitude = std::hypot(bend_across,bend_front);
                if (magnitude > limit) {
                    bend_across *= limit/magnitude;
                    bend_front *= limit/magnitude;
                }
            }
        }
        root_x = x;
        root_y = y;
    }
    int contact_kind() const { return mechanical_contact ? 1 : (immersed_only ? 3 : 2); }
    float wetting_distance(float dt, float width) const { return dt * width * (5.f + 6.f * wick); }
    static float shaft_length(float width) { return .38f * width; }
    float coated_length(float width, float contact) const { return 2.f * radius + shaft_length(width) * contact; }
    // A tip diameter feeds the neck. As contact opens, its share of
    // the remaining oil shrinks too. The rest stays along the shaft.
    float end_share(float width, float area=1.f) const {
        const float end = radius * (1.f + area);
        return end / (end + shaft_length(width));
    }
    static constexpr float belly_mobility = .75f, skin_mobility = .038f, pocket_mobility = .012f;
    void draw_bridge(Paint &pool, float demand, bool tip_fed) {
        float outside = skin.remove(demand * .23f * unit(skin.amount / skin_capacity));
        if (tip_fed) {
            pool.add(outside, skin.color);
            pool.add(tip.remove(demand - outside), tip.color);
            return;
        }
        float working = tip.remove((demand - outside) * .61f);
        float inside = belly.remove(std::max(0.f, demand - outside - working));
        working += tip.remove(std::max(0.f, demand - outside - working - inside));
        pool.add(outside, skin.color);
        pool.add(working, tip.color);
        pool.add(inside, belly.color);
    }
    float edge_supply(bool tip_fed) const {
        // The liquid channel between the flanks communicates mostly with the
        // internal charge. Picked-up surface paint also feeds an emptied flat.
        return (tip_fed ? 0.f : belly_mobility * belly.amount) + tip.amount + skin_mobility * skin.amount +
               pocket_mobility * pocket.amount;
    }
    void wick_to_foot(Paint &pool, float fraction, bool tip_fed) {
        auto take = [&](Paint &source, float mobility) {
            pool.add(source.remove(source.amount * std::min(1.f, fraction * mobility)), source.color);
        };
        if (!tip_fed)
            take(belly, belly_mobility);
        take(tip, 1.f);
        take(skin, skin_mobility);
        take(pocket, pocket_mobility);
    }
    bool supported() const { return down && (mechanical_contact || immersed_only); }
    // In a suspended tuft only a previously formed pocket can draw in oil.
    // For fixed topology the equilibrium and exponential approach compose over time.
    void relax_coat(Paint &outer_coat, Paint &reservoir, float fraction) const {
        if (fraction <= 0) return;
        float ratio = sheltered ? .55f + 1.35f * skin_share : 0.f;
        float target = (outer_coat.amount + reservoir.amount) * ratio / (1.f + ratio);
        float q = (target - reservoir.amount) * fraction;
        if (q > 0) reservoir.add(outer_coat.remove(q), outer_coat.color);
        else outer_coat.add(reservoir.remove(std::min(-q, std::max(0.f, skin_capacity-outer_coat.amount))), reservoir.color);
    }
    void exchange_pocket(bool touching_neighbor, float advance) {
        // Oil in the gap is shielded from the sheet. It wicks in while the
        // hairs touch and feeds the exposed film as the gap opens.
        float ratio = touching_neighbor ? .55f + 1.35f * skin_share : 0.f;
        float target = (skin.amount + pocket.amount) * ratio / (1.f + ratio);
        float exchange = target - pocket.amount;
        if (exchange > 0) {
            float q = skin.remove(exchange * std::min(1.f, advance * .17f));
            pocket.add(q, skin.color);
        } else {
            float room = std::max(0.f, skin_capacity - skin.amount);
            float rate = ratio > 0 ? .068f : .23f;
            float q = pocket.remove(std::min(room, -exchange * std::min(1.f, advance * rate)));
            skin.add(q, pocket.color);
        }
    }
};
enum class BrushHead { flat = 0, round = 1, filbert = 2, rake = 3, fan = 4, liner = 5,
                       oil_flat = 6, oil_flat_turn = 7, settling_flat = 8, metered_round = 9, mop = 10,
                       detail_round = 11, progressive_flat = 12 };

bool metered(BrushHead head) {
    return head == BrushHead::metered_round || head == BrushHead::mop || head == BrushHead::detail_round;
}

bool is_round(BrushHead head) {
    return head == BrushHead::round || metered(head);
}

bool has_seating_lag(BrushHead head) {
    return head == BrushHead::settling_flat || head == BrushHead::progressive_flat;
}

bool is_turning_flat(BrushHead head) {
    return head == BrushHead::oil_flat_turn || has_seating_lag(head);
}

bool is_oil_flat(BrushHead head) {
    return head == BrushHead::oil_flat || is_turning_flat(head);
}

struct FlatTurn {
    static constexpr float crown_width = 0.94f;
    static constexpr float shoulder_width = 1.5f;
    static constexpr float side_splay = 2.4f;
    static constexpr float face_depth = 0.0375f;
    static constexpr float face_length = 0.15f;
    static constexpr float face_breadth = 1.33f;
    static constexpr float open_on_release = 1.5f;
    static constexpr float delivery = 0.38f;
    static constexpr float seat = 0.82f;
};


// Geometry of the shallow working edge of the oil flat.
struct OilFlatToe {
    static constexpr float seat_offset = 0.305f;
    static constexpr float seat_length = 0.204f;
    static constexpr float delivery = 0.953f;
    static constexpr float wet_length = 1.29f;
    static constexpr float core = 0.23f;
    static constexpr float shoulder = 0.06f;
    static constexpr float setback = 0.73f;
    static constexpr float toe = 0.108f;
    static constexpr float stagger = 0.044f;
    static constexpr float density = 1.65f;
    static constexpr float radius = 0.55f;
    static constexpr float cluster = 0.164f;
    static constexpr float tuft = 5.f;
    static constexpr float splay = 1.05f;
    static constexpr float depth = 1.325f;
    static constexpr float lifting = 0.6125f;
};

// The settling flat has a shorter working face and follows rising pressure with a finite seating time.
struct SettlingFlat {
    static constexpr float toe = .10325f, setback = .7534375f, stagger = .15425f;
    static constexpr float face_length = .0559375f, seat = .915625f;
    static constexpr double seating_ms = 32.5;
};

// Dimensionless geometry, finite longitudinal storage and capillary resistance of the point.
struct LinerOil {
    static constexpr float face = 0.77f;
    static constexpr float recession = 1.05f;
    static constexpr float opening = 0.037f;
    static constexpr float density = 3.f;
    static constexpr float radius = 0.49f;
    static constexpr float delivery = 1.55f;
    static constexpr float reservoir = 8.9f;
    static constexpr float force = 0.13f;
    static constexpr float curve = 2.55f;
    static constexpr float impedance = 75.f;
    static constexpr float meniscus_depth = 0.6f;
    static constexpr float indent_depth = 31.f;
    static constexpr float connected_film_share = 0.88f;
};
struct BrushBlend {
    float span = 0, length = 0, travel_gain = 0, falloff = 1, leading_bias = 0;
    float transfer_rate = 0;
    bool enabled() const { return span > 0; }
};

// The marginal density across a circular bundle is proportional to the
// length of its chord. Invert that area while keeping the fibers in rank order.
static float disk_across(float fraction) {
    float lo = -1.f, hi = 1.f;
    for (int i = 0; i < 16; ++i) {
        float mid = .5f * (lo + hi);
        float area = .5f + (std::asin(mid) + mid * std::sqrt(1.f - mid * mid)) / pi;
        if (area < fraction)
            lo = mid;
        else
            hi = mid;
    }
    return .5f * (lo + hi);
}

struct Brush {
    static constexpr float standard_min_width = 2.f;
    float width;
    std::vector<Hair> hairs;
    float fine_scale() const { return std::min(1.f, width / standard_min_width); }
    float exterior_fill = 0;
    double feed_time = 0;
    double firm_approach = 0;
    BrushFeed feed;
    void clear_links(size_t i) {
        hairs[i].sheltered=false;
        hairs[i].bridged_left=false;
        if (i+1<hairs.size()) hairs[i+1].bridged_left=false;
        if (i>0 && !hairs[i-1].bridged_left) hairs[i-1].sheltered=false;
        if (i+1<hairs.size() && (i+2==hairs.size() || !hairs[i+2].bridged_left))
            hairs[i+1].sheltered=false;
    }
    float bend_limit = 0, bend_indent = 0;
    float splay_response = 1.f;
    BrushHead head = BrushHead::flat;
    float face_half_depth = 0.f;
    BrushBlend blend;
    bool samples_canvas_tint = false;
    bool follows_stroke() const {
        return blend.enabled() || is_round(head) || head == BrushHead::filbert || head == BrushHead::rake;
    }
};
struct Pose {
    double ms, x, y, pressure, angle, lean;
};
#include "wet_tools.hpp"
#if __has_include("knife_contact.inc")
#define BRISTLE_KNIFE_CONTACT
#endif
#if __has_include("pad_contact.inc")
#define BRISTLE_PAD_CONTACT
#endif
#if __has_include("sponge_contact.inc")
#define BRISTLE_SPONGE_CONTACT
#endif
#if __has_include("brayer_contact.inc")
#define BRISTLE_BRAYER_CONTACT
#endif
// Compression relaxes over time. Bent wet hairs can keep their broad contact
// direction for part of a moving lift even as the ferrule rolls away.
struct ContactHistory {
    bool clean_mop = false;
    double flat_seated = 0, flat_command = -1;
    float tint_peak_pressure = 0.f;
    float compression = 0, axis_x = 0, axis_y = 0;
    float round_travel = 0, round_withdrawal_travel = 0, last_round_pressure = -1;
    float sweep_x = 0, sweep_y = 0, face = 0, release_slide = 0, release_face = 0;
    float tangent_x = 0, tangent_y = 0, curvature = 0;
    float path_normal_x = 0, path_normal_y = 0;
    double previous_ms = 0;
    bool down = false;
    bool path_reversed = false;
    bool has_path_normal() const { return path_normal_x != 0 || path_normal_y != 0; }
    void follow(double dx, double dy, double length) {
        if (length <= 0)
            return;
        float nx = float(-dy / length), ny = float(dx / length);
        const float alignment = nx * path_normal_x + ny * path_normal_y;
        const float cross = nx * path_normal_y - ny * path_normal_x;
        // A turn carries the signed bristle edge around the corner. A
        // reversal along the same line keeps each loaded edge in place.
        if (std::abs(cross) < 1e-6f && std::abs(alignment) > .999999f)
            path_reversed = alignment < 0;
        if (path_reversed) {
            nx = -nx;
            ny = -ny;
        }
        path_normal_x = nx;
        path_normal_y = ny;
    }
    float unload(const Pose &p, float cs, float sn, float ux, float uy, float advance, float slide,
                 float width) {
        float pressure = float(p.pressure);
        if (!down || pressure <= 0) {
            compression = pressure;
            axis_x = cs;
            axis_y = sn;
            sweep_x = ux;
            sweep_y = uy;
            tangent_x = ux;
            tangent_y = uy;
            curvature = 0;
            face = sn * ux - cs * uy;
            release_slide = 0;
        }
        float dt = float(std::max(0., p.ms - previous_ms) * .001);
        compression = pressure + std::max(0.f, compression - pressure) * std::exp(-dt / 1.10f);
        float strain = ease((compression - pressure - .024f) / .069f) * ease((compression - .38f) / .36f);
        if (strain > 0) {
            // Retain which side of the ferrule each hair occupied at peel-off.
            // A turn through the direction of travel cannot swap the two edges.
            if (release_slide == 0)
                release_face = face;
            release_slide += slide * strain;
        } else
            release_slide = 0;
        strain *= ease(release_slide / std::max(1.f, .13f * width));
        float recovery = 1.f - std::exp(-advance / (1.5f + .65f * width * strain));
        float turn = std::atan2(axis_x * sn - axis_y * cs, axis_x * cs + axis_y * sn);
        float angle = std::atan2(axis_y, axis_x) + recovery * turn;
        axis_x = std::cos(angle);
        axis_y = std::sin(angle);
        if (ux != 0 || uy != 0) {
            // Accumulate turning angle over the length of the wetted tuft.
            // The signed offset path of a bristle sweeps (1 - offset*curvature)
            // times the centerline distance.
            float memory_length = std::max(2.f, .32f * width);
            float dtheta = (tangent_x || tangent_y) ? std::atan2(tangent_x * uy - tangent_y * ux,
                                                                 tangent_x * ux + tangent_y * uy)
                                                    : 0.f;
            curvature = curvature * std::exp(-slide / memory_length) + dtheta / memory_length;
            tangent_x = ux;
            tangent_y = uy;
            float shear = 1.f - std::exp(-advance / std::max(1.f, .09f * width));
            sweep_x = blend(sweep_x, ux, shear);
            sweep_y = blend(sweep_y, uy, shear);
            float face_relax = 1.f - std::exp(-advance / std::max(1.f, .36f * width));
            face = blend(face, sn * ux - cs * uy, face_relax);
        }
        previous_ms = p.ms;
        down = pressure > 0;
        return strain;
    }
};
using Observer = void (*)(double);
struct FilmPixel {
    size_t index;
    float weight;
};
#include "transfer.hpp"
#include "footprint.hpp"
#include "squeeze.hpp"
#include "pressure_rim.hpp"
#include "contact_gap.hpp"
#include "sliding_contact.hpp"
#include "ground_contact.hpp"
// Owner-thread observation only. Coordinates include the client's capture halo.
struct SurfaceTiles {
    std::array<int, 4> rect{};
    int side = 0, columns = 0;
    uint64_t generation = 0;
    std::vector<uint8_t> marks;
    bool ground_valid = false;

    void invalidate() { marks.clear(); }
    void invalidate_ground() { invalidate(); ground_valid = false; }
    void mark(int x, int y) {
        x -= rect[0];
        y -= rect[1];
        if (x >= 0 && x < rect[2] && y >= 0 && y < rect[3])
            marks[size_t(y / side) * columns + x / side] = 1;
    }
};

struct Engine {
    SurfaceTiles surface_tiles;
    int w, h;
    // Hairs, their paint stores and the gesture clock use reference material units.
    // Each canvas cell stores volume per unit area at the requested sampling density.
    int pixels_per_unit;
    float pitch, cell_area;
    bool contact_clock = false;
    bool resolved_bundles = false;
    double coat_rest_seconds = 0;
    float coat_relaxation(double seconds) const {
        return coat_rest_seconds > 0 ? float(-std::expm1(-seconds/coat_rest_seconds)) : 0.f;
    }
    static float tuft_relaxation(double seconds) {
        return float(-std::expm1(-seconds * (.32 / (.0125 * 5.5))));
    }
    bool integrate_footprint = false;
    bool sweep_footprint = false;
    bool firm_tuft_bed = false;
    bool split_wet_film = false;
    bool coated_contact = false;
    double release_unit_um = 0;
    bool share_receiving_film = false;
    bool sliding_film = false;
    bool inventory_tip_shape = false;
    bool integrate_pickup = false;
    float full_rework_depth = 0;
    bool pickup_undercoat = false;
    bool surface_pickup = false;
    bool split_at_lift = false;
    float squeeze_depth = -1;
    bool pressure_rim = false;
    bool pressure_set_underpaint = false;
    double min_conducting_film_um=0;
    double gap_pixel_um=0;
    bool sliding_contact=false,layered_sliding=false,layered_pressure=false;
    static constexpr bool limit_sliding_to_film=true;
    bool gap_wet_film=true;
    ContactGap contact_gap;
    std::array<unsigned,4> gap_status{};
    double swept_pressure_px=0;
    bool sweep_only_thin_film=false;
    std::vector<SqueezePatch::Tip> previous_solids, next_solids, phase_solids;
    SqueezePatch previous_patch, current_patch;
    struct DisplacedPaint { RidgeFlow::Mixture older, fresh; };
    RimPressure rim_field;
    std::vector<DisplacedPaint> displacement_parcels;
    std::vector<double> pressure_receiving_fraction;
    struct PressureSurface {
        double firm_paint, remaining_workable, initial_workable;
    };
    std::vector<PressureSurface> pressure_surface;
    double squeezed_volume=0, squeezed_donor=0;
    float tint_pickup_gate = 0.f;
    Paint sampled_canvas_tint;
    std::vector<float> light_contact_skims;
    GroundContact contact_ground;
    double full_indent_um = 0, paint_unit_um = 0;
    bool relative_release = false;
    double bed_reference_um = 0.;
    uint32_t seed, stroke_number = 0;
    double time = 0, supplied = 0, waste = 0, paper_paint = 0, transferred_out = 0, transferred_in = 0;
    float open_seconds;
    float last_sample_time = 0;
    ReleaseTiming moving_film, pinned_foot;
    double current_pose_ms=0;
    // Observation only. The last pose also describes the release after the
    // stroke has cleared its contact flags. No journal or checkpoint state.
    Pose current_pose{};
    float brush_axis_x=1, brush_axis_y=0;
    bool individual_tips=false;
    std::array<double,3> peeling_supply{}; // Exterior coat, tip and belly, in ledger volume units.
    double lift_film = 0, interhair_print = 0, edge_bead = 0, pickup_film = 0;
    std::vector<Cell> canvas;
    CuringPlane curing;
    struct FilmBacking {
        Color paper, alternate;
        double bound_film = 0;
        static Color opposite(Color paper) {
            return {paper.r < .5f ? 1.f : 0.f, paper.g < .5f ? 1.f : 0.f, paper.b < .5f ? 1.f : 0.f};
        }
        void reset(Color ground) { paper=ground; alternate=opposite(ground); bound_film=0; }
    };
    // Allocate the second optical backing only when the document selects this finish.
    std::vector<FilmBacking> film_backings;
    double film_unit_um = 0.;
    void record_bound_film(const Cell &c, double film) {
        if (!film_backings.empty())
            film_backings[size_t(&c-canvas.data())].bound_film += film;
    }
    template<class Over> void bind_optics(Cell &c, Over over) {
        c.base=over(c.base);
        if (!film_backings.empty()) {
            auto &backing=film_backings[size_t(&c-canvas.data())];
            backing.alternate=over(backing.alternate);
        }
    }
    std::vector<WetTool> wet_tools;
    std::vector<FilmPixel> film_pixels;
    struct TipReceiver {
        int ix,iy;
        float demand,coat_share,exposed_tooth,pickup_shape,coating,sheet;
        float pressed_belly = 0.f, skin_limit = 0.f;
        double height_um=0.;
    };
    struct TipExchange {
        int ix,iy;
        float tip=0,skin=0,pressed=0,side=0;
        float peel_tip=0,peel_skin=0,peel_belly=0;
        float deep=0,depth=0,take=0;
    };
    std::vector<TipExchange> exchanges;
    bool scumble_relief=false, fill_relief=false;
    std::vector<TipReceiver> tip_receivers;
    std::vector<TipReceiver> wet_point_receivers;
    static constexpr int receiving_tile_side=16;
    static constexpr size_t missing_receiving_tile=std::numeric_limits<size_t>::max();
    int receiving_tiles_across=0;
    std::vector<size_t> receiving_tiles;
    std::vector<std::array<float,receiving_tile_side*receiving_tile_side>> receiving_tile_heights;
    std::vector<float> receiving_full_height;
    std::vector<Brush> brushes;
    RidgeFlow ridge;
    LayerHistory layers;
    bool tracking_origin = false;  // Only enabled on an independent measurement replay.
    StrokeTrace *trace = nullptr;
    double supplied_tracer = 0, wiped_tracer = 0, deposited_tracer = 0, picked_tracer = 0;
    Engine(int width, int height, uint32_t s, uint32_t ground, float drying, bool woven, int scale,
           bool mapped=false)
        : w(width), h(height), pixels_per_unit(scale), pitch(1.f / scale), cell_area(pitch * pitch),
          seed(s), open_seconds(drying), canvas(size_t(w) * h), curing(canvas.size()) {
        // set_ground supplies the paper, tooth and tuft bed from the scan.
        if (mapped) return;
        Color paper = rgb(ground);
        render_rows(0, h, w, [&](int row) {
            for (int col = 0; col < w; ++col) {
                Cell &c = canvas[size_t(row) * w + col];
                float x = (col + .5f) * pitch - .5f, y = (row + .5f) * pitch - .5f;
                float fibers = noise(x * .102f + y * .034f, y * .63f, seed + 231u);
                float pits = noise(x * .24f, y * .26f, seed + 511u);
                float speck = noise(x, y, seed + 63u);
                c.tooth = .37f * fibers + .37f * pits + .26f * speck;
                if (woven) {
                    // Alternating warp and weft crowns under a partly leveling ground.
                    float warp = x / 5.9f + .26f * noise(x * .025f, y * .032f, seed + 285u);
                    float weft = y / 5.2f + .29f * noise(x * .031f, y * .021f, seed + 133u);
                    float over = std::cos(pi * warp) * std::cos(pi * weft);
                    float ridge_x = .5f + .5f * std::cos(2.f * pi * warp);
                    float ridge_y = .5f + .5f * std::cos(2.f * pi * weft);
                    // A yarn changes thickness more slowly along its length than across the weave.
                    float warp_body = .73f + .54f * noise(x * .109f, y * .027f, seed + 401u);
                    float weft_body = .73f + .54f * noise(x * .032f, y * .097f, seed + 587u);
                    float crown = std::max(ridge_x * (.72f + .28f * over) * warp_body,
                                           ridge_y * (.72f - .28f * over) * weft_body);
                    float ground_relief = noise(x * .058f, y * .067f, seed + 827u) - .5f;
                    c.tooth = unit(.64f * crown + .36f * c.tooth + .22f * ground_relief);
                }
                float shade = (c.tooth - .50f) * (woven ? .052f : .024f);
                c.base = {unit(paper.r + shade), unit(paper.g + shade), unit(paper.b + shade)};
            }
        }, 32768u);
        average_bed(woven ? 1.7f : 1.f);
    }
    // A tuft rides over several fibers. Always start the sliding sums at
    // the left and top edges. Restarting nearer a mark changes float rounding
    // and can move later contacts, even outside the nominal filter radius.
    template<class Tooth>
    void average_row(float *out, Tooth tooth) const {
        int reach = 4 * pixels_per_unit;
        float taps = float(2 * reach + 1), sum = 0;
        for (int k = -reach; k <= reach; ++k)
            sum += tooth(std::clamp(k, 0, w - 1));
        for (int x = 0; x < w; ++x) {
            out[x] = sum / taps;
            sum += tooth(std::min(x + reach + 1, w - 1)) - tooth(std::max(x - reach, 0));
        }
    }
    template<class Row>
    void average_columns(Row row, int left, int right, float relief_scale, float *columns) {
        int reach = 4 * pixels_per_unit;
        float taps = float(2 * reach + 1);
        for (int k = -reach; k <= reach; ++k) {
            const float *values = row(std::clamp(k, 0, h - 1));
            for (int x = left; x < right; ++x) columns[x] += values[x];
        }
        for (int y = 0; y < h; ++y) {
            const float *incoming = row(std::min(y + reach + 1, h - 1));
            const float *departing = row(std::max(y - reach, 0));
            Cell *cells = &canvas[size_t(y) * w];
            for (int x = left; x < right; ++x) {
                cells[x].bed = (columns[x] / taps) * relief_scale;
                columns[x] += incoming[x] - departing[x];
            }
        }
    }
    float bed_height(double height) const {
        // Keep signed heights until after subtraction for relative drag.
        if (relative_release) return float((height - bed_reference_um) / full_indent_um);
        return unit(float(.5 + height / full_indent_um));
    }
    void average_bed(float relief_scale, bool from_firm = false) {
        // Keep an extra row so incoming cannot overwrite departing.
        int retained = std::min(h, 8 * pixels_per_unit + 2);
        std::vector<float> rows(size_t(w) * retained);
        std::vector<float> columns(w);
        const bool from_height = from_firm || relative_release;
        std::vector<float> heights(from_height ? w : 0);
        int newest = -1;
        average_columns([&](int y) {
            float *row = rows.data() + size_t(y % retained) * w;
            if (y <= newest) return row;
            newest = y;
            const Cell *cells = &canvas[size_t(y) * w];
            if (from_height)
                for (int x = 0; x < w; ++x)
                    heights[x] = bed_height(from_firm ? firm_surface_um(cells[x], float(time))
                                                       : cells[x].ground_um);
            average_row(row, [&](int x) { return from_height ? heights[x] : cells[x].tooth; });
            return row;
        }, 0, w, relief_scale, columns.data());
    }

    // Only the brush bed is cached. It is rebuilt after restoring a checkpoint,
    // and never stands in for the current free surface or a material inventory.
    struct FirmBed {
        static constexpr size_t block = 16;
        std::vector<float> heights, rows, revisit, group_revisit;
        void initialize(size_t count, size_t width, float next_visit) {
            heights.resize(count);
            rows.resize(count);
            revisit.assign((count+block-1)/block, next_visit);
            group_revisit.assign((revisit.size()+width-1)/width, next_visit);
        }
        void mark(size_t i, size_t width) {
            if (revisit.empty() || revisit[i / block] == 0) return;
            revisit[i / block] = 0;
            group_revisit[(i / block) / width] = 0;
        }
    } firm_bed;

    void refresh_bed() {
        // Leveling and peak slump can move paint without a contact.
        if (ridge.enabled() || peak_slump_um > 0) {
            firm_bed = {};
            average_bed(1.f, true);
            return;
        }
        auto &bed = firm_bed;
        constexpr size_t block = FirmBed::block;
        const bool first = bed.revisit.empty();
        if (first) bed.initialize(canvas.size(), w, 0.f);
        const float now = float(time);
        // Each group stores the earliest next visit of its blocks, so a
        // small dab need not scan the rest of a high-resolution panel.
        const int groups = int(bed.group_revisit.size());
        size_t due = first ? bed.revisit.size() : 0;
        if (!first) for (int group = 0; group < groups; ++group) {
            if (bed.group_revisit[group] > now) continue;
            const size_t end = std::min(size_t(group+1)*w, bed.revisit.size());
            due += std::count_if(bed.revisit.begin()+size_t(group)*w, bed.revisit.begin()+end,
                                 [now](float t) { return t <= now; });
        }
        if (!due) return;
        // Even curing layers cannot age between two poses at the same
        // native clock value. A write still marks the block immediately.
        const float next_tick = std::nextafter(now, std::numeric_limits<float>::infinity());
        const OilClock fastest(now, open_seconds, 0, bool(palette));
        std::vector<uint8_t> changed(h, first);
        // Each group owns 'block' complete rows, hence exactly w blocks.
        // No two workers write the same row flag, even for an odd width.
        render_rows(0, groups, int(due*block/groups), [&](int group) {
            if (bed.group_revisit[group] > now) return;
            float earliest = std::numeric_limits<float>::infinity();
            const size_t end = std::min(size_t(group+1)*w, bed.revisit.size());
            for (size_t j = size_t(group)*w; j < end; ++j) {
                if (bed.revisit[j] > now) {
                    earliest = std::min(earliest, bed.revisit[j]);
                    continue;
                }
                float next = std::numeric_limits<float>::infinity();
                const size_t stop = std::min(canvas.size(), (j+1)*block);
                for (size_t i = j*block; i < stop; ++i) {
                    const Cell &c = canvas[i];
                    // Include residuals and buried layers. Once a coat is
                    // setting, continue checking it on every contact.
                    const bool upper = RidgeFlow::upper(c) != 0, lower = RidgeFlow::lower(c) != 0;
                    const bool buried = RidgeFlow::undercoat(c) != 0;
                    const bool wet = upper || lower || buried || curing[i];
                    if (wet && next > now) {
                        if (!oil_clock || curing[i]) next = 0;
                        else {
                            if (upper) next = std::min(next, fastest.fully_open_until(c.pass.color, c.pass_at));
                            if (lower) next = std::min(next, fastest.fully_open_until(c.exposed.color, c.exposed_at));
                            if (buried) next = std::min(next, fastest.fully_open_until(c.buried.color, c.buried_at));
                        }
                    }
                    const float value = bed_height(wet ? firm_surface_um(c, now) : free_surface_um(c));
                    if (bed.heights[i] != value) {
                        bed.heights[i] = value;
                        changed[i / w] = 1;
                    }
                }
                bed.revisit[j] = std::max(next_tick, next);
                earliest = std::min(earliest, bed.revisit[j]);
            }
            bed.group_revisit[group] = earliest;
        }, 49152u);
        int left = w, right = 0;
        std::vector<float> scratch(w);
        auto row = [&](int y) { return bed.rows.data() + size_t(y) * w; };
        for (int y = 0; y < h; ++y) {
            if (!changed[y]) continue;
            const float *z = bed.heights.data() + size_t(y) * w;
            float *values = row(y);
            average_row(scratch.data(), [&](int x) { return z[x]; });
            int x0 = 0, x1 = w;
            if (!first) {
                while (x0 < w && scratch[x0] == values[x0]) ++x0;
                if (x0 == w) continue;
                while (scratch[x1-1] == values[x1-1]) --x1;
            }
            std::copy(scratch.begin()+x0, scratch.begin()+x1, values+x0);
            left = std::min(left, x0);
            right = std::max(right, x1);
        }
        if (left == w) return;
        std::fill(scratch.begin(), scratch.end(), 0.f);
        refresh_bed_columns(left, right, scratch.data());
    }
    void refresh_bed_columns(int left, int right, float *columns) {
        auto row = [&](int y) { return firm_bed.rows.data() + size_t(y) * w; };
        constexpr int chunk = 256;
        const int chunks = (right-left+chunk-1)/chunk;
        render_rows(0, chunks, (right-left)*h/chunks, [&](int part) {
            const int x = left + chunk*part;
            average_columns(row, x, std::min(right,x+chunk), 1.f, columns);
        });
    }
    // Mass- and tracer-conserving local lateral yield-stress slump for wet paint exceeding peak_slump_um.
    void slump_region(int rx0, int ry0, int rx1, int ry1, float t) {
        if (peak_slump_um <= 0.f || paint_unit_um <= 0.) return;
        surface_tiles.invalidate();
        const int pad = 8;
        rx0 = std::clamp(rx0 - pad, 0, w);
        rx1 = std::clamp(rx1 + pad, rx0, w);
        ry0 = std::clamp(ry0 - pad, 0, h);
        ry1 = std::clamp(ry1 + pad, ry0, h);
        const int rw = rx1 - rx0, rh = ry1 - ry0;
        if (rw <= 1 || rh <= 1) return;
        const double limit_units = double(peak_slump_um) / paint_unit_um;
        std::vector<double> heights(size_t(rw) * rh);
        struct Transfer { int dx, dy; double weight; };
        constexpr int dx8[8] = {-1, 0, 1, -1, 1, -1, 0, 1};
        constexpr int dy8[8] = {-1, -1, -1, 0, 0, 1, 1, 1};
        constexpr double inv_dist8[8] = {0.70710678, 1.0, 0.70710678, 1.0, 1.0, 0.70710678, 1.0, 0.70710678};
        for (int pass = 0; pass < 8; ++pass) {
            bool moved_any = false;
            for (int y = ry0; y < ry1; ++y) {
                for (int x = rx0; x < rx1; ++x)
                    heights[size_t(y - ry0) * rw + (x - rx0)] = RidgeFlow::height(canvas[size_t(y) * w + x]);
            }
            for (int y = ry0; y < ry1; ++y) {
                for (int x = rx0; x < rx1; ++x) {
                    const double h_self = heights[size_t(y - ry0) * rw + (x - rx0)];
                    if (h_self <= limit_units) continue;
                    Cell &c = canvas[size_t(y) * w + x];
                    const double mob = double(mobile_depth(c, t));
                    if (mob <= 1e-6) continue;
                    Transfer nbs[8];
                    int n_nb = 0;
                    double w_sum = 0.;
                    for (int k = 0; k < 8; ++k) {
                        int nx = x + dx8[k], ny = y + dy8[k];
                        if (nx < 0 || nx >= w || ny < 0 || ny >= h) continue;
                        double h_nb = (nx >= rx0 && nx < rx1 && ny >= ry0 && ny < ry1)
                                      ? heights[size_t(ny - ry0) * rw + (nx - rx0)]
                                      : RidgeFlow::height(canvas[size_t(ny) * w + nx]);
                        double drop = h_self - h_nb;
                        if (drop > 1e-4) {
                            double wt = drop * inv_dist8[k];
                            nbs[n_nb++] = {nx, ny, wt};
                            w_sum += wt;
                        }
                    }
                    if (n_nb == 0 || w_sum <= 0.) continue;
                    double excess = std::min(mob, (h_self - limit_units) * 0.72);
                    if (excess <= 1e-6) continue;
                    // Draw excess from workable mobile coats (pass -> exposed -> buried) conserving pigment & tracer.
                    RidgeFlow::Mixture parcel;
                    double need = excess, got_film = 0.;
                    auto take_from = [&](Paint &p, double &roundoff, float &film, float &at) {
                        if (need <= 0.) return;
                        double avail = RidgeFlow::available(p, double(p.amount) + roundoff, at, t, open_seconds);
                        double q = std::min(need, avail);
                        if (q <= 0.) return;
                        double total = double(p.amount) + roundoff;
                        double frac = total > 0. ? std::clamp(q / total, 0., 1.) : 0.;
                        double rem = std::max(0., total - q);
                        double f_take = double(film) * frac;
                        film = float(std::max(0., double(film) - f_take));
                        parcel.add_color(p.color, q);
                        p.amount = float(rem);
                        roundoff = rem - double(p.amount);
                        if (p.amount <= 0.f && roundoff <= 0.) { p = {}; roundoff = 0.; film = 0.f; at = 0.f; }
                        got_film += f_take;
                        need -= q;
                    };
                    if (surface_pickup) {
                        settle_workable(c,t);
                        lift_wet(c.pass,c.pass_roundoff,c.pass_film,need,parcel);
                        lift_wet(c.exposed,c.exposed_roundoff,c.exposed_film,need,parcel);
                        lift_buried(c,need,parcel);
                    } else {
                        take_from(c.pass, c.pass_roundoff, c.pass_film, c.pass_at);
                        take_from(c.exposed, c.exposed_roundoff, c.exposed_film, c.exposed_at);
                        take_from(c.buried, c.buried_roundoff, c.buried_film, c.buried_at);
                    }
                    const double got = parcel.amount;
                    if (got <= 1e-8) continue;
                    Tint moved_col = parcel.color();
                    for (int k = 0; k < n_nb; ++k) {
                        double share = nbs[k].weight / w_sum;
                        if (surface_pickup) {
                            receive_displacement(nbs[k].dx,nbs[k].dy,parcel,share,true,t,0,0);
                            continue;
                        }
                        float dq = float(got * share);
                        if (dq <= 0.f) continue;
                        Cell &dst = canvas[size_t(nbs[k].dy) * w + nbs[k].dx];
                        dst.pass.add(dq, moved_col);
                        dst.pass_film += float(got_film * share);
                        dst.pass_at = t;
                        date_deposit(dst, dq, t);
                    }
                    moved_any = true;
                }
            }
            if (!moved_any) break;
        }
    }
    void set_ground(const float *source, int nx, int ny, double datum, double indentation,
                    double thickness, uint32_t paper, int contact_sampling=0) {
        firm_bed = {};
        full_indent_um = indentation;
        paint_unit_um = thickness;
        ridge.ground_to_depth = 1. / thickness;
        const Color background = rgb(paper);
        contact_ground.initialize(source,nx,ny,w,h,pitch,datum,contact_sampling);
        const bool cache = firm_tuft_bed && !ridge.enabled() && peak_slump_um <= 0;
        auto &bed = firm_bed;
        if (cache) bed.initialize(canvas.size(), w, std::numeric_limits<float>::infinity());
        double total_height = 0.;
        // Samples are averages over rectangular cells. Integer overlap lengths give
        // the same integral on any native grid, even for non-integer scale ratios.
        auto sample = [&](int y) {
            int top = y * ny, bottom = (y + 1) * ny;
            for (int x = 0; x < w; ++x) {
                int left = x * nx, right = (x + 1) * nx;
                double total = 0;
                float low = source[size_t(top/h)*nx + left/w], high = low;
                for (int v = top / h; v <= (bottom - 1) / h; ++v) {
                    int sy = std::min(bottom, (v + 1) * h) - std::max(top, v * h);
                    for (int u = left / w; u <= (right - 1) / w; ++u) {
                        int sx = std::min(right, (u + 1) * w) - std::max(left, u * w);
                        float z = source[size_t(v)*nx+u];
                        total += (double(z) - datum) * sx * sy;
                        if (!contact_ground.limits.empty()) {
                            low = std::min(low,z);
                            high = std::max(high,z);
                        }
                    }
                }
                Cell &cell = canvas[size_t(y) * w + x];
                if (!contact_ground.limits.empty())
                    contact_ground.limits[size_t(y)*w+x] = {low,high};
                cell.ground_um = float(total / (double(nx) * ny));
                if (cache) bed.heights[size_t(y) * w + x] = cell.ground_um;
                else if (relative_release) total_height += cell.ground_um;
                cell.tooth = unit(float(.5 + cell.ground_um / indentation));
                cell.base = background;
                if (!film_backings.empty()) film_backings[size_t(y)*w+x].reset(background);
            }
        };
        if (!cache) {
            for (int y = 0; y < h; ++y) sample(y);
            bed_reference_um = total_height / canvas.size();
            average_bed(1.f);
            return;
        }
        render_rows(0, h, w, sample);
        // Preserve the exact row-major sum even with parallel resampling.
        if (relative_release)
            for (float z : bed.heights) total_height += z;
        bed_reference_um = total_height / canvas.size();
        // Cache the clean mapped bed now, while the ground heights are
        // contiguous. Contacts mark changed blocks before adding paint.
        render_rows(0, h, w, [&](int y) {
            float *z = bed.heights.data() + size_t(y) * w;
            for (int x = 0; x < w; ++x) z[x] = bed_height(z[x]);
            average_row(bed.rows.data() + size_t(y) * w, [&](int x) { return z[x]; });
        });
        std::vector<float> columns(w);
        refresh_bed_columns(0, w, columns.data());
    }
    int add_brush(float width, uint32_t id, float compliance = 1.f,
                  float splay_response = 1.f, float density = 1.f, BrushHead head = BrushHead::flat) {
        if (!(width >= .25f && width <= 256.f))
            return -1;
        Brush b{width, {}};
        const float fine_scale = b.fine_scale();
        b.splay_response = splay_response;
        if (head == BrushHead::rake) {
            // Pack finer hairs into the separated teeth of the rake.
            density *= 2.f;
            b.splay_response *= 1.20f;
        }
        if (is_oil_flat(head))
            density *= OilFlatToe::density;
        b.head = head;
        if (head == BrushHead::liner) {
            // A long pointed tuft has a circular section and several fine fibers across its tip.
            b.face_half_depth = .5f;
            density *= LinerOil::density;
        } else if (is_round(head))
            b.face_half_depth = .5f;
        else if (head == BrushHead::filbert)
            b.face_half_depth = .23f;
        else if (head == BrushHead::fan) {
            // Fine fibers share a shallow oblong face. An internal reserve
            // meters the thin film as the face travels.
            b.face_half_depth = .185f;
            b.feed = {4.4, .04};
        }
        const float legacy_count = std::max(14.f, std::ceil(width * 1.83f));
        const float head_density = head == BrushHead::fan ? 1.4f : 1.f;
        int n = int(std::ceil(legacy_count * density * fine_scale * head_density));
        b.hairs.reserve(n);
        for (int i = 0; i < n; ++i) {
            uint32_t key = hash32(seed + id * 0x9e3779b1u + uint32_t(i) * 1664525u);
            auto rnd = [&](uint32_t channel) { return random01(key + channel * 0x85ebca77u); };
            float across = (i + .12f + .76f * rnd(1)) / n;
            float tuft = noise(across * width * .16f, 1.74f, seed + id + 77u);
            float power = unit(.68f * tuft + .32f * rnd(2));
            float u = across * 2.f - 1.f;
            Hair a{};
            a.ordinal = i;
            a.u = u;
            a.v = rnd(3) * 2.f - 1.f;
            if (b.face_half_depth > 0) {
                a.u = disk_across(across);
                a.v *= std::sqrt(1.f - a.u * a.u);
            }
            if (head == BrushHead::liner) {
                // A low-discrepancy depth stratum gives each transverse slice of the
                // disk a stable sampling of the section, including its longest point.
                float depth = std::fmod((i + .5f) * .61803399f, 1.f) * 2.f - 1.f;
                a.v = depth * std::sqrt(1.f - a.u * a.u);
                if (i == n / 2) a.u = a.v = 0.f;
            }
            float rim_distance = b.face_half_depth > 0 ? std::hypot(a.u, a.v) : std::abs(u);
            if (head == BrushHead::rake) {
                // Six bound tufts share the ferrule. Each tuft has a denser center
                // and shorter side hairs. The wet tips still deposit between teeth.
                constexpr int teeth = 6;
                float rank = across * teeth;
                int tooth = int(rank);
                float local = 2.f * (rank - tooth) - 1.f;
                float center = .90f * (2.f * tooth / (teeth - 1) - 1.f);
                a.u = center + .10f * local;
                rim_distance = std::abs(local);
            }
            a.radius = (.52f + .68f * rnd(4)) * std::clamp(width / 17.f, .70f, 1.0f);
            if (head == BrushHead::liner)
                a.radius *= LinerOil::radius;
            else if (head == BrushHead::fan)
                a.radius *= .84f;
            else if (head == BrushHead::rake)
                a.radius *= .60f;
            float rim = std::pow(rim_distance, 3.f);
            if (head == BrushHead::liner) {
                // Shorter peripheral hairs seat progressively as normal indentation rises.
                a.reach = std::min(.97f, LinerOil::opening + LinerOil::recession * std::pow(rim_distance,LinerOil::curve));
            } else if (head == BrushHead::filbert) {
                // The oval face seats across most of its width under a light touch.
                a.reach = .021f + .11f * rnd(5) + .085f * rim;
            } else if (head == BrushHead::fan) {
                a.reach = .020f + .09f * rnd(5) + .11f * rim;
            } else {
                a.reach = .025f + .23f * rnd(5) + .21f * rim;
            }
            a.recess = a.reach;
            if (head == BrushHead::progressive_flat) {
                // A shallow bevel brings each pair of toes into contact in
                // turn, instead of dropping the whole shoulder at one pressure.
                a.recess = blend(SettlingFlat::toe, 1.f, std::abs(a.u));
            } else if (is_oil_flat(head)) {
                // The long, almost level central toes seat first. Shorter
                // shoulders enter smoothly as the ferrule presses the tuft.
                const bool turning = is_turning_flat(head);
                const float core = OilFlatToe::core * (turning ? FlatTurn::crown_width : 1.f);
                const float edge = OilFlatToe::shoulder * (turning ? FlatTurn::shoulder_width : 1.f);
                const float shoulder = ease((std::abs(a.u) - core) / edge);
                const bool settling = head == BrushHead::settling_flat;
                const float toe = settling ? SettlingFlat::toe : OilFlatToe::toe;
                const float setback = settling ? SettlingFlat::setback : OilFlatToe::setback;
                const float stagger = settling ? SettlingFlat::stagger : OilFlatToe::stagger;
                a.recess = std::max(0.f, toe + setback * shoulder + stagger * (a.reach - .15f));
            }
            if (is_oil_flat(head)) {
                a.radius *= OilFlatToe::radius;
                a.v *= OilFlatToe::depth;
            }
            // Adjacent hairs share some stiffness and capillarity, forming small tufts.
            float affinity = ease((.75f * tuft + .25f * rnd(6) - .27f) / .50f);
            a.grip = .035f + 2.7f * affinity;
            a.skin_share = .25f + .74f * affinity;
            a.wick = .30f + .62f * power;
            a.flex = (.45f + 1.5f * rnd(7)) * compliance;
            float scale = std::clamp(std::sqrt(width / 48.f), .47f, 1.8f);
            a.tip_capacity = scale * (11.f + 21.f * rnd(8)) * (.65f + .65f * a.radius);
            a.belly_capacity = scale *
                               (30.f + 235.f * std::pow(unit(.43f * power + .57f * rnd(9)), 1.45f)) *
                               (.55f + .65f * a.radius);
            a.skin_capacity = (10.f + 32.f * affinity + 10.f * rnd(11)) * (.70f + .40f * a.radius);
            if (head == BrushHead::liner)
                a.belly_capacity *= LinerOil::reservoir;
            if (fine_scale < 1.f) {
                // The count already scales with width. For a detail round,
                // scale each fiber's area once more so the whole tuft holds
                // paint in proportion to its cross section.
                const float diameter = head == BrushHead::detail_round ? std::sqrt(fine_scale) : fine_scale;
                a.radius *= diameter;
                a.flex *= fine_scale;
                const float area = diameter * diameter;
                a.tip_capacity *= area;
                a.belly_capacity *= area;
                a.skin_capacity *= area;
            }
            a.phase = 2.f * pi * rnd(10);
            if (!b.hairs.empty()) {
                float spacing = (a.u - b.hairs.back().u) * width * .5f;
                if (b.face_half_depth > 0)
                    spacing = std::hypot(spacing, (a.v - b.hairs.back().v) * width * b.face_half_depth);
                a.bridge_threshold = .14f + .48f * spacing * spacing + .60f * std::pow(rnd(12), 3.f);
            }
            b.hairs.push_back(a);
        }
        if (is_oil_flat(head) && OilFlatToe::cluster > 0.f) {
            const int count = std::max(1, int(std::lround(OilFlatToe::tuft)));
            for (int first = 0; first < n; first += count) {
                const int last = std::min(n,first + count);
                float center = 0.f;
                for (int i = first; i < last; ++i) center += b.hairs[i].u;
                center /= last - first;
                for (int i = first; i < last; ++i)
                    b.hairs[i].u = blend(b.hairs[i].u, center, OilFlatToe::cluster);
            }
        }
        brushes.push_back(std::move(b));
        return int(brushes.size() - 1);
    }
    void feed_until(Brush &b, double now) {
        if (now <= b.feed_time)
            return;
        if (b.feed.active() && b.feed.tip_affinity != 1.) {
            double fraction = b.feed.relaxation(now - b.feed_time);
            for (auto &a : b.hairs)
                b.feed.exchange_at_partial_fill(fraction, a.belly, a.tip, a.belly_capacity, a.tip_capacity);
        } else if (b.feed.active()) {
            double fraction = b.feed.relaxation(now - b.feed_time);
            for (auto &a : b.hairs)
                BrushFeed::exchange(a.belly, a.tip, a.belly_capacity, a.tip_capacity, fraction);
        }
        b.feed_time = now;
    }
    void finish_time(double now, Brush *moving=nullptr) {
        for (Brush &b : brushes) {
            if (resolved_bundles && &b!=moving && now>b.feed_time) {
                double elapsed=now-b.feed_time;
                float relax=tuft_relaxation(elapsed), coat=coat_relaxation(elapsed);
                for (Hair &a : b.hairs) {
                    a.deflection=blend(a.deflection,0.f,relax);
                    a.compression=blend(a.compression,0.f,relax);
                    a.relax_coat(a.skin,a.pocket,coat);
                }
            }
            feed_until(b, now);
        }
        time = now;
    }
    void finish_wait(double now, bool set_glaze = false) {
        finish_time(now);
        if (!set_glaze && !(ordered_aging && full_rework_depth > 0)) return;
        for (Cell &cell : canvas) {
            const bool glazed = (set_glaze || oil_clock) && cell.glaze_um > 0;
            if (glazed || cell.pass.amount > 0 || cell.exposed.amount > 0 || cell.buried.amount > 0)
                settle_workable(cell, float(now), set_glaze);
            if (glazed && set_glaze) cell.set_glaze(backing(size_t(&cell-canvas.data())));
        }
    }
    void discard(Paint &paint, float fraction) {
        float removed = paint.remove(paint.amount * fraction);
        waste += removed;
        wiped_tracer += double(removed) * paint.color.tracer;
    }
    bool set_charge_capacity(int tool, double volume) {
        Brush &brush = brushes[tool];
        double original = 0;
        for (const Hair &a : brush.hairs)
            original += double(a.belly_capacity) + a.tip_capacity;
        double factor = volume / original;
        for (const Hair &a : brush.hairs) {
            for (float capacity : {a.tip_capacity, a.belly_capacity}) {
                float scaled = float(capacity * factor);
                if (!std::isnormal(scaled) || scaled <= 0)
                    return false;
            }
        }
        for (Hair &a : brush.hairs) {
            a.tip_capacity = float(a.tip_capacity * factor);
            a.belly_capacity = float(a.belly_capacity * factor);
        }
        return true;
    }
    static float load_coverage(const Hair &a, float lo, float hi, float feather) {
        float q = (a.u + 1.f) * .5f;
        float coverage = 1;
        if (feather > 0) {
            q += a.v * feather * .55f;
            if (lo > 0)
                coverage *= ease((q - lo + feather) / (2 * feather));
            if (hi < 1)
                coverage *= ease((hi - q + feather) / (2 * feather));
        } else if (q < lo || q > hi)
            return 0;
        return coverage;
    }
    static float load_increment(float capacity, float held, float amount, float coverage, bool weighed) {
        float q = std::max(0.f, std::min(capacity - held, capacity * amount * coverage));
        // A small dose into a wet compartment must be representable in that compartment.
        return weighed ? (held + q) - held : q;
    }
    struct Dose {
        float belly, tip, skin = 0;
    };
    static Dose fresh_dose(const Hair &hair, float belly, float tip, float skin, float amount,
                           float coverage, bool weighed, double tip_fraction, double coat_fraction) {
        Dose dose{load_increment(hair.belly_capacity, belly, amount, coverage, weighed),
                  load_increment(hair.tip_capacity, tip, amount, coverage, weighed)};
        if (tip_fraction < 0 && coat_fraction == 0)
            return dose;
        double total = double(dose.belly) + dose.tip;
        double belly_room = std::max(0., double(hair.belly_capacity) - belly);
        double tip_room = std::max(0., double(hair.tip_capacity) - tip);
        if (coat_fraction > 0) {
            // Only fresh paint may be divided. Existing colors in a topped-up
            // tuft keep their locations. The outside accepts a finite film.
            double offer = double(load_increment(hair.belly_capacity, 0, amount, coverage, false)) +
                           load_increment(hair.tip_capacity, 0, amount, coverage, false);
            double skin_room = std::max(0., double(hair.skin_capacity) - skin);
            dose.skin = float(std::min(skin_room, coat_fraction * offer));
            if (weighed)
                dose.skin = (skin + dose.skin) - skin;
            total = std::clamp(offer - dose.skin, 0., belly_room + tip_room);
            if (tip_fraction < 0)
                tip_fraction = hair.tip_capacity / (double(hair.belly_capacity) + hair.tip_capacity);
        }
        double high = std::min(total, tip_room);
        double low = std::min(high, std::max(0., total - belly_room));
        double for_tip = std::clamp(total * tip_fraction, low, high);
        dose.belly = float(std::min(belly_room, total - for_tip));
        dose.tip = float(for_tip);
        if (weighed) {
            dose.belly = (belly + dose.belly) - belly;
            dose.tip = (tip + dose.tip) - tip;
        }
        return dose;
    }
    void load(int tool, Tint color, float amount, float lo, float hi, bool replace, float feather,
              bool weighed = false, double tip_fraction = -1, double coat_fraction = 0) {
        if (tracking_origin) color.tracer = 0;
        for (Hair &a : brushes[tool].hairs) {
            float coverage = load_coverage(a, lo, hi, feather);
            if (coverage <= 0)
                continue;
            if (replace) {
                if (resolved_bundles && coverage>=1) brushes[tool].clear_links(a.ordinal);
                discard(a.skin, coverage);
                discard(a.pocket, coverage);
                discard(a.belly, coverage);
                discard(a.tip, coverage);
            }
            Dose dose = fresh_dose(a, a.belly.amount, a.tip.amount, a.skin.amount, amount, coverage,
                                   weighed, tip_fraction, coat_fraction);
            a.belly.add(dose.belly, color);
            a.tip.add(dose.tip, color);
            a.skin.add(dose.skin, color);
            supplied += dose.belly;
            supplied += dose.tip;
            supplied += dose.skin;
            supplied_tracer += double(dose.belly) * color.tracer;
            supplied_tracer += double(dose.tip) * color.tracer;
            supplied_tracer += double(dose.skin) * color.tracer;
        }
    }
    bool load_volume(int tool, Tint color, double target, float lo, float hi, bool replace,
                     float feather, double &available, double tip_fraction = -1, double coat_fraction = 0) {
        // Predict the same bounded per-hair additions as load(). Mutate only after the
        // requested dose is attainable, including for partial replacement over wet paint.
        auto uptake = [&](float amount) {
            double sum = 0;
            for (const Hair &a : brushes[tool].hairs) {
                float coverage = load_coverage(a, lo, hi, feather);
                if (coverage <= 0) continue;
                auto retained = [&](float held) {
                    return replace ? held - std::min(held, held * coverage) : held;
                };
                Dose dose = fresh_dose(a, retained(a.belly.amount), retained(a.tip.amount), retained(a.skin.amount),
                                       amount, coverage, true, tip_fraction, coat_fraction);
                sum += dose.belly;
                sum += dose.tip;
                sum += dose.skin;
            }
            return sum;
        };
        available = uptake(1);
        double tolerance = 3e-6 * target;
        if (!std::isfinite(target) || target < 0 || target - available > tolerance)
            return false;
        float low = 0, high = 1;
        if (target > 0 && std::abs(target-available) > tolerance) {
            while (true) {
                float mid = low + .5f * (high-low);
                if (mid == low || mid == high) break;
                double added = uptake(mid);
                if (std::abs(added-target) <= tolerance * .05) {
                    low = high = mid;
                    break;
                }
                if (added < target) low = mid;
                else high = mid;
            }
        }
        float fraction = std::abs(uptake(low)-target) <= std::abs(uptake(high)-target) ? low : high;
        if (std::abs(uptake(fraction)-target) > tolerance)
            return false;
        load(tool, color, fraction, lo, hi, replace, feather, true, tip_fraction, coat_fraction);
        return true;
    }
    void wipe(int tool, float fraction, float lo=0, float hi=1, float feather=0) {
        for (Hair &a : brushes[tool].hairs) {
            float removed = fraction * load_coverage(a, lo, hi, feather);
            if (removed <= 0) continue;
            if (resolved_bundles && removed>=1) brushes[tool].clear_links(a.ordinal);
            for (Paint *p : {&a.tip, &a.belly, &a.skin, &a.pocket})
                discard(*p, removed);
        }
    }
    bool deposition_clock = false;
    bool oil_clock = false;
    double oil_unit_um = 0.;
    void date_deposit(Cell &c, float added, float t) const {
        if (deposition_clock && added > 0) c.pass.workable_until = t + 12.f*open_seconds;
        if (ridge.enabled() && c.pass.amount > added && c.pass_at < t) {
            double previous = RidgeFlow::mobile(c.pass.amount - added, c.pass_at, t, open_seconds);
            c.pass_at = RidgeFlow::timestamp(c.pass.amount, previous + added, t, open_seconds);
        } else {
            c.pass_at = t;
        }
    }
    float optical_depth_scale = 1;
    bool uniform_extinction = false;
    float peak_slump_um = 0.f;
    std::unique_ptr<OilSpectrum> palette;
    OilSpectrum::Film *backing(size_t i) {
        return coating().finite() ? &palette->backing[i] : nullptr;
    }
    CoatingResponse coating() const { return {optical_depth_scale, uniform_extinction, palette.get(), oil_clock}; }
    Tint tint(const float *c) const {
        Tint result = palette ? Tint{{c[0],c[1],c[2],c[3]}} : pigment({c[0],c[1],c[2]});
        for (auto &part : result.parts) part *= 1.f-c[4];
        result.parts[4] = c[4];
        return result;
    }
    bool ordered_aging = true;
    bool ordered_buried_optics = false;
    CuringCell &curing_cell(size_t i) {
        auto &cell=curing[i];
        if (!cell) cell=std::make_unique<CuringCell>(canvas[i]);
        return *cell;
    }
    void seal(Cell &c, size_t i, const CoatOptics &coat, const Tint &color) {
        if (auto *light=backing(i)) palette->coat(*light,coat.recipe(color.parts),coat.amount*optical_depth_scale);
        else bind_optics(c,[&](Color under) { return coat.render(coating(),under,{0,color}); });
        for (const auto &slice : coat.recorded_slices())
            layers.bind(i,w,slice.amount,slice.donor);
    }
    void age_coat(Cell &c, int slot, Paint &paint, double &remainder, float &film, float &at, float t, bool dry) {
        if (paint.amount<=0) return;
        if (deposition_clock && paint.workable_until==0)
            paint.workable_until=at+12.f*open_seconds;
        if (!dry && t<=at) return;
        size_t i=size_t(&c-canvas.data());
        auto &cell=curing_cell(i);
        auto &coat=cell.strata[slot];
        double initial=double(paint.amount)+remainder;
        double wet=0.;
        if (!dry) {
            auto &old=coat.extend().timing;
            if (deposition_clock) old.expires=paint.workable_until;
            else if (initial!=old.last_wet || at!=old.last_at) old.expires=at+12.f*open_seconds;
            if (t<old.expires) wet=RidgeFlow::mobile(initial,at,t,open_seconds);
            old.last_wet=wet;
            old.last_at=t;
        }
        double fixed=initial-wet, thin=film*(fixed/initial);
        const bool record=layers.contains(int(i%w),int(i/w),1,1);
        if (slot==0 && cell.buried) {
            const double fraction=fixed/initial;
            for (auto &layer : *cell.buried) {
                const double portion=layer.wet*fraction, film_portion=layer.film*fraction;
                layer.fixed.add(coating(),portion,film_portion,layer.color,record);
                layer.wet-=portion;
                layer.film-=film_portion;
            }
        } else {
            coat.add(coating(),fixed,thin,paint.color,record);
        }
        record_bound_film(c,thin);
        cell.bound+=fixed;
        cell.donor+=fixed*paint.color.tracer;
        c.bound=float(cell.bound);
        c.bound_tracer=float(cell.donor);
        film=float(film-thin);
        paint.amount=float(wet);
        remainder=wet-paint.amount;
        at=t;
    }
    void settle_stratum(Cell &c, Paint &p, double &correction, float &film, float &at, float t, bool dry) {
        if (p.amount<=0 || (!dry && t<=at))
            return;
        double total=double(p.amount)+correction;
        double wet=dry ? 0 : RidgeFlow::mobile(total,at,t,open_seconds);
        float fixed=float(total-wet);
        float fixed_film=film*float(1.-wet/total);
        bind_optics(c,[&](Color under) { return optics.coat(under,p.color.parts,fixed,fixed_film,coating()); });
        record_bound_film(c,fixed_film);
        c.bound+=fixed;
        c.bound_tracer+=fixed*p.color.tracer;
        layers.bind(size_t(&c-canvas.data()),w,fixed,p.color.tracer);
        film-=fixed_film;
        p.amount=float(wet);
        correction=wet-p.amount;
        at=t;
    }
    OilClock oil_at(const Cell &c,float t) const {
        const auto &active=curing[size_t(&c-canvas.data())];
        const double um=(RidgeFlow::height(c)-(active ? active->ground : c.bound))*paint_unit_um;
        if (um<=OilClock::thin_um) return OilClock(t,open_seconds,um,bool(palette));
        OilClock clock(t,open_seconds,0.,bool(palette));
        clock.adjust_for_layers([&](auto visit) {
            oil_layers(c,[&](Tint color,double wet,float at,double fixed) {
                if (wet<=0 && fixed<=0) return true;
                const double speed=std::max(0.f,t-at)*clock.rate*clock.daily_rate(color.parts);
                return visit((wet+fixed)*paint_unit_um,color.exposure,speed,wet>0);
            });
        });
        return clock;
    }
    double open_glaze(const Cell &c,float t) const {
        if (!oil_clock || !film_backings.empty()) return 1.;
        Tint wash; // A glaze has no tube recipe. Use the ordinary oil rate.
        return OilClock(t,open_seconds,c.glaze_um,false).advance(wash,c.glaze_at,c.glaze_um);
    }
    // Read from the surface down without advancing the painting's clocks.
    template<class Visit> void oil_layers(const Cell &c,Visit visit) const {
        const auto &active=curing[size_t(&c-canvas.data())];
        auto set=[&](int i) { return active ? active->strata[i].amount : 0.; };
        if (!visit(c.pass.color,RidgeFlow::upper(c),c.pass_at,set(2))) return;
        if (!visit(c.exposed.color,RidgeFlow::lower(c),c.exposed_at,set(1))) return;
        if (active && active->buried) {
            auto &layers=*active->buried;
            for (auto i=layers.rbegin();i!=layers.rend();++i)
                if (!visit(i->color,i->wet,c.buried_at,i->fixed.amount)) return;
        } else visit(c.buried.color,RidgeFlow::undercoat(c),c.buried_at,set(0));
    }
    // Convert a penetration into a mobile depth, from the air down.
    // At half mobility a hair reaching 30 µm can draw on 15 µm of oil.
    // Use up the whole reach before letting it sample a deeper color.
    double contact_depth(const Cell &c,double step,float *seated=nullptr) const {
        if (!oil_clock) return step;
        const double depth=step+(seated ? *seated : 0.);
        double reach=depth;
        double lifted=0,limit=1.;
        oil_layers(c,[&](Tint color,double wet,float,double fixed) {
            if (wet<=0 && fixed<=0) return true;
            const double open=OilClock::screen(limit,color.exposure,(wet+fixed)*paint_unit_um);
            lifted+=OilClock::sample(reach,wet+fixed,wet,open);
            return reach>0 && limit>0;
        });
        // A continuous press already crossed the residue left by earlier
        // increments. A new contact starts from the surface again.
        if (seated) *seated=float(std::max(0.,depth-reach-lifted));
        return std::min(step,lifted);
    }
    // Pressure needs only the first wet coat under a hair and a connected
    // film at the rim. Stop reading a deep stack once it exceeds that depth.
    double oil_available(const Cell &c,float t,bool donor=false,
                         double stop=std::numeric_limits<double>::infinity()) const {
        auto clock=oil_at(c,t);
        double sum=0;
        oil_layers(c,[&](Tint color,double amount,float at,double fixed) {
            if (amount>0 || fixed>0)
                sum+=amount*clock.advance(color,at,(amount+fixed)*paint_unit_um)*(donor ? color.tracer : 1.);
            return clock.after>0 && float(sum)<=stop;
        });
        return sum;
    }
    void age_oil(Cell &c,float t) {
        if ((c.pass.amount<=0 || c.pass_at>=t) && (c.exposed.amount<=0 || c.exposed_at>=t) &&
            (c.buried.amount<=0 || c.buried_at>=t)) return;
        const size_t i=size_t(&c-canvas.data());
        // The first pass can age for many touches before any pigment
        // binds. Only keep a curing record when there is something in it.
        CuringCell first(c);
        auto &active=curing[i];
        auto &cell=active ? *active : first;
        auto clock=oil_at(c,t);
        const bool record=layers.contains(int(i%w),int(i/w),1,1);
        auto age=[&](Tint &color,double &amount,double &film,float at,CoatOptics &fixed) {
            // A stripped coat with no mobile paint left still sets over
            // the layers below. Keep its place in the drying clock.
            if (amount<=0 && fixed.amount<=0) return;
            const double fraction=clock.advance(color,at,(amount+fixed.amount)*paint_unit_um);
            if (amount<=0 || fraction==1.) return;
            const double set=amount*(1.-fraction),thin=film*(1.-fraction);
            fixed.add(coating(),set,thin,color,record);
            record_bound_film(c,thin);
            cell.bound+=set;
            cell.donor+=set*color.tracer;
            amount*=fraction;
            film*=fraction;
        };
        auto slots=wet_slots(c);
        for (int j=2;j>=0;--j) {
            auto &slot=slots[j];
            if (slot.paint.amount<=0 && cell.strata[j].amount<=0) continue;
            if (j==0 && cell.buried) {
                auto &stack=*cell.buried;
                RidgeFlow::Mixture left;
                for (auto it=stack.rbegin();it!=stack.rend();++it) {
                    age(it->color,it->wet,it->film,slot.at,it->fixed);
                    left.add_color(it->color,it->wet);
                    left.film+=it->film;
                }
                left.wet=left.amount;
                left.store(slot.paint,slot.remainder,slot.film,slot.at,t,open_seconds);
            } else {
                double amount=slot.depth(),film=slot.film;
                age(slot.paint.color,amount,film,slot.at,cell.strata[j]);
                slot.paint.amount=float(amount);
                slot.remainder=amount-slot.paint.amount;
                slot.film=float(film);
                slot.at=t;
            }
        }
        c.bound=float(cell.bound);
        c.bound_tracer=float(cell.donor);
        if (!active && (cell.strata[0].amount>0 || cell.strata[1].amount>0 || cell.strata[2].amount>0))
            active=std::make_unique<CuringCell>(std::move(first));
    }
    // Setting a glaze also binds paint moved by the last leveling step.
    void settle_workable(Cell &c,float t,bool dry=false) {
        before_surface_write(c);
        if (ordered_aging) {
            if (oil_clock && !dry) age_oil(c,t);
            else {
                age_coat(c,0,c.buried,c.buried_roundoff,c.buried_film,c.buried_at,t,dry);
                age_coat(c,1,c.exposed,c.exposed_roundoff,c.exposed_film,c.exposed_at,t,dry);
                age_coat(c,2,c.pass,c.pass_roundoff,c.pass_film,c.pass_at,t,dry);
            }
            if (c.buried.amount==0 && c.exposed.amount==0 && c.pass.amount==0) {
                size_t i=size_t(&c-canvas.data());
                if (auto &cell=curing[i]) {
                    if (cell->buried)
                        for (const auto &layer : *cell->buried) seal(c,i,layer.fixed,layer.color);
                    auto slots=wet_slots(c);
                    for (size_t j=0;j<slots.size();++j) seal(c,i,cell->strata[j],slots[j].paint.color);
                    cell.reset();
                }
                // A filter can join the backing once the glaze and the
                // paint below have both set. Leave adjacent wet washes alone.
                if (!dry && c.glaze_um>0 && open_glaze(c,t)==0) {
                    if (layers.contains(int(i%w),int(i/w),1,1)) layers.bound_glaze=true;
                    c.set_glaze(backing(i));
                }
            }
            return;
        }
        settle_stratum(c,c.buried,c.buried_roundoff,c.buried_film,c.buried_at,t,dry);
        settle_stratum(c,c.exposed,c.exposed_roundoff,c.exposed_film,c.exposed_at,t,dry);
        settle_stratum(c,c.pass,c.pass_roundoff,c.pass_film,c.pass_at,t,dry);
    }
    static void lift_wet(Paint &p,double &roundoff,float &film,double &budget,RidgeFlow::Mixture &parcel) {
        double total=double(p.amount)+roundoff;
        if (budget<=0 || total<=0) return;
        double take=CuringCell::draw(total,budget,parcel.amount);
        parcel.add(p,film,take,take);
        film*=float((total-take)/total);
        p.amount=float(total-take);
        roundoff=(total-take)-p.amount;
        budget=std::max(0.,budget-take);
    }
    void scale_buried_optics(Cell &c,double before) {
        if (!ordered_buried_optics || before<=0) return;
        const double after=RidgeFlow::undercoat(c);
        if (after==before) return;
        const auto &cell=curing[size_t(&c-canvas.data())];
        if (!cell || !cell->buried) return;
        const double fraction=after/before;
        for (auto &layer : *cell->buried) {
            layer.wet*=fraction;
            layer.film*=fraction;
        }
    }
    CuringCell *wet_stack(Cell &c) {
        if (!surface_pickup) return nullptr;
        auto *stack=curing[size_t(&c-canvas.data())].get();
        return stack && stack->buried ? stack : nullptr;
    }
    // A hair entrains a fraction of the column it contacts. A zero draw
    // samples its color without withdrawing paint.
    Tint brush_pickup(Cell &c,float deep,float depth,float volume) {
        const float drawn=volume/cell_area;
        if (full_rework_depth==0) {
            if (volume>0) {
                c.rubbed*=1.f-drawn/(depth+c.bound+c.pass.amount);
                c.exposed_film*=1.f-volume/(depth*cell_area);
                c.exposed.remove(drawn);
            }
            return c.exposed.color;
        }
        if (drawn>0) c.rubbed*=1.f-float(drawn/RidgeFlow::height(c));
        auto withdraw=[](Paint &p,double &remainder,float &film,float q) {
            if (q<=0 || p.amount<=0) return;
            const float fraction=std::max(0.f,1.f-q/p.amount);
            film*=fraction;
            remainder*=fraction;
            p.remove(q);
        };
        Tint color=c.exposed.color;
        const float lower=drawn*(deep/depth);
        if (deep>0) {
            Tint under=c.buried.color;
            if (auto *stack=wet_stack(c)) {
                under=stack->contact(c,deep,std::min(1.f,drawn/depth)).color();
            } else if (lower>0) {
                const double before=RidgeFlow::undercoat(c);
                withdraw(c.buried,c.buried_roundoff,c.buried_film,lower);
                scale_buried_optics(c,before);
            }
            color=oil_clock && deep==depth ? under : mix(color,under,deep/depth);
        }
        withdraw(c.exposed,c.exposed_roundoff,c.exposed_film,drawn-lower);
        return color;
    }
    void lift_buried(Cell &c,double &budget,RidgeFlow::Mixture &parcel) {
        const double before=RidgeFlow::undercoat(c);
        if (budget<=0 || before<=0) return;
        if (auto *stack=wet_stack(c)) {
            auto lifted=stack->contact(c,budget,1.,parcel.amount);
            parcel.add_fraction(lifted,1.);
            budget=std::max(0.,budget-lifted.amount);
            return;
        }
        lift_wet(c.buried,c.buried_roundoff,c.buried_film,budget,parcel);
        scale_buried_optics(c,before);
    }
    void receive_displacement(int x,int y,const RidgeFlow::Mixture &parcel,double share,
                              bool fresh,float t,float distance,float width,bool ordered_contact=false) {
        if (parcel.amount==0) return;
        Cell &c=canvas[size_t(y)*w+x];
        if (fresh || oil_clock) expose(c,t,distance,width,ordered_contact);
        else settle_workable(c,t);
        // Displaced oil travels under this brush's fresh paint. Older
        // clocks can still add it to an untouched site's previous pass.
        bool top=fresh || (c.contact!=stroke_number && c.pass.amount>0);
        Paint &store=top ? c.pass : c.exposed;
        double &correction=top ? c.pass_roundoff : c.exposed_roundoff;
        float &film=top ? c.pass_film : c.exposed_film;
        float &at=top ? c.pass_at : c.exposed_at;
        RidgeFlow::Mixture result;
        double prior=double(store.amount)+correction;
        result.add(store,film,prior,prior);
        result.add_fraction(parcel,share);
        result.store(store,correction,film,at,t,open_seconds);
        ridge.mark(x,y);
    }
    void take_displacement(int x,int y,double budget,float t,RidgeFlow::Mixture &older,RidgeFlow::Mixture &fresh) {
        Cell &c=canvas[size_t(y)*w+x];
        settle_workable(c,t);
        displace(c,x,y,budget,older,fresh);
    }
    double squeeze_amount(const Cell &c,double step,float &fixed) const {
        if (!oil_clock || paint_unit_um<=0) return contact_depth(c,step,&fixed);
        const double wet=RidgeFlow::upper(c)+RidgeFlow::lower(c)+RidgeFlow::undercoat(c);
        const double grain=OilClock::grain_um/paint_unit_um;
        const float start=fixed;
        const double full=contact_depth(c,step,&fixed);
        if (full<=0 || wet>=full+grain) return full;

        // The approach is shared between crossing set pigment and expelling
        // oil. Start with pure liquid. Only a partly set layer needs a search
        // for the depth where both limits agree. Each trial reads the same bed.
        double lo=SqueezePatch::expelled(wet,step,grain),hi=step;
        double reach=lo;
        for (int i=0;;++i) {
            fixed=start;
            const double moved=contact_depth(c,reach,&fixed);
            const double through=SqueezePatch::expelled(wet,step-(reach-moved),grain);
            if (std::abs(moved-through)<=1e-10 || i==32) return moved;
            if (moved<through) lo=reach;
            else hi=reach;
            reach=.5*(lo+hi);
        }
    }
    // Sliding and blending already request volumes of mobile paint.
    void squeeze_at(int x,int y,double reach,float t,RidgeFlow::Mixture &older,RidgeFlow::Mixture &fresh) {
        Cell &c=canvas[size_t(y)*w+x];
        settle_workable(c,t);
        auto &site=current_patch.sites[current_patch.index(x,y)];
        displace(c,x,y,squeeze_amount(c,reach,site.fixed),older,fresh);
    }
    void displace(Cell &c,int x,int y,double budget,RidgeFlow::Mixture &older,RidgeFlow::Mixture &fresh) {
        double height=RidgeFlow::height(c);
        lift_wet(c.pass,c.pass_roundoff,c.pass_film,budget,c.contact==stroke_number ? fresh : older);
        lift_wet(c.exposed,c.exposed_roundoff,c.exposed_film,budget,older);
        lift_buried(c,budget,older);
        double moved=fresh.amount+older.amount;
        if (moved==0) return;
        c.rubbed*=float(std::max(0.,1.-moved/height));
        squeezed_volume+=moved*cell_area;
        squeezed_donor+=(fresh.tag+older.tag)*cell_area;
        ridge.mark(x,y);
    }
#include "wet_tool_engine.inc"
    void project_contact_gap(float t,float distance,float width) {
        auto &field=contact_gap;
        auto cell_at=[&](int i)->Cell& {return canvas[size_t(field.top+i/field.nx)*w+field.left+i%field.nx];};
        for (int i=0;i<field.nx*field.ny;++i) field.wet[i]=mobile_depth(cell_at(i),t);
        auto status=field.solve();
        ++gap_status[status];
        if (status!=ContactGap::projected) return;
        std::vector<int> moving;
        for (int i=0;i<field.nx*field.ny;++i) if (field.pressure[i]>0) moving.push_back(i);
        std::sort(moving.begin(),moving.end(),[&](int i,int j) {
            return field.pressure[i]==field.pressure[j] ? i<j : field.pressure[i]>field.pressure[j];
        });
        if (layered_pressure) {
            pressure_layers(moving,t,distance,width);
            return;
        }
        auto &parcels=displacement_parcels;
        parcels.assign(field.wet.size(),{});
        // Arriving liquid can flow through; draw the deficit from this cell's
        // topmost workable layers. Keep older and current-pass paint distinct.
        auto receive=[&](int i,double share) {
            if (share<=0) return;
            int x=field.left+i%field.nx,y=field.top+i/field.nx;
            receive_displacement(x,y,parcels[i].older,share,false,t,distance,width);
            receive_displacement(x,y,parcels[i].fresh,share,true,t,distance,width);
        };
        for (int i:moving) {
            double total=0, p=field.pressure[i];
            field.neighbors(i,[&](int j){total+=std::max(0.,p-field.pressure[j]);});
            if (total<=0) continue;
            auto &a=parcels[i];
            double needed=total-a.older.amount-a.fresh.amount;
            if (needed>0)
                take_displacement(field.left+i%field.nx,field.top+i/field.nx,needed,t,a.older,a.fresh);
            double amount=a.older.amount+a.fresh.amount;
            if (amount<=0) continue;
            double denominator=std::max(amount,total);
            field.neighbors(i,[&](int j){
                if (p<=field.pressure[j]) return;
                double share=(p-field.pressure[j])/denominator;
                parcels[j].older.add_fraction(a.older,share);
                parcels[j].fresh.add_fraction(a.fresh,share);
            });
            receive(i,1.-total/denominator);
            a={};
        }
        for (int i=0;i<field.nx*field.ny;++i)
            if (parcels[i].older.amount+parcels[i].fresh.amount>0) receive(i,1.);
    }

    template<class F> void under_tip(const SqueezePatch::Tip &tip,double cx,double cy,float t,const F &visit) const {
        int x0=std::max(0,int(std::floor(cx-tip.r))),x1=std::min(w,int(std::ceil(cx+tip.r)));
        int y0=std::max(0,int(std::floor(cy-tip.r))),y1=std::min(h,int(std::ceil(cy+tip.r)));
        for (int y=y0;y<y1;++y) for (int x=x0;x<x1;++x) {
            double dx=x+.5-cx,dy=y+.5-cy,r2=tip.r*tip.r-dx*dx-dy*dy;
            if (r2<=0) continue;
            double sag=std::max(0.,(tip.r-std::sqrt(r2))*gap_pixel_um/paint_unit_um-tip.depth);
            double firm=firm_surface_um(canvas[size_t(y)*w+x],t)/paint_unit_um;
            visit(x,y,sag-firm);
        }
    }

    double seated_plane(const SqueezePatch::Tip &tip,double x,double y,float t) const {
        double plane=tip.plane_um/paint_unit_um;
        under_tip(tip,x,y,t,[&](int,int,double delta){plane=std::max(plane,-delta);});
        return plane;
    }

    struct WetSlot {
        Paint &paint;
        double &remainder;
        float &film,&at;
        double depth() const {return paint.amount+remainder;}
    };
    static std::array<WetSlot,3> wet_slots(Cell &c) {
        return {{{c.buried,c.buried_roundoff,c.buried_film,c.buried_at},
                 {c.exposed,c.exposed_roundoff,c.exposed_film,c.exposed_at},
                 {c.pass,c.pass_roundoff,c.pass_film,c.pass_at}}};
    }
    using Layers=std::array<RidgeFlow::Mixture,3>;
    void receive_layers(int x,int y,const Layers &bands,double share,float t,float distance,float width) {
        if (share<=0 || bands[0].amount+bands[1].amount+bands[2].amount==0) return;
        Cell &c=canvas[size_t(y)*w+x];
        expose(c,t,distance,width);
        auto slots=wet_slots(c);
        for (size_t k=0;k<slots.size();++k) {
            if (bands[k].amount==0) continue;
            auto &slot=slots[k];
            RidgeFlow::Mixture mixed;
            mixed.add_fraction(bands[k],share);
            mixed.add(slot.paint,slot.film,slot.depth(),slot.depth());
            mixed.store(slot.paint,slot.remainder,slot.film,slot.at,t,open_seconds);
        }
        ridge.mark(x,y);
    }
    double draw_pressure_layers(int x,int y,double demand,bool covered,Layers &drawn,
                                float t,float distance,float width) {
        Cell &c=canvas[size_t(y)*w+x];
        if (mobile_depth(c,t)<=0) return 0.;
        expose(c,t,distance,width);
        auto slots=wet_slots(c);
        double wet=slots[0].depth()+slots[1].depth()+slots[2].depth();
        if (wet<=0) return 0.;
        double local=std::min(demand,wet),limit=1.,z=0.,below=0.;
        std::array<double,3> profile{};
        for (size_t k=0;k<slots.size();++k) {
            double depth=slots[k].depth(),uniform=local*depth/wet;
            z=std::clamp(z+depth/wet,0.,1.);
            // Integral of the pressure-driven velocity from the bed to z.
            // A wetted tip has two no-slip walls. The exterior film has
            // zero shear at its upper free surface.
            double integral=covered ? z*z*(3.-2.*z) : .5*z*z*(3.-z);
            profile[k]=local*(integral-below);
            below=integral;
            if (profile[k]>depth)
                limit=std::min(limit,std::max(0.,depth-uniform)/(profile[k]-uniform));
        }
        double moved=0,tag=0,height=RidgeFlow::height(c);
        for (size_t k=0;k<slots.size();++k) {
            auto &s=slots[k];
            double uniform=local*s.depth()/wet;
            double amount=uniform+limit*(profile[k]-uniform);
            lift_wet(s.paint,s.remainder,s.film,amount,drawn[k]);
            moved+=drawn[k].amount;
            tag+=drawn[k].tag;
        }
        c.rubbed*=float(std::max(0.,1.-moved/height));
        squeezed_volume+=moved*cell_area;
        squeezed_donor+=tag*cell_area;
        ridge.mark(x,y);
        return moved;
    }
    void pressure_layers(const std::vector<int> &moving,float t,float distance,float width) {
        auto &f=contact_gap;
        std::vector<Layers> incoming(f.wet.size());
        for (int i:moving) {
            double demand=0,p=f.pressure[i];
            f.neighbors(i,[&](int j){demand+=std::max(0.,p-f.pressure[j]);});
            if (demand<=0) continue;
            int x=f.left+i%f.nx,y=f.top+i/f.nx;
            Layers drawn{};
            double local=draw_pressure_layers(x,y,demand,std::isfinite(f.gap[i]),drawn,t,distance,width);
            auto &received=incoming[i];
            double through=0,available=received[0].amount+received[1].amount+received[2].amount;
            if (local<demand && available>0) through=std::min(1.,(demand-local)/available);
            for (size_t k=0;k<drawn.size();++k) drawn[k].add_fraction(received[k],through);
            f.neighbors(i,[&](int j){
                if (p<=f.pressure[j]) return;
                double share=(p-f.pressure[j])/demand;
                for (size_t k=0;k<drawn.size();++k) incoming[j][k].add_fraction(drawn[k],share);
            });
            receive_layers(x,y,received,1.-through,t,distance,width);
            received={};
        }
        for (size_t i=0;i<incoming.size();++i)
            receive_layers(f.left+i%f.nx,f.top+i/f.nx,incoming[i],1.,t,distance,width);
    }
    void slide_layers(int left,int top,int nx,const std::vector<double> &outgoing,
                     const std::vector<double> &ex,const std::vector<double> &sy,float t,float distance,float width) {
        std::vector<Layers> arriving(outgoing.size());
        for (size_t i=0;i<outgoing.size();++i) {
            if (outgoing[i]==0) continue;
            int x=left+i%nx,y=top+i/nx;
            Cell &c=canvas[size_t(y)*w+x];
            if (mobile_depth(c,t)<=0) continue;
            // Bring neighbors to the same pass before assigning depths.
            expose(c,t,distance,width);
            auto slots=wet_slots(c);
            double wet=slots[0].depth()+slots[1].depth()+slots[2].depth();
            if (wet<=0) continue;
            double floor=0,moved=0,tag=0,height=RidgeFlow::height(c);
            for (size_t k=0;k<slots.size();++k) {
                auto &slot=slots[k];
                double depth=slot.depth();
                if (depth<=0) continue;
                // Integral of the linear velocity profile over [floor,floor+depth].
                // outgoing already includes the one-half depth-average factor.
                double amount=outgoing[i]*depth*(2*floor+depth)/wet;
                floor+=depth;
                RidgeFlow::Mixture parcel;
                lift_wet(slot.paint,slot.remainder,slot.film,amount,parcel);
                moved+=parcel.amount;
                tag+=parcel.tag;
                auto send=[&](size_t to,double flow){
                    if (flow>0) arriving[to][k].add_fraction(parcel,flow/outgoing[i]);
                };
                send(i+1,ex[i]);
                send(i+nx,sy[i]);
                if (i%nx>0) send(i-1,-ex[i-1]);
                if (i>=size_t(nx)) send(i-nx,-sy[i-nx]);
            }
            c.rubbed*=float(std::max(0.,1.-moved/height));
            squeezed_volume+=moved*cell_area;
            squeezed_donor+=tag*cell_area;
            ridge.mark(x,y);
        }
        // Upwind fluxes use the original column. Each arriving stratum joins
        // its own band only after all source columns have been sampled.
        for (size_t i=0;i<arriving.size();++i) {
            auto &bands=arriving[i];
            if (bands[0].amount+bands[1].amount+bands[2].amount==0) continue;
            int x=left+i%nx,y=top+i/nx;
            receive_layers(x,y,bands,1.,t,distance,width);
        }
    }

    void slide_under_tips(const std::vector<SqueezePatch::Tip> &tips,float t,float distance,float width) {
        double travel=0;
        for (const auto &tip:tips) if (tip.sustained)
            travel=std::max({travel,std::abs(tip.dx),std::abs(tip.dy)});
        if (travel==0) return;
        // Four faces could drain one pixel. At most 0.4 cell of wall travel
        // per axis per substep bounds their total outgoing film fraction at 0.8.
        // The fastest upper stratum can travel at the wall speed.
        int steps=int(std::ceil(travel/(layered_sliding ? .25 : .4)));
        for (int step=0;step<steps;++step) {
            double back=1.-(step+.5)/steps;
            int left=w,top=h,right=0,bottom=0;
            for (const auto &tip:tips) if (tip.sustained) {
                double x=tip.x-back*tip.dx,y=tip.y-back*tip.dy;
                left=std::min(left,std::clamp(int(std::floor(x-tip.r))-1,0,w));
                right=std::max(right,std::clamp(int(std::ceil(x+tip.r))+1,0,w));
                top=std::min(top,std::clamp(int(std::floor(y-tip.r))-1,0,h));
                bottom=std::max(bottom,std::clamp(int(std::ceil(y+tip.r))+1,0,h));
            }
            if (left>=right || top>=bottom) continue;
            int nx=right-left,ny=bottom-top;
            size_t size=size_t(nx)*ny;
            std::vector<SlidingFace> east(size),south(size);
            auto cover_faces=[&](const auto &tip,bool horizontal,double plane) {
                double x=tip.x-tip.dx*back,y=tip.y-tip.dy*back;
                double normal=horizontal ? x : y,along=horizontal ? y : x;
                int low=horizontal ? left : top,high=horizontal ? right : bottom;
                int start=horizontal ? top : left,end=horizontal ? bottom : right;
                for (int face=std::max(low+1,int(std::ceil(normal-tip.r)));
                     face<std::min(high,int(std::ceil(normal+tip.r)));++face) {
                    double offset=face-normal;
                    double span=std::sqrt(std::max(0.,tip.r*tip.r-offset*offset));
                    for (int row=std::max(start,int(std::floor(along-span)));
                         row<std::min(end,int(std::ceil(along+span)));++row) {
                        size_t i=horizontal ? size_t(row-top)*nx+face-left-1 : size_t(face-top-1)*nx+row-left;
                        auto &segment=horizontal ? east[i] : south[i];
                        // Interpolate the free surface at the face. Invert the
                        // same spherical cap as the gap solve to find the wet
                        // chord. A tip above the film cannot drive this face.
                        double wet_span=span;
                        if (limit_sliding_to_film) {
                            int gx=horizontal ? face-1 : row,gy=horizontal ? row : face-1;
                            size_t ci=size_t(gy)*w+gx;
                            double surface=.5*(free_surface_um(canvas[ci])+free_surface_um(canvas[ci+(horizontal?1:w)]))/paint_unit_um;
                            if (surface<plane) continue;
                            double depth=std::min(tip.r,(surface-plane+tip.depth)*paint_unit_um/gap_pixel_um);
                            wet_span=std::sqrt(std::max(0.,depth*(2*tip.r-depth)-offset*offset));
                        }
                        segment.cover(std::max(0.,along-wet_span-row),std::min(1.,along+wet_span-row),
                                      (horizontal ? tip.dx : tip.dy)/steps);
                    }
                }
            };
            for (const auto &tip:tips) if (tip.sustained) {
                double plane=limit_sliding_to_film ? seated_plane(tip,tip.x-tip.dx*back,tip.y-tip.dy*back,t) : 0.;
                cover_faces(tip,true,plane);
                cover_faces(tip,false,plane);
            }
            // The upwind film belongs to the start of the substep. Withdraw
            // it from all source cells before applying any incoming parcels.
            std::vector<double> outgoing(size),ex(size),sy(size);
            for (size_t i=0;i<size;++i) {
                ex[i]=east[i].mean_film_travel();
                sy[i]=south[i].mean_film_travel();
                if (ex[i]>0) outgoing[i]+=ex[i];
                if (ex[i]<0) outgoing[i+1]-=ex[i];
                if (sy[i]>0) outgoing[i]+=sy[i];
                if (sy[i]<0) outgoing[i+nx]-=sy[i];
            }
            if (layered_sliding) {
                slide_layers(left,top,nx,outgoing,ex,sy,t,distance,width);
                continue;
            }
            std::vector<DisplacedPaint> drawn(size),arriving(size);
            for (size_t i=0;i<size;++i) if (outgoing[i]>0) {
                int x=left+i%nx,y=top+i/nx;
                double amount=mobile_depth(canvas[size_t(y)*w+x],t)*outgoing[i];
                if (amount>0) take_displacement(x,y,amount,t,drawn[i].older,drawn[i].fresh);
            }
            auto move=[&](size_t i,size_t j,double v) {
                if (v==0) return;
                if (v<0) std::swap(i,j);
                double share=std::abs(v)/outgoing[i];
                arriving[j].older.add_fraction(drawn[i].older,share);
                arriving[j].fresh.add_fraction(drawn[i].fresh,share);
            };
            for (size_t i=0;i<size;++i) {
                move(i,i+1,ex[i]);
                move(i,i+nx,sy[i]);
            }
            for (size_t i=0;i<size;++i) {
                int x=left+i%nx,y=top+i/nx;
                receive_displacement(x,y,arriving[i].older,1.,false,t,distance,width);
                receive_displacement(x,y,arriving[i].fresh,1.,true,t,distance,width);
            }
        }
    }

    void squeeze_under_tips(const std::vector<SqueezePatch::Tip> &tips,float t,float distance,float width) {
        if (tips.empty()) return;
        int left=w,top=h,right=0,bottom=0;
        double radius=0,excluded=0;
        for (const auto &tip:tips) {
            radius+=tip.r;
            excluded=std::max(excluded,tip.depth);
            left=std::min(left,std::clamp(int(std::floor(tip.x-tip.r))-1,0,w));
            right=std::max(right,std::clamp(int(std::ceil(tip.x+tip.r))+1,0,w));
            top=std::min(top,std::clamp(int(std::floor(tip.y-tip.r))-1,0,h));
            bottom=std::max(bottom,std::clamp(int(std::ceil(tip.y+tip.r))+1,0,h));
        }
        if (left>=right || top>=bottom) return;
        radius/=tips.size();
        if (gap_wet_film) {
            int halo=int(std::ceil(5*radius));
            left=std::max(0,left-halo); top=std::max(0,top-halo);
            right=std::min(w,right+halo); bottom=std::min(h,bottom+halo);
        }
        auto &field=contact_gap;
        field.reset(left,top,right-left,bottom-top);
        // Seat each rounded tip on the highest firm contact it spans. The
        // nominal plane limits immersion after release. Pressure flattens the
        // spherical cap by the specified squeeze depth at full transfer force.
        for (const auto &tip:tips) {
            double plane=seated_plane(tip,tip.x,tip.y,t);
            under_tip(tip,tip.x,tip.y,t,[&](int x,int y,double delta){
                size_t i=size_t(y-top)*field.nx+x-left;
                field.gap[i]=std::min(field.gap[i],std::max(0.,plane+delta));
            });
        }
        if (gap_wet_film && radius>0 && excluded>0) {
            for (int i=0;i<field.nx*field.ny;++i) {
                if (std::isfinite(field.gap[i])) continue;
                const Cell &cell=canvas[size_t(top+i/field.nx)*w+left+i%field.nx];
                double wet=mobile_depth(cell,t);
                if (wet<=0) continue;
                double film=std::min(1.,wet/excluded);
                field.release[i]=1./(radius*radius*film*film*film);
            }
        }
        project_contact_gap(t,distance,width);
    }
    bool has_mobile(const Cell &c,float t) const {
        return oil_clock ? float(oil_available(c,t,false,0.))>0 : mobile_depth(c,t)>0;
    }
    void squeeze_by_pressure(double length,float t,float distance,float width) {
        int margin=int(std::ceil(5*length));
        int x0=std::max(0,current_patch.left-margin), y0=std::max(0,current_patch.top-margin);
        int nx=std::min(w,current_patch.right+margin)-x0, ny=std::min(h,current_patch.bottom+margin)-y0;
        if (nx<=0 || ny<=0) return;
        RimPressure &field=rim_field;
        field.reset(nx,ny);
        bool outlet=false,loaded=false;
        const double rim_um=std::max(min_conducting_film_um,OilClock::grain_um);
        const double stop=paint_unit_um>0 ? rim_um/paint_unit_um : 0.;
        for (int j=0;j<ny;++j) for (int i=0;i<nx;++i) {
            int k=j*nx+i,x=i+x0,y=j+y0;
            field.release[k]=current_patch.open_fraction(x,y)/(length*length);
            outlet|=field.release[k]>0;
            const Cell &cell=canvas[size_t(y)*w+x];
            double depth=current_patch.at(x,y);
            if (depth==0) {
                // Outside contact, dry ground and films below the conducting
                // threshold collect paint without relaying pressure.
                const double film=oil_clock ? float(oil_available(cell,t,false,stop)) : mobile_depth(cell,t);
                const double um=film*paint_unit_um;
                if (film<=0 || (min_conducting_film_um>0 && um<=min_conducting_film_um))
                    field.dry_edge[k]=1;
                else if (oil_clock && um<OilClock::grain_um) {
                    // Below a grain the path to the next wet cell narrows.
                    // Thin-film conductance scales with the cube of the gap.
                    const double h=um/OilClock::grain_um;
                    const double flow=h*h*h;
                    if (flow<=std::numeric_limits<double>::epsilon()) field.dry_edge[k]=1;
                    else field.release[k]/=flow;
                }
                continue;
            }
            double closing=current_patch.closing(previous_patch,x,y);
            if (closing>0 && has_mobile(cell,t)) {
                field.source[k]=closing;
                loaded=true;
            }
        }
        if (!outlet || !loaded) return;
        auto &batches=displacement_parcels;
        batches.clear();
        batches.resize(size_t(nx)*ny);
        for (int i=0;i<nx*ny;++i) if (field.source[i]>0) {
            auto &p=batches[i];
            squeeze_at(x0+i%nx,y0+i/nx,field.source[i],t,p.older,p.fresh);
            field.source[i]=p.older.amount+p.fresh.amount;
        }
        field.solve();
        pressure_receiving_fraction.assign(batches.size(),pressure_set_underpaint ? 0. : -1.);
        if (pressure_set_underpaint) {
            pressure_surface.resize(batches.size());
            for (int i=0;i<nx*ny;++i) {
                const Cell &cell=canvas[size_t(y0+i/nx)*w+x0+i%nx];
                double wet=mobile_depth(cell,t);
                pressure_surface[i]={
                    std::max(0.,RidgeFlow::height(cell)-wet),wet,
                    wet+batches[i].fresh.amount+batches[i].older.amount
                };
            }
        }
        field.route([&](int i,int j,double share) {
            if (pressure_set_underpaint) {
                // An exposed set coat can leave a step into the receiver.
                // Its mobile film bridges part of that step. The remaining
                // rise restricts a shallow parcel, which stays on the near side.
                const auto &from=pressure_surface[i];
                const auto &to=pressure_surface[j];
                double rise=to.firm_paint-from.firm_paint-to.initial_workable;
                if (rise>0) {
                    double column=from.remaining_workable+batches[i].older.amount+batches[i].fresh.amount;
                    if (column<=0) return;
                    double passed=share*std::max(0.,1.-rise/column);
                    pressure_receiving_fraction[i]+=share-passed;
                    share=passed;
                }
            }
            if (batches[i].older.amount>0) batches[j].older.add_fraction(batches[i].older,share);
            if (batches[i].fresh.amount>0) batches[j].fresh.add_fraction(batches[i].fresh,share);
        },[&](int i,double share) {
            if (pressure_set_underpaint) pressure_receiving_fraction[i]+=share;
            else pressure_receiving_fraction[i]=share;
        });
        // Upstream parcels reach each cell before its receive callback. Apply
        // those independent canvas writes in row order, keeping old paint
        // below fresh paint at each cell.
        for (int i=0;i<nx*ny;++i) {
            double share=pressure_receiving_fraction[i];
            if (share<0 || (pressure_set_underpaint && share==0)) continue;
            int x=x0+i%nx, y=y0+i/nx;
            receive_displacement(x,y,batches[i].older,share,false,t,distance,width);
            receive_displacement(x,y,batches[i].fresh,share,true,t,distance,width);
        }
    }
    void squeeze(const std::vector<SqueezePatch::Tip> &tips,float t,float distance,float width) {
        if (gap_pixel_um>0) {
            if (sliding_contact) slide_under_tips(tips,t,distance,width);
            squeeze_under_tips(tips,t,distance,width);
            return;
        }
        current_patch.raster(tips,w,h,pressure_rim);
        double radius=0;
        for (const auto &tip : tips) radius+=tip.r;
        if (!tips.empty()) radius/=tips.size();
        if (pressure_rim) {
            if (radius>0) squeeze_by_pressure(radius,t,distance,width);
            std::swap(previous_patch,current_patch);
            return;
        }
        for (int y=current_patch.top;y<current_patch.bottom;++y) {
            for (int x=current_patch.left;x<current_patch.right;++x) {
                double budget=current_patch.closing(previous_patch,x,y);
                if (budget<=0) continue;
                Cell &c=canvas[size_t(y)*w+x];
                if (mobile_depth(c,t)<=0) continue;
                SqueezePatch::Outlet rays[8];
                int count=0;
                double weight=current_patch.outlets(x,y,w,h,rays,count);
                if (count==0) continue;
                RidgeFlow::Mixture older,fresh;
                squeeze_at(x,y,budget,t,older,fresh);
                if (older.amount+fresh.amount==0) continue;
                for (int i=0;i<count;++i) {
                    const auto &r=rays[i];
                    double ray_length=std::hypot(r.dx,r.dy);
                    double extent=std::max(1.,radius/ray_length);
                    int available=1;
                    while (available<extent) {
                        int xx=r.x+available*r.dx, yy=r.y+available*r.dy;
                        if (xx<0 || yy<0 || xx>=w || yy>=h || current_patch.at(xx,yy)>0) break;
                        ++available;
                    }
                    double span=std::min(extent,double(available));
                    for (int k=0;k<available;++k) {
                        double share=r.weight/weight*std::min(1.,span-k)/span;
                        int xx=r.x+k*r.dx, yy=r.y+k*r.dy;
                        receive_displacement(xx,yy,older,share,false,t,distance,width);
                        receive_displacement(xx,yy,fresh,share,true,t,distance,width);
                    }
                }
            }
        }
        std::swap(previous_patch,current_patch);
    }
    void bury_exposed(Cell &c,float t) {
        if (c.exposed.amount<=0) return;
        RidgeFlow::Mixture wet;
        double previous=RidgeFlow::undercoat(c), incoming=RidgeFlow::lower(c);
        wet.add(c.buried,c.buried_film,previous,previous);
        wet.add(c.exposed,c.exposed_film,incoming,incoming);
        wet.store(c.buried,c.buried_roundoff,c.buried_film,c.buried_at,t,open_seconds);
    }
    void preserve_buried_order(Cell &c,size_t i) {
        // Until two colors need the buried slot together, the cell
        // already carries every wet color in order.
        if (oil_clock && !curing[i] && (c.exposed.amount<=0 || c.buried.amount<=0)) return;
        auto &cell=curing_cell(i);
        auto &bands=cell.strata;
        if (c.exposed.amount>0 || bands[1].present()) {
            if (!cell.buried && (c.buried.amount>0 || bands[0].present())) {
                cell.buried=std::make_unique<std::vector<BuriedCoat>>();
                // A wet undercoat survives the erase below and the exposed coat follows it.
                if (RidgeFlow::undercoat(c)>0) cell.buried->reserve(2);
                cell.buried->push_back({std::move(bands[0]),c.buried.color,RidgeFlow::undercoat(c),c.buried_film});
                bands[0]={};
            }
            if (cell.buried) {
                auto &buried=*cell.buried;
                auto live=std::find_if(buried.begin(),buried.end(),[](const BuriedCoat &layer){return layer.wet>0;});
                for (auto it=buried.begin();it!=live;++it) seal(c,i,it->fixed,it->color);
                buried.erase(buried.begin(),live);
                // A scrape can expose any of these colors. Only the older
                // pooled pickup model combines the deepest two coats.
                if (!surface_pickup && buried.size()==CuringCell::pooled_coats) {
                    buried.front().add_on_top(coating(),std::move(buried[1]));
                    buried.erase(buried.begin()+1);
                }
                buried.push_back({std::move(bands[1]),c.exposed.color,RidgeFlow::lower(c),c.exposed_film});
                if (!oil_clock) {
                    const auto &record=buried.back().fixed.history;
                    bands[0].extend().timing=record ? record->timing : CoatOptics::Timing{};
                }
            } else {
                bands[0]=std::move(bands[1]);
                // The wet portion may already have been lifted.
                if (oil_clock) c.buried.color=c.exposed.color;
            }
        }
        bands[1]=std::move(bands[2]);
        bands[2]={};
    }
    std::pair<float,float> reachable(const Cell &c,float contact) const {
        if (full_rework_depth==0)
            return {c.exposed.amount,0};
        // New paint covers the preceding coats while the same brush is down.
        float reach=std::max(0.f,float(contact_depth(c,full_rework_depth*contact))-c.pass.amount);
        return {std::min(c.exposed.amount,reach),std::min(c.buried.amount,std::max(0.f,reach-c.exposed.amount))};
    }
    void expose(Cell &c, float t, float distance, float width, bool ordered_contact=false) {
        const bool layered = full_rework_depth>0 || ordered_contact;
        bool new_contact =
            c.contact != stroke_number || distance - c.last_touch > std::max(8.f, width * .45f);
        if (layered) settle_workable(c,t);
        else before_surface_write(c);
        if (new_contact) {
            size_t i=size_t(&c-canvas.data());
            const auto &fixed=curing[i];
            auto lower_pass=[&] {
                if (layered && ordered_buried_optics) {
                    preserve_buried_order(c,i);
                } else if (fixed) {
                    auto &bands=fixed->strata;
                    seal(c,i,bands[0],c.buried.color);
                    bands[0]=std::move(bands[1]);
                    bands[1]=std::move(bands[2]);
                    bands[2]={};
                }
                if (layered) {
                    bury_exposed(c,t);
                } else {
                    bind_optics(c,[&](Color under) { return optics.coat(under, c.exposed.color.parts, c.exposed.amount, c.exposed_film,coating()); });
                    record_bound_film(c,c.exposed_film);
                    c.bound += c.exposed.amount;
                    c.bound_tracer += c.exposed.amount * c.exposed.color.tracer;
                    layers.bind(size_t(&c-canvas.data()), w, c.exposed.amount, c.exposed.color.tracer);
                }
                c.exposed = c.pass;
                c.exposed_roundoff = c.pass_roundoff;
                c.pass_roundoff = 0;
                c.exposed_film = c.pass_film;
                c.exposed_at = c.pass_at;
                c.pass.amount = 0;
                c.pass_film = 0;
            };
            if (c.pass.amount>0 || (fixed && fixed->strata[2].amount>0)) lower_pass();
            // In oil both working slots belong to this contact. Make room
            // for the displaced ridge above the old paint. Mixing it into a
            // setting coat would trap the ridge and recolor it as it dries.
            if (oil_clock && (c.exposed.amount>0 || (fixed && fixed->strata[1].amount>0))) lower_pass();
            c.contact = stroke_number;
        } else if (oil_clock) {
            if (const auto &fixed=curing[size_t(&c-canvas.data())]) {
                fixed->strata[1].keep_fixed_color(c.exposed.color.parts);
                fixed->strata[2].keep_fixed_color(c.pass.color.parts);
            }
        }
        c.last_touch = distance;
        // Aging binds part of the lower coat in place. Its visible color remains continuous.
        if (!layered && c.exposed.amount > 0 && t > c.exposed_at) {
            float age = (t - c.exposed_at) / open_seconds;
            float mobile = age >= 12.f ? 0.f : c.exposed.amount * std::exp(-age);
            float bound_fraction = 1.f - mobile / c.exposed.amount;
            float bound_film = c.exposed_film * bound_fraction;
            bind_optics(c,[&](Color under) { return optics.coat(under, c.exposed.color.parts, c.exposed.amount - mobile, bound_film,coating()); });
            c.exposed_film -= bound_film;
            record_bound_film(c,bound_film);
            c.bound += c.exposed.amount - mobile;
            c.bound_tracer += (c.exposed.amount - mobile) * c.exposed.color.tracer;
            layers.bind(size_t(&c-canvas.data()), w, c.exposed.amount-mobile, c.exposed.color.tracer);
            c.exposed_roundoff *= mobile / c.exposed.amount;
            c.exposed.amount = mobile;
            c.exposed_at = t;
        }
    }
    static float round_belly_delivery(float amount, float pressure, float distance, float travel, float width) {
        constexpr float opening_pressure = .12625f;
        constexpr float conductance = 20.565446f;
        constexpr float seating_widths = 10.585f;
        constexpr float pressure_power = .889716f;
        constexpr float seating_power = 2.138276f;
        const float load = std::max(0.f, pressure - opening_pressure);
        if (load == 0.f || amount <= 0.f)
            return 0.f;
        const float seated = -std::expm1(-distance / (width * seating_widths));
        const float coupling = conductance * std::pow(load, pressure_power) * std::pow(seated, seating_power);
        return float(BrushFeed::swept_volume(amount, travel * coupling, width));
    }
    void touch(Hair &a, float x, float y, float travel, float fed_travel, float contact, float distance,
               const Brush &brush, float t, float skim, float peel, float pressure, float ux, float uy,
               float ferrule_x, float ferrule_y, float segment_dx = 0, float segment_dy = 0,
               float pickup_skim = -1.f) {
        if (travel <= .0001f)
            return;
        const float width = brush.width;
        float cap = a.tip_capacity;
        float tip_fill = unit(a.tip.amount / cap);
        float belly_fill = unit(a.belly.amount / a.belly_capacity);
        float skin_fill = unit(a.skin.amount / a.skin_capacity);
        float fullness = unit(.68f * tip_fill + .32f * belly_fill + .65f * skin_fill);
        // A sustained pull compresses the wet interior of a round tuft. The
        // connection to the receiving surface opens gradually during travel.
        float pressed_belly = is_round(brush.head) && a.mechanical_contact
            ? round_belly_delivery(a.belly.amount, pressure, distance, travel * contact, width) * (1.f - peel)
            : 0.f;
        // Even a full belly can only wet the strip this hair sweeps in contact.
        if (metered(brush.head))
            pressed_belly = std::min(pressed_belly, a.radius * contact * travel * (1.f - peel));
        if (brush.head == BrushHead::liner && a.mechanical_contact) {
            // A wetted point draws a film from the long hair's own oil channel.
            // Contact gates the outlet, and an emptying channel breaks its wet connection.
            float wetted = std::min(1.f, contact / LinerOil::force) * std::min(1.f, belly_fill / .22f);
            // Each open channel draws against a common hydraulic resistance. A smaller
            // contact patch leaves more of the pressure drop at each remaining outlet.
            const float seated = unit((pressure - LinerOil::opening) / LinerOil::recession);
            const float open_share = std::pow(seated, 2.f / LinerOil::curve);
            const float supply = (1.f + LinerOil::impedance) / (1.f + LinerOil::impedance * open_share);
            pressed_belly = LinerOil::delivery * a.radius * travel * wetted * supply;
        }
        if (is_oil_flat(brush.head) && a.mechanical_contact && belly_fill > 0.f) {
            // A charged bundle puts a film on the canvas through the wet end of each
            // contacting tuft. The swept oil fraction falls as that hair empties.
            const float filled = std::min(1.f, belly_fill * 3.f);
            const float coupling = is_turning_flat(brush.head) ? FlatTurn::delivery : 1.f;
            const float film = OilFlatToe::delivery * coupling * a.radius * travel * filled * (1.f - peel);
            const float stock = float(BrushFeed::swept_volume(a.belly.amount, travel, width * OilFlatToe::wet_length));
            pressed_belly = std::min(film, stock);
        }
        float receiver_head = 0.f;
        if (pressed_belly > 0.f && brush.head == BrushHead::liner)
            receiver_head = LinerOil::meniscus_depth + LinerOil::indent_depth * pressure;
        // A lightly rubbed, almost empty flat leaves a thinner film over neighboring fibers.
        // This is a deposit footprint. Only pigment debited from this hair can enter it.
        float radius = a.radius * (.64f + .49f * contact) *
                       (1.f + 3.6f * skim + .53f * ease(skin_fill * 1.8f) * contact);
        // As the oil bead empties, the exposed tip prints a narrower trace
        // along its slide. A coat picked up on a charged hair also prints in a
        // ribbon. The wider peeling film has its own contact patch below.
        float dry = ease((.66f - fullness) / .52f) * (1.f - skim) * (1.f - peel);
        float wet_coat = ease(skin_fill / .12f) * ease((tip_fill + .4f * belly_fill) / .30f) * (1.f - peel);
        // A bundle fed mostly from its interior can print across its tip.
        // Narrow the wet ribbon in proportion to the fraction on the outside.
        float ribbon_share = inventory_tip_shape ? std::sqrt(a.exterior_share) : 1.f;
        float stripe = std::max(dry, ribbon_share * .85f * wet_coat);
        float tip_along = radius * (1.f + 1.05f * stripe);
        float tip_across = radius * (1.f - .67f * stripe);
        float tip_axis_x = ux, tip_axis_y = uy;
        if (is_turning_flat(brush.head)) {
            // A bent wet bristle seats part of its coated shaft in the ferrule's
            // longitudinal direction. The integrated deposit draws from the same stocks.
            tip_across *= FlatTurn::face_breadth;
            const float face = has_seating_lag(brush.head) ? SettlingFlat::face_length : FlatTurn::face_length;
            tip_along += width * face * contact;
            tip_axis_x = ferrule_y;
            tip_axis_y = -ferrule_x;
        }
        float threshold = .94f - .80f * fullness - .23f * contact - .045f * dry;
        float release = ease((tip_fill + skin_fill) / .17f);
        float draw = contact > 0 ? a.radius * (.27f + .84f * contact) * travel : 0.f;
        float wanted = draw * (.40f + .49f * fullness) * release * (1.f - .92f * skim);
        if (brush.head == BrushHead::detail_round) {
            // A fine round packs several fibers onto one strip. The tip and
            // the oil pressed out behind it share that strip's capacity.
            const float spacing = width / float(brush.hairs.size());
            const float film = std::min(a.radius, spacing) * contact * travel;
            pressed_belly = std::min(pressed_belly, film);
            wanted = std::min(wanted, film - pressed_belly);
        }
        float tip_budget = a.tip.amount, tip_share = 1.f, swept_tip = 0;
        if (brush.feed.active() && wanted > 0) {
            tip_budget = float(BrushFeed::swept_volume(a.tip.amount, travel * contact, width * brush.feed.wet_length_widths));
            tip_share = std::min(1.f, tip_budget / wanted);
        }
        double moving_deposit=0;
        float picked = 0, from_tip = 0, from_skin = 0, from_shank = 0;
        Paint uptake;
        float skin_fraction = unit(skin_fill * 2.0f) * a.skin_share;
        // Paint already outside a charged bristle can touch the ground even if the
        // belly is full. Estimate its depth on the wetted cylindrical flank.
        float wet_core = 0, covered_flank = 0;
        const float contact_length = a.coated_length(width, contact);
        if (split_wet_film) {
            wet_core = ease((tip_fill + .4f * belly_fill) / .30f);
            float coating_depth = a.skin.amount / (2.f * pi * a.radius * contact_length);
            covered_flank = wet_core * coating_depth / (coating_depth + .075f);
        }
        // On a charged hair the exterior coat touches the support before the
        // core. Gripping tufts can carry a band of this coat across the stroke.
        float rim_fraction = ease(skin_fill / (.10f + .35f * (1.f - a.skin_share))) *
                             ease((a.skin_share - .18f) / .78f);
        float rim_span = std::hypot(tip_along * (ux * ferrule_x + uy * ferrule_y),
                                    tip_across * (ux * ferrule_y - uy * ferrule_x));
        float rim_softness = .25f + pitch * (std::abs(ferrule_x) + std::abs(ferrule_y)) / rim_span;
        float crown_contact = ease(skim * 1.25f);
        // Thin paint between the peeling flank and the support spans several
        // fibers. It prints a finite sheet, fed by the hair's own mixed load.
        float sheet_x = a.radius + peel * (2.1f + 2.25f * a.flex);
        float sheet_y = a.radius + peel * (2.05f + 2.75f * a.radius);
        float sheet_norm = 3.f / (pi * sheet_x * sheet_y);
        float sheet_flux = fed_travel * a.radius * peel * (.19f + .23f * contact) * ease(pressure / .28f);
        // An external coat is already outside the hairs. While sliding under load it
        // can split onto clean ground along the flattened flank, even at steady pressure.
        // The interior charge continues to feed the dry tip and peeling footprints.
        float outside = a.skin.amount + a.pocket.amount;
        float bare_core = a.exterior_share * (1.f - ease((tip_fill + belly_fill) / .45f));
        float pressure_head = unit(1.f - a.u * a.u);
        float flooded_grip = 2.6f * pressure_head * pressure_head * pressure_head * contact;
        // A free side of the tuft has less wetted flank in contact with the bed.
        float pickup_capacity = a.skin_capacity *
                                blend(1.f, .035f + .965f * pressure_head * pressure_head, bare_core);
        const float wet_side = std::max(a.exterior_share, covered_flank);
        float flank = wet_side * (sliding_film ? 1.f : ease(skin_fill / .12f)) * (1.f - peel) * contact;
        float flank_length = a.radius * (1.f + 1.4f * flank);
        float flank_width = a.radius + flank * (1.5f * a.radius + .028f * width);
        float film_head = skin_fill * contact * pressure_head;
        float flank_flux = 0.f, swept_skin = 0.f;
        if (sliding_film) {
            // The pressed shaft drags a sheet between a moving hair and a
            // stationary ground. Its mean speed is half the sliding speed.
            // A full core instead delivers the picked-up coat through the tip.
            if (a.skin.amount > 0) {
                float split = -std::expm1(-.5f * fed_travel * contact * (1.f-peel) / contact_length);
                float center_pressure = pressure_head * pressure_head * pressure_head;
                flank_flux = std::min(a.skin.amount, outside * split) * wet_side * center_pressure * (1.f-wet_core);
                swept_skin = float(BrushFeed::swept_volume(a.skin.amount, travel * contact * a.grip, contact_length));
            }
        } else if (film_head > .018f) {
            float split = -std::expm1(-fed_travel * flank / std::max(1.f, .38f * width));
            flank_flux = std::min(a.skin.amount, outside * split);
        }
        float flank_norm = 3.f / (pi * flank_width * flank_length);
        // Keep the leading pickup face independent of the narrower local print.
        const bool separate_pickup = pickup_skim >= 0.f && pickup_skim != skim;
        float pickup_radius = separate_pickup
            ? a.radius * (.64f + .49f * contact) *
              (1.f + 3.6f * pickup_skim + .53f * ease(skin_fill * 1.8f) * contact)
            : radius;
        const bool tint_contact = brush.samples_canvas_tint && tint_pickup_gate > 0.f;
        if (tint_contact)
            pickup_radius *= 1.075625f;
        float extent = peel > 0 ? std::max({tip_along, sheet_x, sheet_y}) : tip_along;
        if (is_turning_flat(brush.head)) extent = std::max(extent, tip_across);
        if (flank_flux > 0)
            extent = std::max({extent, flank_length, flank_width});
        if (separate_pickup) extent = std::max(extent, pickup_radius);
        // A fine sliding tip can fit between two cell centers. Integrate the
        // swept contact over each receiving cell, even on a point-sampled study.
        const bool fine = width < Brush::standard_min_width;
        const bool integrate = integrate_footprint || fine;
        const bool swept = sweep_footprint || fine;
        float half_dx = swept ? .5f * segment_dx : 0.f;
        float half_dy = swept ? .5f * segment_dy : 0.f;
        x -= half_dx;
        y -= half_dy;
        int x0 = std::max(0, int(std::floor((x - (extent + std::abs(half_dx))) * pixels_per_unit - .5f)));
        int x1 = std::min(w - 1, int(std::floor((x + (extent + std::abs(half_dx))) * pixels_per_unit + .5f)));
        int y0 = std::max(0, int(std::floor((y - (extent + std::abs(half_dy))) * pixels_per_unit - .5f)));
        int y1 = std::min(h - 1, int(std::floor((y + (extent + std::abs(half_dy))) * pixels_per_unit + .5f)));
        float norm = 1.f / (pi * tip_along * tip_across * .5f + .15f);
        // The leading face can collect wet paint across the bristle's entire
        // diameter even when only one side of its coating prints behind it.
        float pickup_norm = 1.f / (pi * pickup_radius * pickup_radius * .5f + .15f);
        EllipticFootprint tip_area, pickup_area, sheet_area, flank_area;
        if (integrate || !contact_ground.limits.empty()) {
            tip_area = EllipticFootprint::oriented(tip_along, tip_across, tip_axis_x, tip_axis_y, half_dx, half_dy);
            pickup_area = EllipticFootprint::oriented(pickup_radius, pickup_radius, 1, 0, half_dx, half_dy);
            if (sheet_flux > 0)
                sheet_area = EllipticFootprint::oriented(sheet_x, sheet_y, ux, uy, half_dx, half_dy);
            if (flank_flux > 0)
                flank_area = EllipticFootprint::oriented(flank_length, flank_width, ux, uy, half_dx, half_dy);
        }
        if (integrate) {
            // A tilted, narrow print can visit many empty corners of its
            // enclosing square. Keep the union of all participating faces,
            // including the wider pickup area even on a nearly empty tip.
            double ex = tip_area.reach_x, ey = tip_area.reach_y;
            auto include = [&](const EllipticFootprint &area) {
                ex = std::max(area.reach_x, ex);
                ey = std::max(area.reach_y, ey);
            };
            if (stripe != 0 || separate_pickup || tint_contact) include(pickup_area);
            if (sheet_flux > 0) include(sheet_area);
            if (flank_flux > 0) include(flank_area);
            // The integrator uses float cell centers. Leave more than the
            // coordinate roundoff at the largest supported canvas size.
            auto trim = [&](int &low, int &high, float center, double reach, float half_step) {
                if (reach > 0 && reach < extent + std::abs(half_step) + .5*pitch) {
                    low = std::max(low, int(std::floor((center-reach)*pixels_per_unit-.02)));
                    high = std::min(high, int(std::floor((center+reach)*pixels_per_unit+.02)));
                }
            };
            trim(x0,x1,x,ex,half_dx);
            trim(y0,y1,y,ey,half_dy);
        }
        const float fill_focus = fill_relief && a.mechanical_contact ?
            ease((fullness-.32f)/.36f)*contact*(1.f-peel) : 0.f;
        const float receiver_focus = scumble_relief ?
            ease((.64f-fullness)/.35f) * (1.f-peel) : fill_focus;
        double highest=-std::numeric_limits<double>::infinity(), requested=0.;
        if (receiver_focus > 0) tip_receivers.clear();
        float refused_oil = 0.f;
        bool after_first_contact = false;
        if (receiver_head > 0.f) wet_point_receivers.clear();
        struct Amounts {
            double tip=0,skin=0,belly=0,lift=0,pickup=0;
        } requested_oil;
        exchanges.clear();
        auto sample_coat = [&](TipExchange &site,Cell &c,float room,float pickup_shape) {
            // A hair can lay down paint without touching any earlier coat.
            if (pickup_shape<=0 || (!oil_clock && room<=0 && !tint_contact)) return;
            if (c.exposed.amount<=0 && c.buried.amount<=0) return;
            auto [top,deep]=reachable(c,contact);
            float depth=top+deep;
            float available = depth * cell_area;
            if (available <= 0) return;
            // A pressed, uncharged flat entrains the wet bed across its face.
            // Oil can escape sideways at the free edges of the contact patch.
            // On a thin coat, isolated hair grip again controls pickup.
            float bath = ease(depth / .45f) * bare_core;
            float pickup_grip = blend(a.grip, flooded_grip, bath);
            float entrained = 0;
            if (integrate_pickup) {
                double grip = draw * pickup_shape * pickup_grip * (1. - .985*peel);
                double film = pickup_radius * travel * contact * pickup_shape * wet_core * (1.-peel);
                entrained = float(cell_area * integrated_pickup(depth,grip,film));
            } else {
                entrained = draw * pickup_shape * pickup_grip * (1.f - .985f * peel) *
                                  (.25f + .75f * std::min(1.f, depth)) * cell_area;
                if (sliding_film) {
                    // Empty hairs lose suction at the free sides. Once
                    // wetted, each tuft exchanges a fraction of the oil it
                    // actually crosses, even on a nearly bare support.
                    entrained *= blend(1.f, pressure_head * pressure_head, bare_core);
                    if (wet_core > 0) {
                        float sweep = 2.f * pickup_radius * travel * contact * pickup_shape * (1.f-peel);
                        float swept = available * -std::expm1(-a.grip * sweep);
                        entrained = blend(entrained, swept, wet_core);
                    }
                } else if (split_wet_film && wet_core > 0) {
                    // The sliding wet diameter intercepts a fraction of the mobile bed.
                    // Equal partition is the symmetric liquid-bridge approximation.
                    float swept = 2.f * pickup_radius * travel * contact * pickup_shape;
                    float exchange = .5f * available * wet_core * (1.f - peel) * -std::expm1(-swept);
                    entrained = std::max(entrained, exchange);
                }
            }
            // Tint and pickup sample the same contact column.
            const float sampled=tint_contact ? std::min(available,entrained*tint_pickup_gate) : 0.f;
            if (sampled>0) sampled_canvas_tint.add(sampled,brush_pickup(c,deep,depth,0));
            if (!brush.samples_canvas_tint) {
                site.take=std::min(available,entrained);
                if (!oil_clock) site.take=std::min(room,site.take);
                site.depth=depth;
                site.deep=deep;
            }
        };
        auto transfer = [&](const TipExchange &move,const Amounts &share) {
            const int ix=move.ix,iy=move.iy;
            auto &c=canvas[size_t(iy)*w+ix];
            const float pressed=float(move.pressed*share.belly);
            float qt=float(move.tip*share.tip),qs=float(move.skin*share.skin),qb=pressed;
            const float side=float(move.side*share.skin);
            if (trace) {
                trace->record(TransferKind::tip, ix, iy, a.ordinal, a.ordinal, a.contact_kind(),
                              double(qt)+qs,double(qt)*a.tip.color.tracer+double(qs)*a.skin.color.tracer);
                trace->record(TransferKind::flank, ix, iy, a.ordinal, a.ordinal, a.contact_kind(),
                              side,double(side)*a.skin.color.tracer);
            }
            if (side>0) {
                qs+=side;
                c.pass_film+=side/cell_area;
                pickup_film+=side;
            }
            if (move.peel_skin>0 || move.peel_tip>0 || move.peel_belly>0) {
                const float surface=float(move.peel_skin*share.skin);
                const float film_tip=float(move.peel_tip*share.lift);
                const double shortfall=brush.feed.active() ? 0 : move.peel_tip*(1.-share.lift);
                const float shank=float((move.peel_belly+shortfall)*share.belly);
                if (trace)
                    trace->record(TransferKind::peeling_sheet, ix, iy, a.ordinal, a.ordinal, a.contact_kind(),
                                  double(surface) + film_tip + shank, double(surface) * a.skin.color.tracer +
                                  double(film_tip) * a.tip.color.tracer + double(shank) * a.belly.color.tracer);
                qs+=surface;
                qt+=film_tip;
                qb+=shank;
                if (!oil_clock) from_shank+=shank;
                c.pass_film+=(surface+film_tip+shank)/cell_area;
                moving_deposit+=double(surface)+film_tip+shank;
                peeling_supply[0]+=surface;
                peeling_supply[1]+=film_tip;
                peeling_supply[2]+=shank;
                lift_film+=surface+film_tip+shank;
            }
            if (trace && pressed>0)
                trace->record(TransferKind::pressed_belly,ix,iy,a.ordinal,a.ordinal,a.contact_kind(),
                              pressed,double(pressed)*a.belly.color.tracer);
            if (!oil_clock || after_first_contact) {
                from_shank+=pressed;
                from_tip+=qt;
                from_skin+=qs;
            }
            const float take=float(move.take*share.pickup),deep=move.deep,depth=move.depth;
            if (take>0) {
                Tint picked_color=brush_pickup(c,deep,depth,take);
                if (trace)
                    trace->record(TransferKind::pickup, ix, iy, a.ordinal, a.ordinal, a.contact_kind(),
                                  take, double(take) * picked_color.tracer);
                uptake.add(take, picked_color);
                picked_tracer += double(take) * picked_color.tracer;
                if (c.exposed.amount == 0)
                    c.exposed_roundoff = 0;
                picked += take;
            }
            if (qt + qs + qb > 0) {
                float deposit = (qt + qs + qb) / cell_area;
                c.rubbed = c.rubbed * optics.exp_minus(6.f * deposit * (1.f - crown_contact)) +
                           deposit * crown_contact;
                c.pass.add(qt / cell_area, a.tip.color);
                c.pass.add(qs / cell_area, a.skin.color);
                c.pass.add(qb / cell_area, a.belly.color);
                deposited_tracer += double(qt) * a.tip.color.tracer + double(qs) * a.skin.color.tracer +
                                    double(qb) * a.belly.color.tracer;
                ridge.mark(ix, iy);
                date_deposit(c, deposit, t);
            }
        };
        auto exchange_at = [&](TipReceiver site) {
                auto [ix,iy,demand,coat_share,exposed_tooth,pickup_shape,coating,sheet,pressed_belly,skin_limit,height_um]=site;
                Cell &c = canvas[size_t(iy) * w + ix];
                float skin_left = std::max(0.f, a.skin.amount - from_skin);
                float tip_left = std::max(0.f, a.tip.amount - from_tip);
                float qs = std::min(skin_left, demand * coat_share);
                float qt = std::min(tip_left, demand - qs);
                // Exterior paint touches only the part left open by the actual
                // tip stock. Throttling the core cannot uncover another area.
                float uncovered = std::max(0.f, demand - qs - qt);
                if (brush.feed.active()) {
                    qt = std::min(tip_left,(demand-qs)*tip_share);
                    if (!oil_clock) {
                        qt=std::min(qt,std::max(0.f,tip_budget-swept_tip));
                        swept_tip+=qt;
                    }
                }
                qs += std::min(skin_left - qs, uncovered);
                if (sliding_film) qs = std::min(qs, skin_limit);
                qs *= 1.f - flank;
                TipExchange move{ix,iy,qt,qs};
                if (coating > 0) {
                    // A point already covered by mobile paint accepts less of the
                    // incoming film. Unaccepted material stays on this bristle.
                    float surface_depth = mobile_depth(c, t);
                    float gap = .018f + .075f * (1.f - exposed_tooth);
                    float mobile_share = sliding_film ? 1.f : unit(1.f - gap / film_head);
                    float q = std::min(skin_left - qs, coating * mobile_share / (1.f + 4.f * surface_depth));
                    move.side=q;
                    qs+=q;
                }
                float qb = 0;
                if (sheet > 0) {
                    sheet *= .70f + .32f * exposed_tooth;
                    float shank = std::max(0.f, a.belly.amount - from_shank);
                    float surface_demand = sheet * skin_fraction * .48f;
                    if (split_wet_film)
                        surface_demand = std::max(surface_demand, sheet * .5f * covered_flank);
                    float surface = std::min(skin_left - qs, surface_demand);
                    if (sliding_film) surface *= a.end_share(width);
                    float film_tip=(sheet-surface)*(brush.feed.active() ? 1.f : .58f+.37f*tip_fill);
                    if (!oil_clock) film_tip=std::min(tip_left-qt,film_tip);
                    if (!brush.feed.active())
                        qb=oil_clock ? sheet-surface-film_tip : std::min(shank,sheet-surface-film_tip);
                    move.peel_skin=surface;
                    move.peel_tip=film_tip;
                    move.peel_belly=qb;
                    qs+=surface;
                    qt+=film_tip;
                }
                if (pressed_belly > 0) {
                    if (receiver_head > 0.f) {
                        // The mobile coating and the other paint delivered on this tip already
                        // occupy some of the wet footprint. Refused oil stays in its own hair.
                        const float offer = pressed_belly;
                        const float available = std::max(0.f, (receiver_head - mobile_depth(c, t)) * cell_area - (qs + qt + qb));
                        pressed_belly = std::min(pressed_belly, available);
                        if (!after_first_contact) {
                            refused_oil += offer - pressed_belly;
                            wet_point_receivers.push_back({ix, iy, 0, 0, exposed_tooth, 0, 0, 0});
                        }
                    }
                    move.pressed=oil_clock && !after_first_contact ? pressed_belly :
                        std::min(std::max(0.f,a.belly.amount-(from_shank+qb)),pressed_belly);
                    qb+=move.pressed;
                }
                sample_coat(move,c,std::max(0.f,pickup_capacity-skin_left+qs-picked),pickup_shape);
                if (oil_clock && !after_first_contact) {
                    if (move.take<=0 && qt+qs+qb<=0) return;
                    requested_oil.tip+=move.tip;
                    requested_oil.lift+=move.peel_tip;
                    requested_oil.skin+=qs;
                    requested_oil.belly+=qb;
                    requested_oil.pickup+=move.take;
                    exchanges.push_back(move);
                } else transfer(move,{1,1,1,1,1});
        };
        for (int iy = y0; iy <= y1; ++iy)
            for (int ix = x0; ix <= x1; ++ix) {
                float rx = (ix + .5f) * pitch - x, ry = (iy + .5f) * pitch - y;
                float dx = (tip_axis_x * rx + tip_axis_y * ry) / tip_along;
                float dy = (tip_axis_x * ry - tip_axis_y * rx) / tip_across;
                float shape = (integrate ? tip_area.mean<false>(rx, ry, pitch)
                                         : std::max(0.f, 1.f - dx * dx - dy * dy)) * norm;
                Cell &c = canvas[size_t(iy) * w + ix];
                float pickup_shape = 0;
                if (c.exposed.amount > 0 || c.pass.amount > 0 || (pickup_undercoat && c.buried.amount > 0)) {
                    pickup_shape = stripe == 0 && !separate_pickup && !tint_contact ? shape : pickup_norm *
                        (integrate ? pickup_area.mean<false>(rx, ry, pitch)
                                   : std::max(0.f, 1.f - (rx * rx + ry * ry) / (pickup_radius * pickup_radius)));
                }
                float sheet = 0;
                if (sheet_flux > 0 && integrate) {
                    sheet = sheet_flux * sheet_norm * sheet_area.mean<true>(rx, ry, pitch) * cell_area;
                } else if (sheet_flux > 0) {
                    float along = (ux * rx + uy * ry) / sheet_x;
                    float across = (ux * ry - uy * rx) / sheet_y;
                    float rim = std::max(0.f, 1.f - along * along - across * across);
                    sheet = sheet_flux * sheet_norm * rim * rim * cell_area;
                }
                float coating = 0;
                if (flank_flux > 0 && integrate) {
                    coating = flank_flux * flank_norm * flank_area.mean<true>(rx, ry, pitch) * cell_area;
                } else if (flank_flux > 0) {
                    float along = (ux * rx + uy * ry) / flank_length;
                    float across = (ux * ry - uy * rx) / flank_width;
                    float rim = std::max(0.f, 1.f - along * along - across * across);
                    coating = flank_flux * flank_norm * rim * rim * cell_area;
                }
                if (shape <= 0 && pickup_shape <= 0 && sheet <= 0 && coating <= 0)
                    continue;
                if (!contact_ground.limits.empty()) {
                    // Paint depth is a volume per whole paint cell. Only the bare
                    // support and the pressure law vary inside that inventory.
                    double zero = -a.nominal_approach*full_indent_um - paint_unit_um*RidgeFlow::height(c);
                    if (shape > 0)
                        shape *= contact_ground.elliptical<false>(ix,iy,x,y,zero,
                                                                  a.tip_overlap*full_indent_um,tip_area);
                    if (pickup_shape > 0)
                        pickup_shape *= contact_ground.elliptical<false>(ix,iy,x,y,zero,
                                                                        a.tip_overlap*full_indent_um,pickup_area);
                    if (coating > 0) {
                        double depth = outside*paint_unit_um/(pi*flank_length*flank_width);
                        coating *= contact_ground.elliptical<true>(ix,iy,x,y,zero-depth,depth,flank_area);
                    }
                    if (sheet > 0) {
                        double depth = (a.tip.amount + a.skin.amount + (brush.feed.active() ? 0.f : a.belly.amount))
                                       * paint_unit_um / (pi * sheet_x * sheet_y);
                        sheet *= contact_ground.elliptical<true>(ix,iy,x,y,zero-depth,depth,sheet_area);
                    }
                    if (shape == 0 && pickup_shape == 0 && sheet == 0 && coating == 0)
                        continue;
                } else if (full_indent_um > 0) {
                    // Solid contact and contact with an existing liquid layer can both
                    // exchange paint. Shield neighboring low cells from a hair resting on a crest.
                    double local = a.nominal_approach + free_surface_um(c) / full_indent_um;
                    float support = a.tip_overlap > 0 ? unit(float(local / a.tip_overlap)) : 0.f;
                    shape *= support;
                    pickup_shape *= support;
                    // The coating has a finite normal reach. Its supply and footprint
                    // bound the average thickness it can carry across an open gap.
                    if (local < 0) {
                        double gap_um = -local * full_indent_um;
                        double coat_um = outside * paint_unit_um / (pi * flank_length * flank_width);
                        double sheet_um = (a.tip.amount + a.skin.amount + (brush.feed.active() ? 0.f : a.belly.amount)) * paint_unit_um /
                                          (pi * sheet_x * sheet_y);
                        coating *= coat_um > 0 ? unit(float(1.-gap_um/coat_um)) : 0.f;
                        sheet *= sheet_um > 0 ? unit(float(1.-gap_um/sheet_um)) : 0.f;
                    }
                    if (shape == 0 && pickup_shape == 0 && sheet == 0 && coating == 0)
                        continue;
                }
                expose(c, t, distance, width);
                float exposed_tooth = surface_tooth(c);
                const float tip_tooth = tip_relief_span > 0 ? local_tip_tooth(c, brush.head) : exposed_tooth;
                float tooth_range = .21f - .09f * dry;
                float contact_grain = ease(.5f + (tip_tooth - threshold) / tooth_range);
                contact_grain = blend(contact_grain, .16f + .63f * tip_tooth, skim);
                // A wet bed can support the hair over a valley in the bare ground.
                // Both previous wet strata support the brush. reachable() below limits
                // which pigment it can actually draw through the current coat.
                float wet_face = c.exposed.amount + (pickup_undercoat ? c.buried.amount : 0.f);
                contact_grain = blend(contact_grain, 1.f, ease(wet_face / .45f) * (1.f - skim));
                // The wet outside touches between yarn crowns before the solid tip.
                // The measured surface overlap and the finite dose still bound the transfer.
                if (coated_contact)
                    contact_grain = blend(contact_grain, 1.f, covered_flank * (1.f - skim));
                float demand = wanted * shape * contact_grain * (1.f - .97f * peel) * cell_area;
                if (skim > 0) {
                    // At light pressure the accessible fiber crowns fill first. Material
                    // refused at a coated crown stays on the hair for the next contact.
                    float crown_capacity = .056f + .070f * tip_tooth;
                    float free = unit((crown_capacity - c.rubbed) / (.37f * crown_capacity));
                    demand *= blend(1.f, free, crown_contact);
                }
                float side = a.rim_side * (rx * ferrule_x + ry * ferrule_y) / rim_span;
                float rim = ease(.5f + (side + 2.f * rim_fraction - 1.f) / rim_softness);
                float coat_share = blend(skin_fraction, rim, wet_coat);
                if (split_wet_film)
                    coat_share += (1.f-coat_share) * .5f * covered_flank;
                float release_tooth = relative_release ? tip_tooth : exposed_tooth;
                TipReceiver site{ix,iy,demand,coat_share,release_tooth,pickup_shape,coating,sheet,
                                 pressed_belly * shape * contact_grain * cell_area,
                                 swept_skin * shape * contact_grain * cell_area};
                if (receiver_focus > 0) {
                    if (demand > 0) {
                        if (fill_focus>0) {
                            site.height_um=-receiving_height(ix,iy);
                        } else {
                            // Average the receiving bed along the tip's swept direction.
                            // The instantaneous footprint still sets where it can print.
                            const float px=(ix+.5f)*pitch, py=(iy+.5f)*pitch;
                            const float span=.5f*tip_along;
                            site.height_um=.25*firm_surface_um(c,t);
                            for (int pole : {-2,-1,1,2})
                                site.height_um+=.1875*interfaces_at(px+pole*ux*span,py+pole*uy*span,t).first;
                        }
                        highest=std::max(highest,site.height_um);
                        requested+=demand;
                    }
                    tip_receivers.push_back(site);
                } else {
                    exchange_at(site);
                }
            }
        if (receiver_focus > 0) {
            const double relief_scale=fill_focus>0 ? 20. : 4.;
            double weighted=0.;
            for (auto &site : tip_receivers) {
                if (site.demand<=0) continue;
                site.height_um=std::exp((site.height_um-highest)/relief_scale);
                weighted+=site.demand*site.height_um;
            }
            // Preserve total requested paint. Store limits, pickup and other
            // delivery routes use the same exchange and accounting as ordinary contact.
            const double scale=weighted>0 ? requested/weighted : 1.;
            for (auto site : tip_receivers) {
                if (site.demand>0)
                    site.demand*=float((1.-receiver_focus)+receiver_focus*scale*site.height_um);
                exchange_at(site);
            }
        }
        // All cells touch the same hair at once. Divide each reservoir
        // across its footprint, then share the room the print has freed.
        if (!exchanges.empty()) {
            auto serve=[](double request,double stock,float &used) {
                const double amount=std::min(request,stock);
                used+=float(amount);
                return amount<request ? amount/request : 1.;
            };
            Amounts share;
            share.tip=serve(requested_oil.tip,tip_budget,from_tip);
            share.lift=serve(requested_oil.lift,std::max(0.f,a.tip.amount-from_tip),from_tip);
            // Without a wick, the belly can feed the lifting sheet
            // after the tip runs out.
            if (!brush.feed.active()) requested_oil.belly+=requested_oil.lift*(1.-share.lift);
            share.belly=serve(requested_oil.belly,a.belly.amount,from_shank);
            share.skin=serve(requested_oil.skin,a.skin.amount,from_skin);
            const double room=std::max(0.,double(pickup_capacity)-a.skin.amount+from_skin);
            share.pickup=requested_oil.pickup>room ? room/requested_oil.pickup : 1.;
            for (const auto &move:exchanges) transfer(move,share);
        }
        if (refused_oil > 0.f) {
            // Oil turned away by a high patch can spread to lower cells under this
            // same contacting hair. All remaining supply stays in its finite channel.
            float room = 0.f;
            for (auto &site : wet_point_receivers) {
                const Cell &cell = canvas[size_t(site.iy) * w + site.ix];
                site.pressed_belly = std::max(0.f, receiver_head - mobile_depth(cell, t)) * cell_area;
                room += site.pressed_belly;
            }
            if (room > 0.f) {
                after_first_contact = true;
                const float supply = std::min(std::max(0.f, a.belly.amount - from_shank), refused_oil);
                const float share = std::min(1.f, LinerOil::connected_film_share * supply / room);
                for (auto site : wet_point_receivers) {
                    site.pressed_belly *= share;
                    if (site.pressed_belly > 0.f) exchange_at(site);
                }
            }
        }
        moving_film.record(moving_deposit,current_pose_ms,a.center_clearance_um);
        float laid = from_tip + from_skin + from_shank;
        a.tip.remove(from_tip);
        a.skin.remove(from_skin);
        a.belly.remove(from_shank);
        a.skin.add(picked, uptake.color);
        float seep =
            std::min({a.skin.amount, std::max(0.f, cap - a.tip.amount), .025f * travel * skin_fill});
        a.tip.add(seep, a.skin.color);
        a.skin.remove(seep);
        if (!brush.feed.active()) {
            float refill = std::min({a.belly.amount, std::max(0.f, cap - a.tip.amount),
                                     a.wick * travel * (.25f + 1.55f * belly_fill)});
            a.tip.add(refill, a.belly.color);
            a.belly.remove(refill);
        }
        paper_paint += double(laid) - picked;
        transferred_out += laid;
        transferred_in += picked;
    }
    const Cell &cell_at(float x, float y) const {
        int ix = std::clamp(int(x * pixels_per_unit), 0, w - 1);
        int iy = std::clamp(int(y * pixels_per_unit), 0, h - 1);
        return canvas[size_t(iy) * w + ix];
    }
    float bed_at(float x, float y) const {
        return cell_at(x, y).bed;
    }
    float mobile_depth(const Cell &c, float t) const {
        if (oil_clock) return float(oil_available(c,t));
        if (full_rework_depth>0 || c.buried.amount>0)
            return float(RidgeFlow::available(c.buried,RidgeFlow::undercoat(c),c.buried_at,t,open_seconds)+
                         RidgeFlow::available(c.exposed,RidgeFlow::lower(c),c.exposed_at,t,open_seconds)+
                         RidgeFlow::available(c.pass,RidgeFlow::upper(c),c.pass_at,t,open_seconds));
        if (ridge.enabled())
            return float(RidgeFlow::mobile(RidgeFlow::upper(c), c.pass_at, t, open_seconds) +
                         RidgeFlow::mobile(RidgeFlow::lower(c), c.exposed_at, t, open_seconds));
        return c.pass.amount * optics.exp_minus(std::max(0.f, t - c.pass_at) / open_seconds) +
               c.exposed.amount * optics.exp_minus(std::max(0.f, t - c.exposed_at) / open_seconds);
    }
    double free_surface_um(const Cell &c) const {
        return c.ground_um + paint_unit_um * RidgeFlow::height(c);
    }
    float surface_tooth(const Cell &c) const {
        return full_indent_um > 0 ? unit(float(.5 + free_surface_um(c) / full_indent_um)) : c.tooth;
    }
    int tip_relief_span = 0;
    float local_tip_tooth(const Cell &c, BrushHead head) const {
        size_t i = size_t(&c - canvas.data());
        int x = int(i % w), y = int(i / w);
        int dx = std::min({tip_relief_span, x, w - 1 - x});
        size_t dy = size_t(std::min({tip_relief_span, y, h - 1 - y})) * w;
        const auto prior_paint = [this](const Cell &site) {
            return paint_unit_um * (double(site.bound) + RidgeFlow::lower(site) + RidgeFlow::undercoat(site));
        };
        // The round should feel the bed it is painting on. Counting the current
        // deposit here makes each hair exaggerate the previous hair's ridges.
        const auto bed = [&](const Cell &site) {
            return metered(head)
                ? site.ground_um + prior_paint(site) : free_surface_um(site);
        };
        double neighbors = bed(canvas[i - dx]) + bed(canvas[i + dx]) +
                           bed(canvas[i - dy]) + bed(canvas[i + dy]);
        double relief = (bed(c) - neighbors * .25) / 180.;
        double existing = prior_paint(c);
        double coat = existing / (20. + existing);
        return unit(float(.5 + relief + .16 * coat));
    }
    double firm_surface_um(const Cell &c, float t) const {
        return c.ground_um + paint_unit_um * std::max(0., RidgeFlow::height(c) - mobile_depth(c, t));
    }
    // Bilinear sample of the two interfaces at the predicted, laterally deflected tip.
    std::pair<double, double> interfaces_at(float x, float y, float t) const {
        float u = std::clamp(x * pixels_per_unit - .5f, 0.f, float(w - 1));
        float v = std::clamp(y * pixels_per_unit - .5f, 0.f, float(h - 1));
        int ix = int(u), iy = int(v);
        double firm = 0, surface = 0, ground = 0;
        for (int j = 0; j < 2; ++j)
            for (int i = 0; i < 2; ++i) {
                double weight = (i ? u - ix : 1 - (u - ix)) * (j ? v - iy : 1 - (v - iy));
                const Cell &c = canvas[size_t(std::min(iy + j, h - 1)) * w + std::min(ix + i, w - 1)];
                firm += weight * firm_surface_um(c, t);
                surface += weight * free_surface_um(c);
                if (!contact_ground.samples.empty())
                    ground += weight*c.ground_um;
            }
        if (!contact_ground.samples.empty()) {
            double correction = contact_ground.height_at(x,y)-ground;
            return {firm+correction,surface+correction};
        }
        return {firm, surface};
    }
    void stretch_foot(Hair &a, const Brush &brush, float peel, float strain, float normal, float dt, float slide,
                      float advance, float ux, float uy, float forward, float swept_fraction, float t) {
        WetFoot &foot = a.foot;
        float wet = peel * ease((strain - .10f) / .24f);
        if (wet <= 0 && !foot.attached)
            return;
        bool first = !foot.attached;
        if (first) {
            foot.attached = true;
            foot.x = a.x;
            foot.y = a.y;
        }
        // The wetted flank charges over a finite time. An arbitrarily long
        // hold cannot deliver more than this neck can contain and the hair owns.
        float stock = (brush.feed.active() ? 0.f : a.belly.amount) + a.tip.amount + a.skin.amount;
        float tuft_depth = std::sqrt(1.f - .92f * a.u * a.u);
        float capacity = a.radius * std::clamp(.36f * brush.width, 1.f, 28.f) * wet * tuft_depth *
                         swept_fraction * swept_fraction;
        // A fixed site charges while it is covered and loses its connection
        // as the hairs slide on. Integrate both rates over this step. A fast
        // flick visits many sites but has little residence time at any one.
        float fill = dt / .062f;
        float sweep = slide / std::max(2.f, .24f * brush.width);
        float rate = fill + sweep;
        float residence = rate > 0 ? fill / rate : 0;
        float response = -std::expm1(-rate);
        float equilibrium = std::min(capacity, stock + foot.delivered) * residence;
        foot.capacity = std::max(foot.delivered, blend(foot.capacity, equilibrium, response));
        float neck = ease((.40f + .20f * a.reach - normal) / .29f);
        if (first || (advance > .0001f && neck < .96f)) {
            // A new contact pins more strongly at the advancing edge. A foot
            // slipping backwards on a lubricating layer can take more oil away.
            float lead = std::max(2.f, .075f * brush.width);
            int ix = std::clamp(int((a.x + ux * lead) * pixels_per_unit), 0, w - 1),
                iy = std::clamp(int((a.y + uy * lead) * pixels_per_unit), 0, h - 1);
            float oil = mobile_depth(canvas[size_t(iy) * w + ix], t);
            float clean = 1.f / (1.f + 8.f * oil);
            float advancing = ease((forward + .12f) / .96f);
            float adhesion = .09f + .91f * clean * (.12f + .88f * advancing);
            const Cell &anchor = cell_at(a.x, a.y);
            float pinning_tooth = relative_release ? local_tip_tooth(anchor, brush.head) : unit(anchor.bed);
            float share = adhesion * (.44f + .11f * a.skin_share + .10f * pinning_tooth);
            foot.share = first ? share : blend(foot.share, share, response * (1.f - neck));
        }
        float dx = a.x - foot.x, dy = a.y - foot.y;
        float length = std::hypot(dx, dy);
        // The contact line sticks, then slides once its surface footprint
        // can no longer span the displacement of the hair.
        float lag = a.radius * (1.2f + 1.9f * foot.share) * neck;
        float follow = length > lag ? 1.f - lag / length : 0.f;
        foot.x += dx * follow;
        foot.y += dy * follow;
        foot.release(neck);
    }
    void print_foot(Brush &brush, size_t i, float distance, float t) {
        Hair &hair = brush.hairs[i];
        WetFoot &foot = hair.foot;
        if (foot.demand <= .00001f)
            return;
        // Surface tension couples nearby wet feet. Average their actual
        // support positions within the span a connected neck can sustain.
        float reach = 2.5f + .13f * std::min(brush.width, 100.f);
        float x = foot.x, y = foot.y, sum = 1;
        float sum_x = 0, sum_y = 0, supply = 0;
        constexpr size_t neighbors = 16;
        float links[2 * neighbors + 1]{};
        size_t begin = i > neighbors ? i - neighbors : 0,
               end = std::min(i + neighbors + 1, brush.hairs.size());
        for (size_t j = begin; j < end; ++j) {
            const Hair &other_hair = brush.hairs[j];
            const WetFoot &other = other_hair.foot;
            if (!other.attached || other.capacity <= .0001f)
                continue;
            float dx = other.x - x, dy = other.y - y;
            float weight = std::max(0.f, 1.f - (dx * dx + dy * dy) / (reach * reach));
            links[j - begin] = weight;
            supply += weight * other_hair.edge_supply(brush.feed.active());
            sum_x += weight * dx;
            sum_y += weight * dy;
            sum += weight;
        }
        x += sum_x / sum;
        y += sum_y / sum;
        // Overlapping drops spread a short distance on the support. Large
        // connected feet have a wider base. A clipped drop remains on the brush.
        float base = std::sqrt(foot.capacity);
        float radius = hair.radius + 1.42f * base;
        double anchor_um = full_indent_um > 0 ? interfaces_at(x, y, t).second : 0;
        double foot_depth_um = foot.capacity * paint_unit_um / (pi * radius * radius);
        EllipticFootprint foot_area;
        const bool integrate = integrate_footprint || brush.width < Brush::standard_min_width;
        if (integrate || !contact_ground.limits.empty())
            foot_area = EllipticFootprint::oriented(radius, radius, 1, 0);
        int min_x = int(std::floor((x - radius) * pixels_per_unit));
        int max_x = int(std::ceil((x + radius) * pixels_per_unit));
        int min_y = int(std::floor((y - radius) * pixels_per_unit));
        int max_y = int(std::ceil((y + radius) * pixels_per_unit));
        film_pixels.clear();
        float total = 0, accepted = 0;
        for (int iy = min_y; iy <= max_y; ++iy)
            for (int ix = min_x; ix <= max_x; ++ix) {
                float dx = (ix + .5f) * pitch - x, dy = (iy + .5f) * pitch - y;
                float weight = integrate ? foot_area.mean<false>(dx, dy, pitch)
                                         : std::max(0.f, 1.f - (dx * dx + dy * dy) / (radius * radius));
                if (weight <= 0)
                    continue;
                total += weight;
                if (ix < 0 || ix >= w || iy < 0 || iy >= h)
                    continue;
                size_t idx = size_t(iy) * w + ix;
                const Cell &c = canvas[idx];
                if (!contact_ground.limits.empty() && foot_depth_um > 0) {
                    double zero = anchor_um-foot_depth_um-paint_unit_um*RidgeFlow::height(c);
                    weight *= contact_ground.elliptical<false>(ix,iy,x,y,zero,foot_depth_um,foot_area);
                } else if (full_indent_um > 0 && foot_depth_um > 0)
                    weight *= unit(float(1. - (anchor_um - free_surface_um(c)) / foot_depth_um));
                // A ridge that has filled to the neck's head accepts less
                // oil. Neighboring, lower parts of the same foot can still fill.
                float accessible = relative_release ? local_tip_tooth(c, brush.head) : surface_tooth(c);
                float head = .43f + .085f * base + .14f * accessible;
                float room = unit(1.f - mobile_depth(c, t) / head);
                weight *= (.84f + .16f * accessible) * room;
                if (weight <= 0)
                    continue;
                accepted += weight;
                film_pixels.push_back({idx, weight});
            }
        if (accepted <= 0 || supply <= .0000001f)
            return;
        // The shared neck draws more from wetter neighbors. Mix finite
        // withdrawals before depositing them across this connected footprint.
        Paint oil;
        float flux = foot.demand * accepted / (total * supply);
        for (size_t j = begin; j < end; ++j)
            if (links[j - begin] > 0)
                brush.hairs[j].wick_to_foot(oil, flux * links[j - begin], brush.feed.active());
        deposit_foot(hair, oil, accepted, film_pixels.data(), film_pixels.data()+film_pixels.size(),
                     brush.width, distance, t, foot.breaking);
        foot.delivered += oil.amount;
    }
    void deposit_foot(const Hair &hair, const Paint &oil, float accepted,
                      const FilmPixel *begin, const FilmPixel *end, float width, float distance, float t, bool breaking) {
        if (oil.amount <= 0)
            return;
        for (auto tap = begin; tap != end; ++tap) {
            const FilmPixel &pixel = *tap;
            if (pixel.weight <= 0) continue;
            Cell &c = canvas[pixel.index];
            expose(c, t, distance, width);
            float q = oil.amount * (pixel.weight / accepted) / cell_area;
            if (trace)
                trace->record(TransferKind::foot, int(pixel.index % w), int(pixel.index / w), hair.ordinal, hair.ordinal, -1,
                              double(q) * cell_area, double(q) * cell_area * oil.color.tracer);
            c.pass.add(q, oil.color);
            if (ridge.enabled())
                ridge.mark(int(pixel.index % w), int(pixel.index / w));
            deposited_tracer += double(q) * cell_area * oil.color.tracer;
            date_deposit(c, q, t);
            c.rubbed *= optics.exp_minus(6.f * q);
        }
        pinned_foot.record(oil.amount,current_pose_ms,hair.center_clearance_um,breaking);
        edge_bead += oil.amount;
        transferred_out += oil.amount;
        paper_paint += oil.amount;
    }
    // Split the small bead at a retreating tip over the ground it actually wetted.
    // A rounded tip's projected contact area falls roughly linearly with indentation.
    // The substrate keeps half of a fully released bridge; successive partial openings
    // compose because the remaining inventory is proportional to 1 + contact area.
    struct Opening {
        Hair *hair;
        float x, y, from_area, to_area;
    };
    float coat_at_end(const Opening &opening, float width) const {
        const Hair &hair = *opening.hair;
        return sliding_film ? hair.skin.amount * hair.end_share(width,opening.from_area) : hair.skin.amount;
    }
    float prepare_receding_bead(const Opening &opening, float width, float t, float dt, float handle_slide) {
        Hair &hair = *opening.hair;
        const float available = hair.tip.amount + coat_at_end(opening,width);
        if (available <= 0) return 0;
        const float radius = hair.radius;
        // One hemisphere bounds the liquid on each side of a fully wetted neck.
        const float cap = float((2.*pi/3.) * radius*radius*radius * release_unit_um/paint_unit_um);
        float dx = hair.down ? hair.x-opening.x : 0.f, dy = hair.down ? hair.y-opening.y : 0.f;
        // A patch under a fast flick spends less time in reach of the coat.
        // Compare its residence time over one tip diameter with the time the
        // working film takes to wet that diameter. In a vertical lift it is full.
        float slide = hair.down ? std::hypot(dx,dy) : handle_slide;
        float wetted = slide>0 ? -std::expm1(-hair.wetting_distance(dt,width)/slide) : 1.f;
        const float dose = wetted * (opening.from_area-opening.to_area) *
                           std::min(cap, available/(1.f+opening.from_area));
        float x = opening.x+.5f*dx, y = opening.y+.5f*dy;
        auto patch = EllipticFootprint::oriented(radius,radius,1,0,.5f*dx,.5f*dy);
        float ex=radius+.5f*std::abs(dx), ey=radius+.5f*std::abs(dy);
        int x0=int(std::floor((x-ex)*pixels_per_unit)), x1=int(std::ceil((x+ex)*pixels_per_unit));
        int y0=int(std::floor((y-ey)*pixels_per_unit)), y1=int(std::ceil((y+ey)*pixels_per_unit));
        float total=0;
        film_pixels.clear();
        for (int iy=y0; iy<y1; ++iy) for (int ix=x0; ix<x1; ++ix) {
            float weight=patch.mean<false>((ix+.5f)*pitch-x,(iy+.5f)*pitch-y,pitch);
            total+=weight;
            if (weight<=0 || ix<0 || ix>=w || iy<0 || iy>=h) continue;
            film_pixels.push_back({size_t(iy)*w+ix, weight});
        }
        // The tip has already printed its first film. A bridge can split onto
        // that wetted area only. The receiving half is bounded by the mobile
        // oil already attached there; a fast dry skip cannot grow a full bead.
        float accepted=0;
        for (FilmPixel &pixel : film_pixels) {
            pixel.weight = std::min(dose*pixel.weight/total, cell_area*mobile_depth(canvas[pixel.index],t));
            accepted += pixel.weight;
        }
        return accepted;
    }
    void deposit_receding_bead(const Opening &opening, float accepted, const FilmPixel *begin, const FilmPixel *end,
                               float width, float distance, float t) {
        Hair &hair = *opening.hair;
        const float skin = coat_at_end(opening,width);
        const float available = hair.tip.amount + skin;
        float fraction = std::min(1.f, accepted/available);
        Paint oil;
        oil.add(hair.skin.remove(skin*fraction),hair.skin.color);
        oil.add(hair.tip.remove(hair.tip.amount*fraction),hair.tip.color);
        deposit_foot(hair,oil,accepted,begin,end,width,distance,t,!hair.down);
    }
    // Keep scratch capacity across contact steps, without retaining pointers into the tuft.
    struct PendingBead { size_t opening, end; };
    std::vector<PendingBead> pending_beads;
    std::vector<FilmPixel> bead_taps;
    void split_receding_beads(const std::vector<Opening> &openings, float width, float distance, float t,
                             float dt, float handle_slide) {
        if (openings.empty()) return;
        pending_beads.clear();
        auto &taps = bead_taps;
        taps.clear();
        std::unordered_map<size_t, double> demand;
        for (size_t i = 0; i < openings.size(); ++i) {
            const Opening &opening = openings[i];
            float accepted = prepare_receding_bead(opening, width, t, dt, handle_slide);
            if (accepted <= 0) continue;
            if (!share_receiving_film) { // Saved studies with independent tip release.
                deposit_receding_bead(opening, accepted, film_pixels.data(), film_pixels.data()+film_pixels.size(),
                                      width, distance, t);
                continue;
            }
            for (FilmPixel tap : film_pixels) {
                if (tap.weight <= 0) continue;
                demand[tap.index] += tap.weight;
                taps.push_back(tap);
            }
            pending_beads.push_back({i, taps.size()});
        }
        // All opening tips see the same receiving film. Allocate it before any
        // bridge deposits fresh paint that a neighboring tip could count again.
        for (FilmPixel &tap : taps) {
            double requested = demand.at(tap.index);
            float wet_volume = cell_area * mobile_depth(canvas[tap.index], t);
            if (requested > wet_volume) tap.weight *= wet_volume / requested;
        }
        size_t begin = 0;
        for (const PendingBead &bead : pending_beads) {
            float accepted = 0;
            for (size_t i = begin; i < bead.end; ++i) accepted += taps[i].weight;
            if (accepted > 0)
                deposit_receding_bead(openings[bead.opening], accepted, taps.data()+begin, taps.data()+bead.end,
                                      width, distance, t);
            begin = bead.end;
        }
    }
    void print_between(Hair &a, Hair &b, float side, const Brush &brush, float pressure, float distance, float t,
                       float dt) {
        float wet = std::min(a.peel_contact, b.peel_contact);
        if (wet <= 0)
            return;
        float ax = .5f * (a.sweep_from_x + a.x), ay = .5f * (a.sweep_from_y + a.y);
        float bx = .5f * (b.sweep_from_x + b.x), by = .5f * (b.sweep_from_y + b.y);
        float ex = bx - ax, ey = by - ay, span = std::hypot(ex, ey);
        float limit = (a.radius + b.radius) * (2.95f + 2.1f * wet);
        float bridge = ease((limit - span) / std::max(.4f, .55f * limit));
        // Project the swept strip onto the support. Two hairs sliding directly
        // one behind the other sweep no area between them. A stretched bridge
        // thins as its separation approaches rupture.
        float dx = .5f * (a.x - a.sweep_from_x + b.x - b.sweep_from_x);
        float dy = .5f * (a.y - a.sweep_from_y + b.y - b.sweep_from_y);
        float area = std::max(0.f, side * (ey * dx - ex * dy));
        float slide = std::hypot(dx, dy);
        float bridge_fill = std::min(1.f, dt * brush.width * (5.f + 3.f * (a.wick + b.wick)) / std::max(.0001f, slide));
        float volume = .27f * area * wet * bridge * ease(pressure / .26f) * bridge_fill;
        if (volume <= .00001f)
            return;
        int count = std::max(1, int(std::ceil(span / .78f)));
        film_pixels.clear();
        float total = 0;
        for (int j = 0; j < count; ++j) {
            float u = (j + .5f) / count;
            float x = blend(ax, bx, u), y = blend(ay, by, u);
            int ix = int(std::floor((x - 1.f) * pixels_per_unit - .5f)) + 1;
            int iy = int(std::floor((y - 1.f) * pixels_per_unit - .5f)) + 1;
            int end_x = ix + 2 * pixels_per_unit, end_y = iy + 2 * pixels_per_unit;
            if (integrate_footprint) {
                ix = int(std::floor((x - 1.f) * pixels_per_unit));
                iy = int(std::floor((y - 1.f) * pixels_per_unit));
                end_x = int(std::ceil((x + 1.f) * pixels_per_unit));
                end_y = int(std::ceil((y + 1.f) * pixels_per_unit));
            }
            for (int row = iy; row < end_y; ++row) {
                for (int col = ix; col < end_x; ++col) {
                    if (row < 0 || row >= h || col < 0 || col >= w)
                        continue;
                    float rx = x - (col + .5f) * pitch, ry = y - (row + .5f) * pitch;
                    float weight = integrate_footprint ? tent_mean(rx, pitch)*tent_mean(ry, pitch)
                                                       : (1.f - std::abs(rx))*(1.f - std::abs(ry));
                    if (weight <= 0)
                        continue;
                    Cell &c = canvas[size_t(row) * w + col];
                    if (!contact_ground.limits.empty()) {
                        double depth = volume*paint_unit_um/area;
                        double zero = -blend(a.nominal_approach,b.nominal_approach,u)*full_indent_um -
                                      paint_unit_um*RidgeFlow::height(c)-depth;
                        weight *= contact_ground.acceptance(col,row,x,y,zero,depth,
                            [](double dx,double dy,double sx,double sy) { return tent_mean(dx,sx)*tent_mean(dy,sy); });
                        if (weight <= 0)
                            continue;
                    } else if (full_indent_um > 0) {
                        double gap = -blend(a.nominal_approach, b.nominal_approach, u) * full_indent_um -
                                     free_surface_um(c);
                        double film_um = volume * paint_unit_um / area;
                        weight *= unit(float(1.-gap/film_um));
                        if (weight <= 0)
                            continue;
                    }
                    expose(c, t, distance, brush.width);
                    // A lower patch can accept more of the hanging sheet.
                    float room = unit(1.f - c.pass.amount / .18f);
                    float accessible = relative_release ? local_tip_tooth(c, brush.head) : surface_tooth(c);
                    float q = volume / count * weight * (.84f + .18f * accessible) * room * cell_area;
                    if (q > 0) {
                        film_pixels.push_back({size_t(row) * w + col, q});
                        total += q;
                    }
                }
            }
        }
        if (total <= .00001f)
            return;
        Paint pool;
        a.draw_bridge(pool, total * .5f, brush.feed.active());
        b.draw_bridge(pool, total * .5f, brush.feed.active());
        float delivered = pool.amount;
        for (FilmPixel tap : film_pixels) {
            float q = delivered * (tap.weight / total) / cell_area;
            if (trace)
                trace->record(TransferKind::between_hairs, int(tap.index % w), int(tap.index / w),
                              a.ordinal, b.ordinal, -1, double(q) * cell_area, double(q) * cell_area * pool.color.tracer);
            Cell &c = canvas[tap.index];
            c.pass.add(q, pool.color);
            if (ridge.enabled())
                ridge.mark(int(tap.index % w), int(tap.index / w));
            deposited_tracer += double(q) * cell_area * pool.color.tracer;
            c.pass_film += q;
            date_deposit(c, q, t);
            c.rubbed *= optics.exp_minus(6.f * q);
        }
        transferred_out += delivered;
        paper_paint += delivered;
        lift_film += delivered;
        interhair_print += delivered;
    }
    void wet_bundles(Brush &b, const Pose &p, float cs, float sn, float splay, float advance,
                     float side_velocity, float unloading, float airborne_seconds, float dt) {
        auto &hairs = b.hairs;
        const float root_scale = b.width * .5f * splay;
        // An unloaded tuft in flight relaxes in elapsed time. The nominal
        // 12.5 ms contact tick supplies the old per-tick relaxation scale.
        const float relax = airborne_seconds >= 0
            ? -std::expm1(-airborne_seconds * (.32f / (.0125f * 5.5f)))
            : 1.f - std::exp(-std::max(.32f, advance) / 5.5f);
        const float free_relax = resolved_bundles ? tuft_relaxation(dt) : 0.f;
        const float free_coat = resolved_bundles ? coat_relaxation(dt) : 0.f;
        float exterior = 0, capacity = 0;
        for (size_t i = 0; i < hairs.size(); ++i) {
            Hair &a = hairs[i];
            a.lateral_in.amount = 0;
            a.lateral_out = 0;
            float tip = unit(a.tip.amount / a.tip_capacity);
            a.outer = std::sqrt(unit((a.skin.amount + .18f * a.pocket.amount) / a.skin_capacity));
            a.film = unit(.63f * std::sqrt(tip) + .74f * a.outer);
            exterior += a.skin.amount + a.pocket.amount;
            capacity += a.skin_capacity;
            if (i == 0)
                continue;
            Hair &left = hairs[i - 1];
            float liquid = std::sqrt(a.film * left.film);
            float tension = .034f * std::abs(a.deflection - left.deflection) +
                            unloading * (.16f + .23f * std::abs(a.flex - left.flex));
            // A formed meniscus survives a little farther than an unformed one can span.
            bool driven = !resolved_bundles || (p.pressure > 0 && (a.supported() || left.supported()));
            if (driven) a.bridged_left = liquid > a.bridge_threshold + tension - (a.bridged_left ? .105f : 0.f);
            if (a.bridged_left && p.pressure > 0 && driven && (a.skin.amount > 0 || left.skin.amount > 0)) {
                // Equalize neighboring external films through their shared meniscus.
                // All fluxes use the pre-step inventory. Each pair exchanges at most
                // a fraction of its two-reservoir equilibrium, even for stiff steps.
                float difference = a.skin.amount / a.skin_capacity - left.skin.amount / left.skin_capacity;
                float pair_capacity =
                    a.skin_capacity * left.skin_capacity / (a.skin_capacity + left.skin_capacity);
                float q = std::abs(difference) * pair_capacity * std::min(.35f, .078f * liquid * advance);
                Hair &source = difference > 0 ? a : left;
                Hair &sink = difference > 0 ? left : a;
                source.lateral_out += q;
                sink.lateral_in.add(q, source.skin.color);
            }
        }
        b.exterior_fill = exterior / capacity;
        for (size_t start = 0; start < hairs.size();) {
            size_t end = start;
            // The bending cost of pulling a wide fan into one point limits its span.
            float max_span = std::clamp(.11f * b.width, 2.f, 7.f);
            while (end + 1 < hairs.size() && hairs[end + 1].bridged_left &&
                   (hairs[end + 1].u - hairs[start].u) * root_scale < max_span)
                ++end;
            float weight = 0, center = 0, front = 0, film = 0, pickup = 0, flex = 0;
            float core_stock = 0, outer_stock = 0;
            bool group_supported = !resolved_bundles;
            for (size_t j = start; j <= end; ++j) {
                const Hair &a = hairs[j];
                float k = (.30f + a.film + 1.1f * a.outer) * a.radius / a.flex;
                center += k * a.u * root_scale;
                if (b.face_half_depth > 0)
                    front += k * a.v;
                film += k * a.film;
                pickup += k * a.outer;
                flex += k * a.flex;
                group_supported |= p.pressure>0 && a.supported();
                core_stock += a.tip.amount + a.belly.amount;
                outer_stock += a.skin.amount + a.pocket.amount;
                weight += k;
            }
            center /= weight;
            film /= weight;
            pickup /= weight;
            flex /= weight;
            float x = float(p.x) + center * cs, y = float(p.y) + center * sn;
            if (b.face_half_depth > 0) {
                float depth = (front / weight) * b.width * b.face_half_depth * splay;
                x -= sn * depth;
                y += cs * depth;
            }
            float grade = bed_at(x + 3.f * cs, y + 3.f * sn) - bed_at(x - 3.f * cs, y - 3.f * sn);
            float force = airborne_seconds >= 0 || !group_supported ? 0.f :
                unit(float(p.pressure) + float(p.lean) * center / std::max(1.f, root_scale) * .56f);
            float grip = force * film * (.27f + .95f * pickup);
            float drag = -std::clamp(grade * 32.f + 1.4f * side_velocity, -3.4f, 3.4f) * grip * flex;
            float close = force * film * (.15f + .46f * pickup);
            // The broad flank prints the exposed coat when it supplies both sides
            // of a contact. An internally charged tuft also feeds paint from its tips.
            float surface_share = (outer_stock + .0001f) / (outer_stock + core_stock + .0001f);
            for (size_t j = start; j <= end; ++j) {
                Hair &a = hairs[j];
                a.exterior_share = surface_share * surface_share;
                float edge = end > start ? a.u * root_scale - center : a.u;
                a.rim_side = edge >= 0 ? 1.f : -1.f;
                a.skin.remove(a.lateral_out);
                a.skin.add(a.lateral_in.amount, a.lateral_in.color);
                if (p.pressure > 0 && (!resolved_bundles || a.supported())) {
                    a.sheltered=end>start;
                    a.exchange_pocket(end > start, advance);
                } else if (resolved_bundles) {
                    a.relax_coat(a.skin,a.pocket,free_coat);
                }
                float response = group_supported ? relax : free_relax;
                a.compression = blend(a.compression, (center - a.u * root_scale) * close, response);
                a.deflection = blend(a.deflection, drag, response);
            }
            start = end + 1;
        }
    }
    bool thin_pressure_interval(float time) const {
        double exclusion=0.;
        for (const auto &tip : next_solids)
            exclusion=std::max(exclusion,tip.depth);
        if (exclusion<=0) return false;

        // Measure mobile film over each tip, in the geometry of the pressure
        // patch. One tall pixel should not disable refinement as the grid gets finer.
        auto has_thick_film=[&](const SqueezePatch::Tip &tip) {
            if (tip.r<=0 || tip.depth<=0) return false;
            int left=std::clamp(int(std::floor(tip.x-tip.r)),0,w);
            int right=std::clamp(int(std::ceil(tip.x+tip.r)),0,w);
            int top=std::clamp(int(std::floor(tip.y-tip.r)),0,h);
            int bottom=std::clamp(int(std::ceil(tip.y+tip.r)),0,h);
            double weight_sum=0.,wet_sum=0.,radius_squared=tip.r*tip.r;
            for (int y=top;y<bottom;++y) for (int x=left;x<right;++x) {
                double dx=x+.5-tip.x,dy=y+.5-tip.y;
                double weight=1.-(dx*dx+dy*dy)/radius_squared;
                if (weight<=0) continue;
                weight_sum+=weight;
                wet_sum+=weight*mobile_depth(canvas[size_t(y)*w+x],time);
            }
            return wet_sum>weight_sum*exclusion;
        };
        return std::none_of(previous_solids.begin(),previous_solids.end(),has_thick_film)
            && std::none_of(next_solids.begin(),next_solids.end(),has_thick_film);
    }
    template<class Sweeps,class Stamp>
    void advance_swept_pressure(const Sweeps &sweeps,Stamp stamp,float t,float distance,float width) {
        if (previous_solids.size()!=next_solids.size()) previous_solids.assign(next_solids.size(),{});
        double span=0;
        for (size_t i=0;i<next_solids.size();++i)
            span=std::max(span,SqueezePatch::change_span(previous_solids[i],next_solids[i],squeeze_depth));
        const int phases=std::max(1,int(std::ceil(span/swept_pressure_px)));
        auto project=[&](double fraction) {
            phase_solids.clear();
            for (size_t i=0;i<next_solids.size();++i) {
                auto tip=SqueezePatch::between(previous_solids[i],next_solids[i],fraction);
                if (tip.depth>0) phase_solids.push_back(tip);
            }
            squeeze(phase_solids,t,distance,width);
        };
        for (int j=0;j<phases;++j) {
            project(double(j+1)/phases);
            for (const auto &s:sweeps) {
                int begin=int(int64_t(s.hops)*j/phases)+1;
                int end=int(int64_t(s.hops)*(j+1)/phases);
                for (int i=begin;i<=end;++i) stamp(s,i);
            }
        }
        previous_solids.swap(next_solids);
    }
    // At the nominal hold cadence the tip relaxes through .32/1.55 of an
    // exponential time constant. A first-order follower at constant speed
    // lags by speed*tau. Cap that distance at the fully sliding deflection.
    static constexpr float tip_relax_seconds = .0125f*1.55f/.32f;
    void sample_light_charge(const Brush &brush, float pressure_factor) {
        light_contact_skims.resize(brush.hairs.size());
        // Freeze one reading per pose before any hair releases paint. Two
        // neighboring hairs share this local estimate, including at an edge.
        for (size_t i=0;i<brush.hairs.size();++i) {
            float stock=0.f, capacity=0.f;
            const size_t begin=i ? i-1 : i, end=std::min(i+2,brush.hairs.size());
            for (size_t j=begin;j<end;++j) {
                const Hair &a=brush.hairs[j];
                stock+=a.tip.amount+a.belly.amount+a.skin.amount+a.pocket.amount;
                capacity+=a.tip_capacity+a.belly_capacity;
            }
            light_contact_skims[i]=pressure_factor*ease((.22f-stock/capacity)/.15f);
        }
    }

    void blend_surface(const Brush &brush, const Pose &pose, float dx, float dy, float distance, float t) {
        const float swept = std::hypot(dx, dy);
        if (swept == 0 || pose.pressure <= 0) return;
        const BrushBlend &blend = brush.blend;
        const bool fractional = blend.transfer_rate > 0.f;
        const float ux = dx / swept, uy = dy / swept;
        const double forward_shift = fractional ? double(blend.travel_gain) * pose.pressure * brush.width / swept : 0.;
        const float span = .5f * brush.width * blend.span;
        const float length = .5f * brush.width * blend.length;
        const float px = float(pose.x) + ux * length * blend.leading_bias;
        const float py = float(pose.y) + uy * length * blend.leading_bias;
        const float reach = std::hypot(span, length);
        const int left = std::max(0, int(std::floor((px - reach) / pitch)));
        const int right = std::min(w - 1, int(std::ceil((px + reach) / pitch)));
        const int top = std::max(0, int(std::floor((py - reach) / pitch)));
        const int bottom = std::min(h - 1, int(std::ceil((py + reach) / pitch)));
        struct Transfer {
            double col, row;
            RidgeFlow::Mixture fresh, older;
        };
        std::vector<Transfer> transfers;
        // Remove from the entire contact before receiving. A new neighbor must
        // never move twice in one step, and a set layer stays on the canvas.
        for (int y = top; y <= bottom; ++y) {
            for (int x = left; x <= right; ++x) {
                Cell &cell = canvas[size_t(y) * w + x];
                if (RidgeFlow::height(cell) <= 0) continue;
                const float rx = (x + .5f) * pitch - px, ry = (y + .5f) * pitch - py;
                const float across = (ux * ry - uy * rx) / span;
                const float along = (ux * rx + uy * ry) / length;
                const float opening = fractional
                    ? std::max(0.f, 1.f - across * across) * std::max(0.f, 1.f - along * along)
                    : 1.f - across * across - along * along;
                if (opening <= 0) continue;
                settle_workable(cell, t);
                const double mobile = mobile_depth(cell, t);
                if (mobile <= 0) continue;
                const double weight = std::pow(opening, blend.falloff);
                const double shift = fractional ? forward_shift : double(blend.travel_gain) * pose.pressure * weight;
                const double dest_x = std::clamp(x + shift * dx / pitch, 0., double(w - 1));
                const double dest_y = std::clamp(y + shift * dy / pitch, 0., double(h - 1));
                if (dest_x == x && dest_y == y) continue;
                transfers.push_back({dest_x, dest_y, {}, {}});
                auto &parcel = transfers.back();
                // Move a fraction of the local stock based on swept distance.
                // The destination is a fixed reach ahead at constant pressure.
                const double contacted = fractional
                    ? -std::expm1(-blend.transfer_rate * pose.pressure * weight * swept / brush.width) : 1.;
                take_displacement(x, y, mobile * contacted, t, parcel.older, parcel.fresh);
            }
        }
        for (const auto &parcel : transfers) {
            const int x = int(parcel.col), y = int(parcel.row);
            const double fx = parcel.col - x, fy = parcel.row - y;
            for (int iy = 0; iy <= 1; ++iy) {
                for (int ix = 0; ix <= 1; ++ix) {
                    const double share = (ix ? fx : 1. - fx) * (iy ? fy : 1. - fy);
                    if (share <= 0) continue;
                    receive_displacement(x + ix, y + iy, parcel.older, share, false, t, distance, brush.width);
                    receive_displacement(x + ix, y + iy, parcel.fresh, share, true, t, distance, brush.width);
                    if (trace)
                        trace->record(TransferKind::blend, x + ix, y + iy, -1, -1, -1,
                                      (parcel.older.amount + parcel.fresh.amount) * share * cell_area,
                                      (parcel.older.tag + parcel.fresh.tag) * share * cell_area);
                }
            }
        }
    }
    // Only the film within the tuft's reach participates. Bring it to
    // the surface once, taking in more if pressure increases.
    void mop_contact(Cell &c,double reach,float t) {
        if (c.pass.amount<=0. && c.exposed.amount<=0. && c.buried.amount<=0.) return;
        expose(c,t,0.,0.);
        const double top = RidgeFlow::upper(c);
        if (top>=reach || (c.exposed.amount<=0. && c.buried.amount<=0.)) return;
        double need = contact_depth(c,reach)-top;
        if (need<=0.) return;
        RidgeFlow::Mixture film;
        film.add(c.pass,c.pass_film,top,top);
        lift_wet(c.exposed,c.exposed_roundoff,c.exposed_film,need,film);
        lift_buried(c,need,film);
        film.store(c.pass,c.pass_roundoff,c.pass_film,c.pass_at,t,open_seconds);
    }

    // Diffuse tint along connected wet runs. Use canvas distance, so
    // sampling the same panel more finely keeps the same soft edge.
    void soften_oil(const Pose &pose, double radius, double travel, float t,
                    int x0, int x1, int y0, int y1) {
        struct Site {
            Tint *color;
            double mass, exchange;
            Tint base;
            double right, self;
        };
        std::vector<Site> row(std::max(x1-x0, y1-y0));
        std::vector<Tint> horizontal(size_t(x1-x0)*(y1-y0));
        // One 50 µm sample on the original cotton study sets the mixing
        // length. This is an estimate. Solve rows and columns from the
        // same paint and average them so neither direction goes first.
        const double strength = (50./oil_unit_um) * pose.pressure * travel / (pitch*pitch);
        auto sweep = [&](int x, int y, int dx, int dy, int count) {
            for (int i=0; i<count; ++i) {
                Site &a = row[i];
                a.mass = a.exchange = 0.;
                const int u = x+i*dx, v = y+i*dy;
                const double rx = (u+.5)*pitch-pose.x, ry = (v+.5)*pitch-pose.y;
                const double weight = 1. - (rx*rx+ry*ry)/(radius*radius);
                if (weight<=0.) continue;
                Cell &c = canvas[size_t(v)*w+u];
                if (dx) mop_contact(c,full_rework_depth*pose.pressure*weight,t);
                if (c.pass.amount<=0.) continue;
                a.color = &c.pass.color;
                a.mass = RidgeFlow::upper(c);
                a.exchange = strength * weight * a.mass;
            }
            // Solve mass * (new - old) = sum(g * (neighbor - new)).
            // Each wet pair uses the same g in both directions. Bare
            // or set paint gives g=0 and ends the run.
            double left = 0.;
            for (int i=0; i<count; ++i) {
                Site &a = row[i];
                if (a.mass<=0.) continue;
                const double g = i+1<count ? std::min(a.exchange,row[i+1].exchange) : 0.;
                const double total = a.mass+left;
                a.self = a.mass/total;
                a.base = left>0. ? mix(*a.color,row[i-1].base,float(left/total)) : *a.color;
                a.right = g/(g+total);
                left = total*a.right;
            }
            double back = 0.;
            Tint next;
            for (int i=count-1; i>=0; --i) {
                Site &a = row[i];
                if (a.mass<=0.) continue;
                if (trace) {
                    // The original color's share of the finished site is
                    // local*self. The rest exchanged with its neighbors.
                    const double local = (1.-a.right) + a.right*back;
                    const double out = .5 * a.mass * (1.-local*a.self) * cell_area;
                    trace->record(TransferKind::blend,x+i*dx,y+i*dy,-1,-1,-1,out,out*a.color->tracer);
                    back = (1.-a.self)*local;
                }
                next = a.right>0. ? mix(a.base,next,float(a.right)) : a.base;
                auto &other = horizontal[size_t(y+i*dy-y0)*(x1-x0)+x+i*dx-x0];
                if (dx) other=next;
                else *a.color=mix(other,next,.5f);
            }
        };
        for (int y=y0; y<y1; ++y) sweep(x0,y,1,0,x1-x0);
        for (int x=x0; x<x1; ++x) sweep(x,y0,0,1,y1-y0);
    }

    void soften(const Pose &pose, double width, double travel, float t) {
        if (travel == 0 || pose.pressure <= 0) return;
        const double radius = width * .5;
        const int x0 = std::max(0, int(std::floor((pose.x - radius) / pitch)));
        const int y0 = std::max(0, int(std::floor((pose.y - radius) / pitch)));
        const int x1 = std::min(w, int(std::ceil((pose.x + radius) / pitch)));
        const int y1 = std::min(h, int(std::ceil((pose.y + radius) / pitch)));
        if (x1 <= x0 || y1 <= y0) return;

        if (oil_clock) return soften_oil(pose,radius,travel,t,x0,x1,y0,y1);
        // Older studies swap up to a quarter of a cell with each neighbor.
        const double dose = .25 * pose.pressure * std::min(1., travel / (.5 * pitch));
        struct Site {
            Paint *layer = nullptr;
            double amount = 0, share = 0, received = 0;
            Tint incoming{};
            void add(double q, Tint color) {
                received += q;
                incoming = mix(incoming, color, float(q / received));
            }
            void exchange(Site &other) {
                const double q = std::min(share, other.share);
                if (q <= 0) return;
                add(q, other.layer->color);
                other.add(q, layer->color);
            }
        };
        // Keep one unfinished row. Once the site below has exchanged with it,
        // all four neighbors have seen the original color and we can write.
        std::vector<Site> row(x1 - x0 + 1);
        for (int y = y0; y <= y1; ++y) {
            for (int x = x0; x < x1; ++x) {
                const double dx = (x + .5) * pitch - pose.x, dy = (y + .5) * pitch - pose.y;
                const double weight = 1 - (dx*dx + dy*dy) / (radius*radius);
                Site here;
                Site &above = row[x - x0 + 1];
                if (y < y1 && weight > 0) {
                    Cell &c = canvas[size_t(y) * w + x];
                    const bool top = c.pass.amount > 0;
                    Paint &paint = top ? c.pass : c.exposed;
                    if (paint.amount > 0) {
                        settle_workable(c, t);
                        here.layer = &paint;
                        here.amount = top ? RidgeFlow::upper(c) : RidgeFlow::lower(c);
                        here.share = here.amount * dose * weight;
                        here.exchange(row[x - x0]);
                        here.exchange(above);
                    }
                }
                if (above.received > 0) {
                    Tint &color = above.layer->color;
                    if (trace)
                        trace->record(TransferKind::blend, x, y-1, -1, -1, -1, above.received * cell_area,
                                      above.received * color.tracer * cell_area);
                    color = mix(color, above.incoming, float(above.received / above.amount));
                }
                above = here;
            }
        }
    }

    struct Sweep {
        Hair *hair;
        float old_x,old_y,travel,fed,force,peel,dir_x,dir_y;
        int hops;
    };
    std::vector<Sweep> sweeps;
    std::vector<Opening> openings;
    std::vector<SqueezePatch::Tip> solids;
    void sample(Brush &b, ContactHistory &history, const Pose &p, float distance, float delta, float dx,
                float dy, float t, double start_ms, bool airborne) {
        current_pose_ms = start_ms + p.ms;
        current_pose = p;
        individual_tips = !b.blend.enabled() && !history.clean_mop;
        last_sample_time = t;
        b.firm_approach = 0;
        if (trace)
            trace->ms = current_pose_ms;
        if (!individual_tips) {
            // The mop and blend operate on a continuous patch. Orient that
            // patch across the gesture, even though no individual hair moves.
            brush_axis_x = history.has_path_normal() ? history.path_normal_x : std::cos(float(p.angle*pi/180.));
            brush_axis_y = history.has_path_normal() ? history.path_normal_y : std::sin(float(p.angle*pi/180.));
        }
        if (b.blend.enabled()) {
            blend_surface(b, p, dx, dy, distance, t);
            return;
        }
        if (history.clean_mop) {
            soften(p, b.width, std::hypot(dx, dy), t);
            return;
        }
        float pressure = float(p.pressure);
        if (b.samples_canvas_tint) {
            // Losing pressure opens the sample contact while the hair is still light.
            history.tint_peak_pressure = std::max(history.tint_peak_pressure, pressure);
            const float light_contact = 1.f - ease((pressure - 0.09559870f) / 0.26584000f);
            tint_pickup_gate = light_contact * ease((history.tint_peak_pressure - pressure) / .18f);
        }
        float theta = b.head == BrushHead::liner ? .5f * pi : float(p.angle * pi / 180.0);
        float cs = std::cos(theta), sn = std::sin(theta);
        float swept = std::hypot(dx, dy), ux = swept > 0.0001f ? dx / swept : 0,
              uy = swept > 0.0001f ? dy / swept : 0;

        float edge_lag = 0.f;
        if (has_seating_lag(b.head)) {
            if (history.flat_command < 0 || pressure <= 0 || !history.down) {
                history.flat_seated = pressure;
            } else {
                const double k = std::max(0., p.ms - history.previous_ms) / SettlingFlat::seating_ms;
                if (k > 0) {
                    const double response = -std::expm1(-k);
                    history.flat_seated += (history.flat_command - history.flat_seated) * response
                                       + (pressure - history.flat_command) * (1. - response / k);
                }
                history.flat_seated = std::min(history.flat_seated, double(pressure));
            }
            edge_lag = pressure - float(history.flat_seated);
            history.flat_command = pressure;
        }
        if (history.has_path_normal()) {
            cs = history.path_normal_x;
            sn = history.path_normal_y;
        }
        brush_axis_x=cs;
        brush_axis_y=sn;
        float spring = 1.f - std::exp(-std::max(.32f, delta) / 1.55f);
        // The load shared across the tuft distinguishes a depleted brush from a fresh one
        // touching the sheet with the same light pressure.
        float skim = 0.f;
        bool local_print = false;
        if (pressure > 0.f && pressure < .59f) {
            float total = 0, capacity = 0;
            for (const Hair &a : b.hairs) {
                total += a.tip.amount + a.belly.amount + a.skin.amount + a.pocket.amount;
                capacity += a.tip_capacity + a.belly_capacity;
            }
            float pressure_factor = ease((.59f - pressure) / .32f);
            skim = pressure_factor * ease((.22f - total / capacity) / .15f);
            local_print = b.feed.local_light_contact;
            if (local_print) sample_light_charge(b,pressure_factor);
        }
        const bool progressive = b.head == BrushHead::progressive_flat;
        const float spread = (progressive ? .40f : .51f) * b.splay_response;
        float splay = .56f + spread * std::sqrt(pressure);
        if (is_oil_flat(b.head) && !progressive)
            splay *= OilFlatToe::splay;
        else if (b.head == BrushHead::liner)
            splay = LinerOil::face * (1.f + (b.splay_response - 1.f) * pressure);
        else if (is_round(b.head))
            splay = .736f + (.67f * b.splay_response) * pressure * pressure * pressure;
        else if (b.head == BrushHead::filbert)
            splay = .80f + (.02f * b.splay_response) * pressure;
        else if (b.head == BrushHead::fan)
            splay = .52f + (.26f * b.splay_response) * std::sqrt(pressure);
        if (is_turning_flat(b.head) && !progressive) {
            // Sliding along the width of a flat rolls its wet edge open.
            // Residual compression holds some of the opening as the ferrule lifts.
            const float side = std::abs(ux * cs + uy * sn);
            const float unloading = std::max(0.f, history.compression - pressure);
            const float opening = side * (1.f + FlatTurn::open_on_release * unloading);
            splay *= 1.f + FlatTurn::side_splay * opening;
        }
        const bool directional_round = is_round(b.head) && history.has_path_normal();
        float round_bend = 0, round_bend_limit = 0;
        if (directional_round) {
            history.round_travel += swept;
            if (pressure < history.last_round_pressure - 1.e-6f)
                history.round_withdrawal_travel += swept;
            else if (pressure > history.last_round_pressure + 1.e-6f)
                history.round_withdrawal_travel = 0.f;
            history.last_round_pressure = pressure;
            // A tuft spreads across its pull as its wet hairs seat against the support.
            splay *= 1.f - .23f * std::exp(-history.round_travel / (2.5f * b.width));
            // A detail tuft opens with pressure without parting down the middle.
            if (pressure > 0.f && b.head != BrushHead::detail_round) {
                round_bend = 4.5f * std::pow(pressure, 1.25f);
                round_bend_limit = std::tanh(round_bend);
            }
        }
        float dt = float(std::max(0., p.ms - history.previous_ms) * .001);
        float unloading = history.unload(p, cs, sn, ux, uy, delta, swept, b.width);
        float travel_rate = dt > 0 ? swept/dt : 0;
        float lag_limit = travel_rate*tip_relax_seconds;
        if (contact_clock && swept>0) {
            ux=dx/swept;
            uy=dy/swept;
        }
        auto drag_offset = [&](float direction,float flex,float force) {
            return contact_clock ? direction*std::min(flex*force,lag_limit) : direction*flex*force;
        };
        float side_drive = ux*cs + uy*sn;
        if (contact_clock) side_drive *= std::min(1.f,lag_limit);
        wet_bundles(b, p, cs, sn, splay, delta, side_drive, unloading, airborne ? dt : -1.f, dt);
        float broad_face = ease((std::abs(history.face) - .28f) / .58f);
        const float max_tip_step = .78f * b.fine_scale();
        float surface_wet = ease(b.exterior_fill / .26f);
        // Rolling a cleanly loaded flat onto its edge presents little wetted
        // flank. A soaked tuft retains a connected film across its retreat.
        float sheet_contact = std::max(surface_wet, .58f * broad_face * broad_face);
        sweeps.clear();
        openings.clear();
        solids.clear();
        bool swept_pressure=swept_pressure_px>0 && squeeze_depth>0 && pressure_rim && gap_pixel_um==0;
        if (swept_pressure) next_solids.assign(b.hairs.size(),{});
        auto stamp=[&](const Sweep &s,int i) {
            Hair &a=*s.hair;
            float f=float(i)/s.hops;
            float print_skim = local_print ? blend(light_contact_skims[a.ordinal],skim,s.peel) : skim;
            touch(a,blend(s.old_x,a.x,f),blend(s.old_y,a.y,f),s.travel/s.hops,s.fed/s.hops,
                  s.force,distance,b,t,print_skim,s.peel,pressure,s.dir_x,s.dir_y,cs,sn,
                  (a.x-s.old_x)/s.hops,(a.y-s.old_y)/s.hops,skim);
        };
        auto exchange=[&](const Sweep &s) {
            for (int i=1;i<=s.hops;++i) stamp(s,i);
        };
        for (Hair &a : b.hairs) {
            bool prior_solid=a.down && (a.mechanical_contact || a.immersed_only);
            float prior_overlap = a.tip_overlap, prior_approach = a.nominal_approach;
            a.peel_contact = 0;
            a.foot.demand = 0;

            const float seated_pressure = edge_lag == 0.f ? pressure : unit(pressure - edge_lag);
            float force = unit((seated_pressure + float(p.lean) * a.u * .56f - a.recess) / (1.f - a.reach));
            if (b.bend_limit > 0) {
                float across = .5f*b.width*a.u, front = .041f*b.width*a.v;
                if (b.face_half_depth > 0)
                    front = b.width * b.face_half_depth * a.v;
                a.update_bend(float(p.x)+cs*across-sn*front, float(p.y)+sn*across+cs*front,
                              cs,sn,seated_pressure+float(p.lean)*a.u*.56f-a.recess,pressure>0,
                              b.bend_indent,b.bend_limit);
            }
            a.mechanical_contact = pressure > 0 && force > 0;
            float wet = unit(a.film + .40f * std::sqrt(unit(a.belly.amount / a.belly_capacity)));
            float peel = unloading * sheet_contact * ease((wet + .30f * surface_wet) / .62f) * (1.f - skim);
            if (b.head == BrushHead::liner)
                peel = 0.f;
            else if (is_oil_flat(b.head))
                peel *= OilFlatToe::lifting;
            float offset = a.u * .5f * b.width * history.release_face;
            float swept_fraction = std::clamp(1.f - history.curvature * offset, .12f, 1.32f);
            // The two sides of a pressed round tuft flex away from its center.
            // Map positions monotonically and retain the marginal extent of the face.
            const float across = round_bend_limit > 0.f
                ? std::tanh(round_bend * a.u) / round_bend_limit : a.u;
            float local_splay = splay;
            if (seated_pressure != pressure) {
                local_splay *= (.56f + spread * std::sqrt(seated_pressure)) / (.56f + spread * std::sqrt(pressure));
            }
            float cross = across * b.width * .5f * local_splay + a.compression + a.deflection;
            float wander =
                std::sin(distance * .071f + a.phase + 1.25f * std::sin(distance * .037f + a.u * 5.5f));
            cross += wander * (.18f + .46f * force) * std::clamp(b.width / 20.f, .25f, 1.f);
            float drift = std::sin(distance * .055f + a.phase) * (.06f + .20f * force);
            float half_depth = b.face_half_depth > 0 ? b.face_half_depth * splay : .041f + .036f * force;
            float depth = a.v * b.width * half_depth + drift;
            if (directional_round) depth *= .28f;
            if (is_turning_flat(b.head))
                depth += a.v * b.width * FlatTurn::face_depth * std::sqrt(pressure);
            float target_x = float(p.x) + cs * cross - sn * depth,
                  target_y = float(p.y) + sn * cross + cs * depth;
            if (is_oil_flat(b.head) && !progressive) {
                // A laid-over flat initially presents its wet end behind the ferrule.
                // After touchdown, its material-length offset relaxes with travel.
                const float seating = b.head == BrushHead::settling_flat ? SettlingFlat::seat
                                      : is_turning_flat(b.head) ? FlatTurn::seat : 1.f;
                const float offset = b.width * OilFlatToe::seat_offset * seating
                                   * std::exp(-distance / (b.width * OilFlatToe::seat_length));
                target_x -= offset * (swept > .0001f ? ux : sn);
                target_y -= offset * (swept > .0001f ? uy : -cs);
            }
            if (peel > 0) {
                float fan = a.u * b.width * .5f * (1.03f + .15f * a.flex);
                // The released tips spread transverse to sliding. A flat that
                // approached edge-on has little sideways bend stored in it.
                float face = std::abs(history.release_face);
                float local_load = pressure + float(p.lean) * a.u * .56f;
                float recovery = ease((.58f - local_load) / .46f) * peel;
                // Once the neck thins, elastic restoring torque turns the fan
                // partly back towards its ferrule while its feet are still wet.
                float relieved = .31f + .54f * std::max(0.f, 1.f - swept_fraction);
                float lateral = std::min(.96f, .09f + .92f * face) * (1.f - relieved * recovery);
                float sign = history.release_face >= 0 ? 1.f : -1.f;
                float fan_x = blend(history.axis_x, -sign * history.sweep_y, lateral);
                float fan_y = blend(history.axis_y, sign * history.sweep_x, lateral);
                float length = std::max(.75f, std::hypot(fan_x, fan_y));
                // As bending force vanishes, the released outer hairs recover
                // some of their fore-aft deflection before they leave the surface.
                float trail =
                    b.width * (.023f + .25f * a.u * a.u * (1.f - .76f * recovery)) * (.79f + .19f * a.flex);
                target_x += peel * (fan * fan_x / length - cross * cs - trail * history.sweep_x);
                target_y += peel * (fan * fan_y / length - cross * sn - trail * history.sweep_y);
            }
            if (is_round(b.head) && swept > 0) {
                // The moving bundle trails into a shorter patch along the pull.
                const float relax_seconds = .075f;
                float pull = swept / (swept + (b.width / relax_seconds) * dt);
                float along = (target_x - float(p.x)) * ux + (target_y - float(p.y)) * uy;
                target_x -= pull * along * ux;
                target_y -= pull * along * uy;
                if (directional_round && pressure < history.compression) {
                    // Wet tips can remain pinned while their ferrule travels through withdrawal.
                    const float fraction = std::max(0.f, 1.f - pressure / history.compression);
                    const float lag = std::min(history.round_withdrawal_travel, .48f * b.width * fraction);
                    target_x -= lag * ux;
                    target_y -= lag * uy;
                }
            }
            if (b.bend_limit > 0) {
                target_x += cs*a.bend_across-sn*a.bend_front;
                target_y += sn*a.bend_across+cs*a.bend_front;
            }
            // A previously touching wet hair can stretch its paint bridge a
            // little past mechanical contact. At zero pressure the bridge is gone.
            float gap = a.recess - seated_pressure - float(p.lean) * a.u * .56f;
            float transfer_force = force;
            double firm_approach = 0;
            a.immersed_only = false;
            if (full_indent_um > 0) {
                float px = target_x - drag_offset(ux,a.flex,force);
                float py = target_y - drag_offset(uy,a.flex,force);
                if (a.down) {
                    px = blend(a.x, px, spring);
                    py = blend(a.y, py, spring);
                }
                auto surfaces = interfaces_at(px, py, t);
                a.nominal_approach = -gap;
                firm_approach = -gap + surfaces.first / full_indent_um;
                force = unit(float(firm_approach / (1.f - a.reach)));
                if (b.bend_limit > 0)
                    a.solid_approach = unit(float(firm_approach));
                gap -= float(surfaces.second / full_indent_um);
                a.center_clearance_um=gap*full_indent_um;
                a.tip_overlap = std::max(0.f, -gap);
                transfer_force = unit(a.tip_overlap / (1.f - a.reach));
                a.mechanical_contact = pressure > 0 && force > 0;
                a.immersed_only = pressure > 0 && !a.mechanical_contact && transfer_force > 0;
                if (release_unit_um>0 && prior_solid && (pressure<=0 || a.nominal_approach<prior_approach)) {
                    float scale = float(full_indent_um/(a.radius*release_unit_um));
                    float from = unit(prior_overlap*scale), to = pressure>0 ? unit(a.tip_overlap*scale) : 0.f;
                    if (from>to) openings.push_back({&a,a.x,a.y,from,to});
                }
            }
            float bridge_reach = .15f * peel * (.55f + .45f * a.flex) / (1.f + a.u * a.u);
            if (pressure <= 0 || (transfer_force <= 0 && (!a.down || gap >= bridge_reach))) {
                if (a.foot.attached) {
                    // The liquid left by rupture stays on the last wetted foot.
                    // The airborne ferrule position never locates that deposit.
                    a.foot.release(1.f);
                    a.foot.breaking = true;
                }
                a.down = false;
                a.x = target_x;
                a.y = target_y;
                continue;
            }
            target_x -= drag_offset(ux,a.flex,force);
            target_y -= drag_offset(uy,a.flex,force);
            float old_x = a.x, old_y = a.y;
            bool entering = !a.down;
            if (entering || unloading == 0)
                a.foot = {};
            a.x = entering ? target_x : blend(a.x, target_x, spring);
            a.y = entering ? target_y : blend(a.y, target_y, spring);
            a.down = true;
            if (a.mechanical_contact) b.firm_approach += firm_approach;
            float travel = entering ? .62f * std::sqrt(transfer_force) : std::hypot(a.x - old_x, a.y - old_y);
            // Rotating the brush also sweeps the outer hairs. Subdivide their own tracks.
            int hops = std::max(1, int(std::ceil(travel / max_tip_step)));
            if (swept_pressure)
                hops=sweep_only_thin_film ? hops : std::max(hops,int(std::ceil(travel*pixels_per_unit/swept_pressure_px)));
            if (entering) {
                old_x = a.x;
                old_y = a.y;
            }
            float contact_peel = gap > 0 ? peel * unit(1.f - gap / bridge_reach) : peel;
            if (!entering && unloading > 0 && release_unit_um==0)
                stretch_foot(a, b, contact_peel, history.compression - pressure,
                             pressure + float(p.lean) * a.u * .56f, dt, travel, swept, history.sweep_x,
                             history.sweep_y,
                             ((a.x - old_x) * ux + (a.y - old_y) * uy) / std::max(.00001f, swept),
                             swept_fraction, t);
            a.sweep_from_x = old_x;
            a.sweep_from_y = old_y;
            if (!entering)
                a.peel_contact = contact_peel;
            // Above the wick's finite delivery rate, a faster pass must
            // distribute the available oil over more newly swept canvas.
            float fed_travel = std::min(travel, a.wetting_distance(dt,b.width));
            float dir_x = swept > .0001f ? ux : -sn, dir_y = swept > .0001f ? uy : cs;
            if (!entering && travel > .0001f) {
                dir_x = (a.x - old_x) / travel;
                dir_y = (a.y - old_y) / travel;
            }
            Sweep sweep{&a,old_x,old_y,travel,fed_travel,std::sqrt(transfer_force),contact_peel,dir_x,dir_y,hops};
            if (squeeze_depth<0) exchange(sweep);
            else {
                sweeps.push_back(sweep);
                if (squeeze_depth>0 && transfer_force>0 && (a.mechanical_contact || a.immersed_only)) {
                    SqueezePatch::Tip tip{a.x*pixels_per_unit,a.y*pixels_per_unit,a.radius*pixels_per_unit,
                                      squeeze_depth*transfer_force,-a.nominal_approach*full_indent_um,
                                      (a.x-old_x)*pixels_per_unit,(a.y-old_y)*pixels_per_unit,prior_solid};
                    if (swept_pressure) next_solids[a.ordinal]=tip;
                    else solids.push_back(tip);
                }
            }
        }
        if (swept_pressure && sweep_only_thin_film) {
            swept_pressure=thin_pressure_interval(t);
            if (swept_pressure) {
                for (auto &s : sweeps)
                    s.hops=std::max(s.hops,int(std::ceil(s.travel*pixels_per_unit/swept_pressure_px)));
            } else {
                for (const auto &tip : next_solids)
                    if (tip.depth>0) solids.push_back(tip);
                // Keep the endpoint even if this interval uses one solve.
                previous_solids.swap(next_solids);
            }
        }
        if (swept_pressure) {
            advance_swept_pressure(sweeps,stamp,t,distance,b.width);
        } else {
            if (squeeze_depth>0) squeeze(solids,t,distance,b.width);
            for (const auto &s : sweeps) exchange(s);
        }
        if (unloading > 0 && pressure > 0)
            for (size_t i = 1; i < b.hairs.size(); ++i)
                print_between(b.hairs[i - 1], b.hairs[i], history.release_face >= 0 ? 1.f : -1.f, b,
                              pressure, distance, t, dt);
        split_receding_beads(openings, b.width, distance, t, dt, swept);
        for (size_t i = 0; i < b.hairs.size(); ++i)
            print_foot(b, i, distance, t);
        for (Hair &a : b.hairs)
            if (a.foot.breaking)
                a.foot = {};
    }
    size_t receiving_tile(int x,int y) const {
        return size_t(y/receiving_tile_side)*receiving_tiles_across+x/receiving_tile_side;
    }
    void begin_receiving_snapshot() {
        if (ridge.enabled()) {
            // Resting flow can move paint beyond the contact before we reach it.
            receiving_full_height.resize(canvas.size());
            for (size_t i=0;i<canvas.size();++i)
                receiving_full_height[i]=float(free_surface_um(canvas[i]));
            return;
        }
        receiving_tiles_across=(w+receiving_tile_side-1)/receiving_tile_side;
        int rows=(h+receiving_tile_side-1)/receiving_tile_side;
        receiving_tiles.assign(size_t(receiving_tiles_across)*rows,missing_receiving_tile);
        receiving_tile_heights.clear();
    }
    void before_surface_write(const Cell &c) {
        firm_bed.mark(size_t(&c - canvas.data()), w);
        // Brush and tool receivers, including later inter-hair deposits,
        // expose or settle their destination first. Both BRSL planes are
        // site-local. Lit RGB and mobile depth would need different tracking.
        if (!surface_tiles.marks.empty()) {
            size_t i = size_t(&c - canvas.data());
            surface_tiles.mark(int(i % w), int(i / w));
        }
        // Pressure and transfer both arrive here before changing the cell.
        // Keep the original height through every contact run in this gesture.
        if (receiving_tiles.empty()) return;
        size_t offset=size_t(&c-canvas.data());
        int x=int(offset%w), y=int(offset/w);
        size_t &tile=receiving_tiles[receiving_tile(x,y)];
        if (tile!=missing_receiving_tile) return;
        tile=receiving_tile_heights.size();
        auto &heights=receiving_tile_heights.emplace_back();
        int left=x-x%receiving_tile_side, top=y-y%receiving_tile_side;
        for (int row=top;row<std::min(h,top+receiving_tile_side);++row)
            for (int col=left;col<std::min(w,left+receiving_tile_side);++col)
                heights[(row-top)*receiving_tile_side+col-left]=float(free_surface_um(canvas[size_t(row)*w+col]));
    }
    float receiving_height(int x,int y) const {
        if (receiving_tiles.empty()) return receiving_full_height[size_t(y)*w+x];
        return receiving_tile_heights[receiving_tiles[receiving_tile(x,y)]]
                                     [(y%receiving_tile_side)*receiving_tile_side+x%receiving_tile_side];
    }
    void stroke(int tool, const Pose *poses, int count, Observer observe = nullptr, double interval = 0) {
        if (trace) surface_tiles.invalidate();
        if (fill_relief) begin_receiving_snapshot();
        Brush &b = brushes[tool];
        gap_status.fill(0);
        squeezed_volume=squeezed_donor=0;
        transferred_out = 0;
        transferred_in = 0;
        picked_tracer = deposited_tracer = 0;
        moving_film={};
        pinned_foot={};
        peeling_supply.fill(0);
        lift_film = 0;
        pickup_film = 0;
        interhair_print = 0;
        edge_bead = 0;
        // Each contacted run starts with the same material state as a new
        // public stroke. Keep transfer totals and the observer on the action clock.
        int first = 0;
        double next = interval;
        if (split_at_lift) {
            for (int i = 1; i + 1 < count; ++i) {
                if (poses[i].pressure == 0) {
                    contact_run(b, poses + first, i - first + 1, observe, interval, next, false);
                    first = i;
                }
            }
        }
        contact_run(b, poses + first, count - first, observe, interval, next, true);
        receiving_tiles.clear();
    }

    void apply_sampled_canvas_tint(Brush &b) {
        if (!b.samples_canvas_tint || sampled_canvas_tint.amount <= 0.f)
            return;
        const float share = -std::expm1(-1.33843200f * sampled_canvas_tint.amount / b.width);
        for (auto &hair : b.hairs) {
            for (Paint *store : {&hair.tip, &hair.belly, &hair.skin, &hair.pocket}) {
                if (store->amount <= 0.f) continue;
                store->color.parts = mix(store->color, sampled_canvas_tint.color, share).parts;
            }
        }
        sampled_canvas_tint = {};
    }

    void contact_run(Brush &b, const Pose *poses, int count, Observer observe, double interval,
                     double &next, bool final_run) {
        // Bundle drag and lift adhesion use a tuft-wide average. Local tip
        // overlap and wet paint exchange still follow each contact within the stroke.
        const bool air_only = split_at_lift && count <= 2 &&
                              poses[0].pressure == 0 && poses[count - 1].pressure == 0;
        if (firm_tuft_bed && full_indent_um > 0 && !air_only && (stroke_number > 0 || paper_paint > 0))
            refresh_bed();
        ++stroke_number;
        previous_patch.clear();
        previous_solids.clear();
        for (Hair &a : b.hairs) {
            a.down = false;
            a.foot = {};
        }
        float distance = 0;
        ContactHistory history;
        if (b.head == BrushHead::mop)
            history.clean_mop = std::none_of(b.hairs.begin(), b.hairs.end(), [](const Hair &a) {
                return a.tip.amount + a.belly.amount + a.skin.amount + a.pocket.amount > 0;
            });
        sampled_canvas_tint = {};
        const double start_ms = poses[0].ms;
        if (b.follows_stroke() && count > 1 && (poses[0].pressure > 0 || poses[1].pressure > 0)) {
            double dx = poses[1].x - poses[0].x, dy = poses[1].y - poses[0].y;
            history.follow(dx, dy, std::hypot(dx, dy));
        }
        Pose first = poses[0];
        first.ms = 0;
        sample(b, history, first, 0, 0, 0, 0, float(time), start_ms, air_only);
        if (observe && start_ms == 0)
            observe(0);
        for (int i = 1; i < count; ++i) {
            const Pose &a = poses[i - 1], &z = poses[i];
            double dx = z.x - a.x, dy = z.y - a.y;
            double turn = b.head == BrushHead::liner ? 0. : std::remainder(z.angle - a.angle, 360.0);
            double length = std::hypot(dx, dy);
            if (b.follows_stroke()) {
                if (a.pressure > 0 || z.pressure > 0)
                    history.follow(dx, dy, length);
                if (history.has_path_normal())
                    turn = 0.;
            }
            double sweep = length + std::abs(turn) * pi / 180.0 * b.width * .52 +
                           std::abs(z.pressure - a.pressure) * b.width * .32 +
                           std::abs(z.lean - a.lean) * b.width * .12;
            // Follow the moving mop by fractions of its diameter on oil panels.
            const double mop_step = oil_clock ? b.width / 32. : .5 * pitch;
            const double step = history.clean_mop ? mop_step : .72;
            int n = std::max(1, int(std::ceil(sweep / step)));
            // A stationary wet foot can still fill and release. Resolve its
            // initial capillary transient in time. Grow the interval as the
            // held brush settles, including for very long commanded holds.
            bool hold = sweep < 1e-9 && a.pressure > 0;
            double begin = a.ms - start_ms;
            double duration = (z.ms - start_ms) - begin;
            constexpr double initial_ms = 12.5, growth = .06;
            // A slow drift leaves just as much time for wet contact to evolve
            // as a stationary hold. Bound each advance in time and geometry.
            bool timed = contact_clock && (a.pressure > 0 || z.pressure > 0) && duration/n > initial_ms;
            if (hold && !timed)
                n = std::max(
                    1, int(std::ceil(std::log1p(duration * growth / initial_ms) / std::log1p(growth))));
            double previous_fraction = 0;
            for (int k = 1; ; ++k) {
                double f = double(k) / n;
                if (timed) {
                    double clock_step = initial_ms/duration + growth*previous_fraction;
                    f = std::min(1., previous_fraction + std::min(1./n, clock_step));
                    if (1.-f < 1e-12) f = 1.;
                } else if (hold && k < n)
                    f = initial_ms * std::expm1(k * std::log1p(growth)) / (growth * duration);
                Pose p{begin + duration * f,
                       a.x + dx * f,
                       a.y + dy * f,
                       a.pressure + (z.pressure - a.pressure) * f,
                       a.angle + turn * f,
                       a.lean + (z.lean - a.lean) * f};
                double fraction = f-previous_fraction;
                float advance = timed ? float(sweep*fraction) : float(sweep/n);
                float step_x = timed ? float(dx*fraction) : float(dx/n);
                float step_y = timed ? float(dy*fraction) : float(dy/n);
                distance += advance;
                ridge.advance(canvas, time + p.ms * .001, open_seconds);
                feed_until(b, time + p.ms * .001);
                sample(b, history, p, distance, advance, step_x, step_y,
                       float(time + p.ms * .001), start_ms, air_only);
                bool last = timed ? f == 1. : k == n;
                if (b.samples_canvas_tint && last && z.pressure == 0. && i != count - 1) {
                    // A lift can end the tint sample without restarting mechanical contact.
                    apply_sampled_canvas_tint(b);
                    history.tint_peak_pressure = 0.f;
                }
                if (observe && (current_pose_ms >= next || (final_run && i == count - 1 && last))) {
                    observe(current_pose_ms);
                    next = (std::floor(current_pose_ms / interval) + 1.0) * interval;
                }
                if (last) break;
                previous_fraction = f;
            }
        }
        finish_time(time + (poses[count - 1].ms - start_ms) * .001, &b);
        if (peak_slump_um > 0.f && !air_only && count > 0) {
            int sbx0 = w, sby0 = h, sbx1 = 0, sby1 = 0;
            const int pad_b = int(std::ceil(b.width)) + 6;
            for (int pi = 0; pi < count; ++pi) {
                int px = int(std::floor(poses[pi].x));
                int py = int(std::floor(poses[pi].y));
                sbx0 = std::min(sbx0, px - pad_b);
                sby0 = std::min(sby0, py - pad_b);
                sbx1 = std::max(sbx1, px + pad_b);
                sby1 = std::max(sby1, py + pad_b);
            }
            if (sbx0 < sbx1 && sby0 < sby1)
                slump_region(sbx0, sby0, sbx1, sby1, float(time));
        }
        apply_sampled_canvas_tint(b);
        b.firm_approach = 0;
        for (Hair &a : b.hairs) {
            a.down = false;
            a.foot = {};
        }
    }
    Color surface_color(const Cell &c,size_t i) const;
    Color surface_color(const Cell &c,size_t i,Color base) const;
    float film_coverage(const Cell &c, double height, double bound_film) const;
    void image(uint8_t *out, int x, int y, int width, int height, bool depth_shading = true) const;
};
} // namespace

#include "ggx_shader.hpp"
#include "optical_render.inc"

extern "C" {
// Consume exactly one interval and arm the next. A different reader, capture
// geometry, or substrate change needs all planes (-1). A global paint
// mutation needs RGB and height (0). Otherwise return marked tiles (1).
int bp_surface_tiles(Engine *e, uint64_t *token, int x, int y, int w, int h,
                     int side, uint8_t *out, int count) {
    auto &watch = e->surface_tiles;
    if (!out) {
        if (*token == watch.generation) watch.invalidate_ground();
        return -1;
    }
    if (side <= 0 || side > 1024 || w <= 0 || h <= 0 || x < 0 || y < 0 ||
        w > e->w || h > e->h || x > e->w-w || y > e->h-h) return -1;
    const int columns = (w + side - 1) / side;
    if (count != columns * ((h + side - 1) / side)) return -1;
    const std::array<int,4> rect{x, y, w, h};
    const bool same_ground = watch.ground_valid && *token && *token == watch.generation &&
                             watch.rect == rect && side == watch.side;
    const bool valid = same_ground && !watch.marks.empty();
    if (valid) std::copy(watch.marks.begin(), watch.marks.end(), out);
    try {
        // Leveling can move paint beyond contact between two observations.
        watch.marks.assign(e->ridge.enabled() ? 0 : count, 0);
    } catch (const std::bad_alloc &) {
        watch.invalidate_ground();
        *token = 0;
        return -1;
    }
    watch.rect = rect;
    watch.side = side;
    watch.columns = columns;
    *token = ++watch.generation;
    watch.ground_valid = true;
    return same_ground ? int(valid) : -1;
}
int bp_record_layers(Engine *e, int x, int y, int w, int h) {
    if (!e || e->stroke_number!=0 || x<0 || y<0 || w<1 || h<1 ||
        w>e->w-x || h>e->h-y) return 0;
    try { e->layers.start(x,y,w,h); return 1; }
    catch (const std::bad_alloc &) { return 0; }
}
int bp_bound_glaze(const Engine *e) { return e->layers.bound_glaze; }
int64_t bp_read_layers(const Engine *e, int x, int y, int w, int h,
                       uint64_t *offsets, double *amount, double *donor, uint8_t *kind, uint64_t capacity) {
    if (!e || x<0 || y<0 || w<1 || h<1 || w>e->w-x || h>e->h-y ||
        (offsets && capacity && (!amount || !donor || !kind))) return -1;
    return e->layers.read(e->canvas,e->curing,e->w,x,y,w,h,offsets,amount,donor,kind,capacity);
}
int bp_set_ground(Engine *e, const float *z, int nx, int ny, double datum, double indentation,
                  double thickness, uint32_t paper, int contact_sampling) {
    if (!e || !z || nx < 1 || ny < 1 || nx > 8192 || ny > 8192 ||
        !std::isfinite(datum) || !std::isfinite(indentation) || !std::isfinite(thickness) ||
        indentation <= 0 || thickness <= 0 || e->stroke_number != 0 ||
        size_t(nx)*ny > 8388608 || contact_sampling < 0 || contact_sampling > 2)
        return 0;
    try {
        e->surface_tiles.invalidate_ground();
        e->set_ground(z, nx, ny, datum, indentation, thickness, paper, contact_sampling);
        return 1;
    } catch (...) {
        return 0;
    }
}
void *bp_create(int w, int h, uint32_t seed, uint32_t paper, float open_seconds, int support, int scale) {
    if (scale < 1 || scale > 8)
        return nullptr;
    try {
        // 0 and 1 build procedural paper and canvas. 2 is followed by bp_set_ground.
        return new Engine(w, h, seed, paper, open_seconds, support != 0, scale, support == 2);
    } catch (...) {
        return nullptr;
    }
}
void bp_destroy(Engine *e) {
    delete e;
}
void bp_relative_release(Engine *e, int span) {
    if (e && e->full_indent_um == 0 && span > 0) {
        e->relative_release = true;
        e->tip_relief_span = span;
    }
}
void bp_tip_relief(Engine *e, int span) { e->tip_relief_span = span; }
void bp_scumble_relief(Engine *e, int enabled) { e->scumble_relief = enabled != 0; }
void bp_fill_relief(Engine *e, int enabled) { e->fill_relief = enabled != 0; }
int bp_enable_leveling(Engine *e, double rate, double threshold) {
    try {
        e->ridge.configure(e->w, e->h, e->pitch, rate, threshold);
        return 1;
    } catch (...) {
        return 0;
    }
}
void bp_firm_tuft_bed(Engine *e, int enabled) {
    // May precede the ground scan. Contact still requires a calibrated bed.
    e->firm_tuft_bed = enabled != 0;
}
void bp_split_wet_film(Engine *e, int enabled) {
    e->split_wet_film = enabled != 0;
}
void bp_inventory_tip_shape(Engine *e, int enabled) { e->inventory_tip_shape = enabled != 0; }
void bp_coated_contact(Engine *e, int mode) {
    e->coated_contact = mode != 0;
    e->integrate_pickup = mode == 2;
}
void bp_receding_contact(Engine *e, double unit_um) { e->release_unit_um = unit_um; }
void bp_shared_receding_contact(Engine *e, double unit_um) {
    e->release_unit_um = unit_um;
    e->share_receiving_film = true;
}
void bp_sliding_film(Engine *e, double unit_um) {
    bp_shared_receding_contact(e, unit_um);
    e->sliding_film = true;
}
// Optical prefixes can be folded into the backing once the brush has painted.
int bp_set_optical_depth(Engine *e,float value) {
    if (!e || e->stroke_number || !std::isfinite(value) || value<=0) return 0;
    e->surface_tiles.invalidate();
    e->optical_depth_scale=value;
    return 1;
}
int bp_local_film_response(Engine *e,double unit_um) {
    if (!e || e->stroke_number || !(unit_um>0.) || !std::isfinite(unit_um)) return 0;
    try {
        e->surface_tiles.invalidate();
        e->film_backings.resize(e->canvas.size());
        e->film_unit_um=unit_um;
        for (size_t i=0;i<e->canvas.size();++i) e->film_backings[i].reset(e->canvas[i].base);
        return 1;
    } catch (const std::bad_alloc &) { return 0; }
}
int bp_uniform_extinction(Engine *e) {
    if (!e || e->stroke_number) return 0;
    e->surface_tiles.invalidate();
    e->uniform_extinction=true;
    return 1;
}
int bp_finite_oil(Engine *e) {
    if (!e || !e->palette || !e->ordered_buried_optics || !e->ordered_aging ||
        e->paint_unit_um<=0 || e->stroke_number || e->uniform_extinction ||
        !e->film_backings.empty() || e->coating().finite()) return 0;
    try {
        // The studio's unit is 40 micrometres. Keep equal physical films
        // equivalent on grounds with a different unit.
        e->palette->backing.assign(e->canvas.size(),OilSpectrum::paper(e->canvas.front().base));
        e->optical_depth_scale*=float(e->paint_unit_um/40.);
        e->surface_tiles.invalidate();
        return 1;
    } catch (const std::bad_alloc &) { return 0; }
}
int bp_set_peak_slump_um(Engine *e, float limit_um) {
    if (!e || e->stroke_number || !std::isfinite(limit_um) || limit_um <= 0.f) return 0;
    e->peak_slump_um = limit_um;
    e->ridge.use_row_windows = false; // Slump can deposit beyond the brush marks.
    return 1;
}
void bp_deposition_clock(Engine *e) { e->deposition_clock=true; }
void bp_oil_clock(Engine *e, double unit_um=50.) {
    e->oil_clock=true;
    e->oil_unit_um=unit_um;
}
void bp_legacy_aging(Engine *e) { e->ordered_aging=false; }
void bp_ordered_buried_optics(Engine *e) { e->ordered_buried_optics=true; }
void bp_rework_depth(Engine *e, float depth) {
    e->full_rework_depth = depth;
    e->ridge.demote_fixed_pass = [e](size_t i) {
        if (const auto &cell=e->curing[i]) {
            auto &bands=cell->strata;
            bands[1].over(e->coating(),std::move(bands[2]));
            bands[2]={};
        }
    };
    e->ridge.settle_before_mix = [e](Cell &c,float t){ e->settle_workable(c,t); };
}
void bp_split_at_lift(Engine *e, int enabled) { e->split_at_lift = enabled != 0; }
void bp_pickup_undercoat(Engine *e, int mode) {
    e->pickup_undercoat = mode != 0;
    e->surface_pickup = mode == 2;
}
void bp_gap_stats(Engine *e,double *out) {
    for (size_t i=0;i<e->gap_status.size();++i) out[i]=e->gap_status[i];
}
void bp_sliding_contact(Engine *e,int enabled) {e->sliding_contact=enabled!=0; e->layered_sliding=enabled>=2; e->layered_pressure=enabled==3;}
void bp_gap_pitch(Engine *e,double pixel_um) { e->gap_pixel_um=pixel_um; }
void bp_swept_pressure(Engine *e,double step_px) { e->swept_pressure_px=step_px; }
void bp_swept_pressure_thin_film(Engine *e) { e->sweep_only_thin_film=true; }
void bp_min_conducting_film(Engine *e,double depth_um) { e->min_conducting_film_um=depth_um; }
void bp_pressure_rim(Engine *e,int mode) {
    e->pressure_rim = mode!=0;
    e->rim_field.energy_cutoff = mode==3 ? 1e-6 : (mode==2 ? 1e-12 : 1e-16);
    e->rim_field.max_iterations = mode==3 ? 48 : 0;
}
void bp_pressure_set_underpaint(Engine *e,int enabled) { e->pressure_set_underpaint=enabled!=0; }
void bp_squeeze_depth(Engine *e,float depth) { e->squeeze_depth=depth; }
void bp_squeeze_stats(const Engine *e,double *out) {
    out[0]=e->squeezed_volume;
    out[1]=e->squeezed_donor;
}
void bp_set_brush_feed(Engine *e, int tool, double length_widths, double seconds) {
    e->brushes[tool].feed = {length_widths, seconds};
}
void bp_set_tip_affinity(Engine *e, int tool, double affinity) {
    e->brushes[tool].feed.tip_affinity = affinity;
}
void bp_set_local_light_contact(Engine *e, int tool) {
    e->brushes[tool].feed.local_light_contact = true;
}
void bp_bundle_contact(Engine *e, double rest_seconds) {
    e->resolved_bundles=true;
    e->coat_rest_seconds=rest_seconds;
}
void bp_contact_clock(Engine *e, int enabled) { e->contact_clock = enabled != 0; }
void bp_integrate_footprint(Engine *e, int mode) {
    e->integrate_footprint = mode != 0;
    e->sweep_footprint = mode == 2;
}
void bp_ridge_options(Engine *e, double depth_to_length, int use_face_mobility, double timestep_fraction) {
    e->ridge.depth_to_length = depth_to_length;
    e->ridge.face_mobility_step = use_face_mobility != 0;
    e->ridge.timestep_fraction = timestep_fraction;
}
void bp_set_retained_bend(Engine *e, int tool, float limit, float indentation) {
    auto &brush = e->brushes[tool];
    brush.bend_limit = limit;
    brush.bend_indent = indentation;
}
// One free-tip profile sets normal geometry independently of reservoir size
// and the stiffness assigned to the fibers. Knot positions span the ferrule.
void bp_set_tip_profile(Engine *e, int tool, const double *knots, int count) {
    int right = 1;
    for (Hair &hair : e->brushes[tool].hairs) {
        double across = (double(hair.u) + 1.) * .5;
        while (right+1 < count && knots[2*right] < across) ++right;
        const double *left = knots + 2*(right-1);
        double f = (across-left[0]) / (left[2]-left[0]);
        hair.recess = float(((1.-f)*left[1]+f*left[3])/e->full_indent_um);
    }
}
void bp_tip_profile(const Engine *e, int tool, double *samples) {
    for (const Hair &hair : e->brushes[tool].hairs) {
        *samples++ = (double(hair.u)+1.)*.5;
        *samples++ = double(hair.recess)*e->full_indent_um;
    }
}
int bp_add_brush(Engine *e, float width, uint32_t seed) {
    try {
        return e->add_brush(width, seed);
    } catch (...) {
        return -1;
    }
}
int bp_add_profile_brush(Engine *e, float width, uint32_t seed, float compliance,
                         float splay_response, float density) {
    try {
        return e->add_brush(width, seed, compliance, splay_response, density);
    } catch (...) {
        return -1;
    }
}
int bp_add_shaped_brush(Engine *e, float width, uint32_t seed, float compliance,
                       float splay_response, float density, int head) {
    if (head < int(BrushHead::round) || head > int(BrushHead::progressive_flat))
        return -1;
    try {
        return e->add_brush(width, seed, compliance, splay_response, density, BrushHead(head));
    } catch (...) {
        return -1;
    }
}
void bp_set_brush_blend(Engine *e, int tool, float span, float length, float travel_gain,
                        float falloff, float leading_bias) {
    e->brushes[tool].blend = {span, length, travel_gain, falloff, leading_bias};
}
void bp_set_brush_tint(Engine *e, int tool) {
    e->brushes[tool].samples_canvas_tint = true;
}
void bp_set_brush_blend_rate(Engine *e, int tool, float rate) {
    e->brushes[tool].blend.transfer_rate = rate;
}
int bp_oil_spectrum(Engine *e, const double *values, int n) {
    if (!e || !values || n != OilSpectrum::bands * 13 || e->palette || e->stroke_number || e->supplied)
        return 0;
    if (!std::all_of(values, values+n, [](double v) { return std::isfinite(v); })) return 0;
    std::unique_ptr<OilSpectrum> oil(new(std::nothrow) OilSpectrum);
    if (!oil) return 0;
    for (int i = 0; i < OilSpectrum::bands; ++i) {
        for (auto &k : oil->absorption) {
            k[i] = *values++;
            if (k[i] < 0) return 0;
        }
        for (auto &s : oil->scattering) {
            s[i] = *values++;
            if (s[i] <= 0) return 0;
        }
        oil->red[i] = *values++;
        oil->green[i] = *values++;
        oil->blue[i] = *values++;
    }
    e->palette = std::move(oil);
    return 1;
}
int bp_charge_capacity(Engine *e, int tool, double volume) {
    return e->set_charge_capacity(tool, volume);
}
int bp_charge_brush(Engine *e, int tool, const float *base, const float *donor, double dose, float lo, float hi,
                   int replace, float feather, float tracer, double tip_fraction, double coat_fraction,
                   int weighed, double *available) {
    Tint mixture = e->tint(tracer == 1.f ? donor : base);
    if (base != donor && tracer > 0.f && tracer < 1.f)
        mixture = mix(mixture, e->tint(donor), tracer);
    mixture.tracer = tracer;
    if (weighed)
        return e->load_volume(tool, mixture, dose, lo, hi, replace != 0, feather, *available, tip_fraction, coat_fraction);
    e->load(tool, mixture, float(dose), lo, hi, replace != 0, feather, false, tip_fraction, coat_fraction);
    return 1;
}
void bp_wipe_range(Engine *e, int tool, float fraction, float lo, float hi, float feather) {
    e->wipe(tool, fraction, lo, hi, feather);
}
int bp_add_wet_tool(Engine *e, int kind, double width, double depth, double capacity,
                    int knife_profile, double profile_flex_um, uint32_t pattern_seed, int proportional_pickup) {
    bool available = false;
#ifdef BRISTLE_KNIFE_CONTACT
    available |= kind == 0;
#endif
#ifdef BRISTLE_PAD_CONTACT
    available |= kind == 1;
#endif
#ifdef BRISTLE_SPONGE_CONTACT
    available |= kind == 2;
#endif
    if (!available || knife_profile < 0 || knife_profile > 2 || (kind != 0 && knife_profile != 0)) return -1;
    if (proportional_pickup && kind != 1) return -1;
    e->wet_tools.push_back({kind,width,depth,capacity,pattern_seed,{},knife_profile,profile_flex_um,
                            proportional_pickup != 0,{}});
    return int(e->wet_tools.size()-1);
}
static void discard_tool_paint(Engine &e, RidgeFlow::Mixture &retained, double fraction) {
    e.waste += retained.amount*fraction;
    e.wiped_tracer += retained.tag*fraction;
    RidgeFlow::Mixture remaining;
    remaining.add_fraction(retained,1.-fraction);
    retained = remaining;
}
void bp_wipe_wet_tool(Engine *e, int index, double fraction) {
    auto &tool = e->wet_tools[index];
    discard_tool_paint(*e,tool.retained,fraction);
    for (auto &bin : tool.bins) discard_tool_paint(*e,bin,fraction);
    if (tool.kind != brayer_kind && fraction == 1.) tool.bins.clear();
}
static void charge_tool_paint(Engine &e, RidgeFlow::Mixture &retained, const Paint &sample,
                              float tracer, double charge) {
    if (charge <= 0) return;
    retained.add(sample,0.,charge,charge);
    e.supplied += charge;
    e.supplied_tracer += charge*tracer;
}
void bp_charge_tool(Engine *e, int index, const float *tint, double amount, float tracer, int replace) {
    auto &tool = e->wet_tools[index];
    if (tool.kind == brayer_kind) return;
    if (replace) bp_wipe_wet_tool(e,index,1.);
    Tint color = e->tint(tint);
    color.tracer = tracer;
    Paint sample;
    sample.add(1.,color);
    const double charge = std::min(tool.capacity*amount,tool.capacity-tool.load());
    charge_tool_paint(*e,tool.retained,sample,tracer,charge);
}
int bp_add_brayer(Engine *e, int width, int sectors, double radius, double compliance, double capacity) {
#ifdef BRISTLE_BRAYER_CONTACT
    if (width < 1 || width > 160 || sectors < 2 || sectors > 256 ||
        !(radius >= 1. && radius <= 128.) || !(compliance >= 1. && compliance <= 1000.) ||
        !(capacity > 0. && std::isfinite(capacity)))
        return -1;
    WetTool tool{brayer_kind,0.,0.,capacity,0,{},0,0.,false,{}};
    tool.brayer.width = width;
    tool.brayer.sectors = sectors;
    tool.brayer.circumference_px = 2. * std::acos(-1.) * radius;
    tool.brayer.compliance_um = compliance;
    try {
        tool.bins.resize(size_t(width) * sectors);
        e->wet_tools.push_back(std::move(tool));
    } catch (const std::bad_alloc &) {
        return -1;
    }
    return int(e->wet_tools.size()-1);
#else
    return -1;
#endif
}
void bp_charge_brayer(Engine *e, int index, const float *tint, double amount, float tracer,
                    int replace, int first, int end) {
    auto &tool = e->wet_tools[index];
    auto &brayer = tool.brayer;
    if (tool.kind != brayer_kind || first < 0 || end <= first || end > brayer.sectors) return;
    Tint color = e->tint(tint);
    color.tracer = tracer;
    Paint sample;
    sample.add(1.,color);
    const double capacity = tool.bin_capacity();
    for (int i = first * brayer.width; i < end * brayer.width; ++i) {
        auto &bin = tool.bins[i];
        if (replace) discard_tool_paint(*e,bin,1.);
        charge_tool_paint(*e,bin,sample,tracer,std::min(capacity*amount,capacity-bin.amount));
    }
}
double bp_brayer_phase(const Engine *e, int index) {
    return e->wet_tools[index].brayer.phase_px;
}
void bp_wet_tool_stats(const Engine *e, int index, double *out) {
    const auto &tool = e->wet_tools[index];
    out[0] = tool.load();
    out[1] = tool.donor();
    out[2] = tool.capacity;
}
void bp_wet_tool_stroke(Engine *e, int index, const Pose *poses, int count, Observer observe,
                        double interval) {
    e->wet_tool_stroke(e->wet_tools[index],poses,count,observe,interval);
}
void bp_wait(Engine *e, double seconds, int set_glaze = 0, Observer observer = nullptr, double interval_ms = 0) {
    if (observer) observer(0);
    e->surface_tiles.invalidate();
    e->ridge.advance(e->canvas, e->time + seconds, e->open_seconds, observer, interval_ms);
    if (seconds > 0) {
        e->finish_wait(e->time + seconds, set_glaze);
        if (observer) observer(seconds * 1000);
    }
}
// A single pass lays one film. Measure distance to the path so adding input
// samples, backtracking or changing resolution never multiplies the dose.
int bp_glaze_stroke(Engine *e, const float *points, int count, float width, float thickness,
                    float red, float green, float blue, float cap) {
    if (!e || !points || count < 2 || width <= 0 || thickness <= 0) return 0;
    const double radius = width * .5;
    const double r2 = radius * radius;
    // A path can double back, so accumulate the strongest contribution
    // before applying the cap. Only the expanded path bounds need storage.
    double xmin = points[0], xmax = xmin, ymin = points[1], ymax = ymin;
    for (int i = 1; i < count; ++i) {
        const double x = points[2*i], y = points[2*i+1];
        xmin = std::min(xmin, x);
        xmax = std::max(xmax, x);
        ymin = std::min(ymin, y);
        ymax = std::max(ymax, y);
    }
    const int left = std::max(0, int(std::ceil(xmin-radius)));
    const int top = std::max(0, int(std::ceil(ymin-radius)));
    const int right = std::min(e->w-1, int(std::floor(xmax+radius)));
    const int bottom = std::min(e->h-1, int(std::floor(ymax+radius)));
    if (left > right || top > bottom) return 0;
    const size_t stride = right-left+1;
    std::vector<float> coverage(stride * (bottom-top+1));
    for (int i = 1; i < count; ++i) {
        const double ax = points[2*i-2], ay = points[2*i-1];
        const double bx = points[2*i], by = points[2*i+1];
        const double dx = bx-ax, dy = by-ay, length2 = dx*dx + dy*dy;
        if (!length2) continue;
        const int x0 = std::max(0, int(std::ceil(std::min(ax, bx)-radius)));
        const int x1 = std::min(e->w-1, int(std::floor(std::max(ax, bx)+radius)));
        const int y0 = std::max(0, int(std::ceil(std::min(ay, by)-radius)));
        const int y1 = std::min(e->h-1, int(std::floor(std::max(ay, by)+radius)));
        // For a long diagonal, restrict each row to the line's neighborhood.
        // A covered point is within radius on both axes of some point on
        // the segment. Round outwards to keep the exact distance test below.
        const bool diagonal = std::abs(dy) > width && std::abs(dx) > width;
        const double slope = diagonal ? dx/dy : 0.;
        const double reach = radius * (1 + std::abs(slope));
        for (int y = y0; y <= y1; ++y) {
            const double center = ax + (y-ay)*slope;
            const int begin = diagonal ? std::max(x0, int(std::floor(center-reach))) : x0;
            const int end = diagonal ? std::min(x1, int(std::ceil(center+reach))) : x1;
            for (int x = begin; x <= end; ++x) {
                const double t = std::clamp(((x-ax)*dx + (y-ay)*dy) / length2, 0., 1.);
                const double u = x-ax-t*dx, v = y-ay-t*dy;
                const double weight = 1 - (u*u + v*v) / r2;
                if (weight <= 0) continue;
                float &coat = coverage[(y-top)*stride + (x-left)];
                coat = std::max(coat, float(weight*weight));
            }
        }
    }
    int touched = 0;
    for (int y = top; y <= bottom; ++y) {
        const float *row = coverage.data() + (y-top)*stride;
        for (int x = left; x <= right; ++x) {
            float fraction = row[x-left];
            if (!fraction) continue;
            Cell &cell = e->canvas[size_t(y)*e->w+x];
            if (cap > 0) fraction = std::min(fraction, (cap-cell.glaze_um)/thickness);
            if (fraction <= 0) continue;
            cell.glaze(float(e->time),thickness*fraction,red*fraction,green*fraction,blue*fraction);
            ++touched;
        }
    }
    if (touched) e->surface_tiles.invalidate();
    return touched;
}

int bp_apply_glaze(Engine *e, int x, int y, int w, int h,
                   float thickness_um, float abs_r, float abs_g, float abs_b) {
    if (!e || thickness_um < 0.f || abs_r < 0.f || abs_g < 0.f || abs_b < 0.f)
        return 0;
    if (x < 0 || y < 0 || w < 1 || h < 1 || x + w > e->w || y + h > e->h)
        return 0;
    if (thickness_um == 0.f) return 1;
    e->surface_tiles.invalidate();
    for (int row = y; row < y + h; ++row) {
        for (int col = x; col < x + w; ++col) {
            Cell &c = e->canvas[size_t(row) * e->w + col];
            c.glaze(float(e->time),thickness_um,abs_r,abs_g,abs_b);
        }
    }
    return 1;
}
void bp_stroke(Engine *e, int tool, const Pose *points, int count) {
    e->stroke(tool, points, count);
}
void bp_observe_stroke(Engine *e, int tool, const Pose *points, int count, Observer observe,
                       double interval) {
    e->stroke(tool, points, count, observe, interval);
}
int bp_trace_stroke(Engine *e, int tool, const Pose *points, int count, TransferSink sink, int x, int y,
                    int w, int h, Observer observe, double interval) {
    if (e->trace || !sink)
        return 0;
    StrokeTrace capture{sink, x, y, x + w, y + h};
    e->trace = &capture;
    try {
        e->stroke(tool, points, count, observe, interval);
        capture.flush();
        e->trace = nullptr;
        return 1;
    } catch (...) {
        e->trace = nullptr;
        return 0;
    }
}
// A bounded set of bundles in ferrule order for the 3D replay. Positions
// are native pixels, including the deflection of the actual wet tips.
int bp_brush_pose(const Engine *e, int tool, float *out, int capacity) {
    if (!e || !out || capacity<1 || tool<0 || size_t(tool)>=e->brushes.size()) return 0;
    const auto &b=e->brushes[tool];
    const auto &p=e->current_pose;
    const int hairs=int(b.hairs.size()), count=std::min(hairs,capacity);
    const float scale=float(e->pixels_per_unit);
    const float x=float(p.x)*scale, y=float(p.y)*scale;
    const float cs=e->brush_axis_x, sn=e->brush_axis_y;
    *out++=x; *out++=y; *out++=cs; *out++=sn;
    *out++=float(p.pressure); *out++=float(p.lean);
    for (int i=0;i<count;++i) {
        int start=i*hairs/count, end=(i+1)*hairs/count;
        float u=0,px=0,py=0,pressed=0,volume=0;
        Paint load;
        for (int j=start;j<end;++j) {
            const auto &a=b.hairs[j];
            u+=a.u;
            px+=a.x; py+=a.y;
            if (p.pressure>0 && (a.down || a.mechanical_contact || a.immersed_only)) ++pressed;
            load.add(a.tip.amount,a.tip.color);
            load.add(a.skin.amount,a.skin.color);
            load.add(a.pocket.amount,a.pocket.color);
            volume+=a.tip_capacity+a.skin_capacity;
        }
        const float n=float(end-start);
        u/=n;
        *out++=u;
        // A clean mop and the blend model use one continuous contact patch.
        *out++=e->individual_tips ? px*scale/n : x+cs*u*b.width*scale*.5f;
        *out++=e->individual_tips ? py*scale/n : y+sn*u*b.width*scale*.5f;
        *out++=e->individual_tips ? pressed/n : float(p.pressure>0);
        *out++=volume>0 ? unit(load.amount/volume) : 0.f;
        const auto color=optics.appearance(load.color.parts,e->palette.get());
        *out++=std::round(255*color.r);
        *out++=std::round(255*color.g);
        *out++=std::round(255*color.b);
    }
    return count;
}

int bp_hair_states(const Engine *e, int tool, float *out, int capacity) {
    const Brush &b = e->brushes[tool];
    int n = int(b.hairs.size());
    if (!out || capacity < n)
        return n;
    double relaxation = 0;
    float coat_relaxation=0;
    if (b.feed.active() || e->coat_rest_seconds>0) {
        // An idle brush can be observed partway through another brush's
        // stroke or a timed rest. Reading it never subdivides its evolution.
        double now = std::max(e->time, e->ridge.time);
        for (const auto &brush : e->brushes)
            now = std::max(now, brush.feed_time);
        if (b.feed.active()) relaxation = b.feed.relaxation(now - b.feed_time);
        coat_relaxation = e->coat_relaxation(now - b.feed_time);
    }
    for (const Hair &a : b.hairs) {
        *out++ = a.u;
        *out++ = a.v;
        *out++ = a.x * e->pixels_per_unit;
        *out++ = a.y * e->pixels_per_unit;
        *out++ = a.down ? float(a.contact_kind()) : 0.f;
        *out++ = a.radius * e->pixels_per_unit;
        Paint tip = a.tip, belly = a.belly, skin = a.skin, pocket = a.pocket;
        a.relax_coat(skin,pocket,coat_relaxation);
        if (relaxation > 0 && b.feed.tip_affinity != 1.)
            b.feed.exchange_at_partial_fill(relaxation, belly, tip, a.belly_capacity, a.tip_capacity);
        else if (relaxation > 0)
            BrushFeed::exchange(belly, tip, a.belly_capacity, a.tip_capacity, relaxation);
        for (const Paint *p : std::initializer_list<const Paint *>{&tip, &belly, &skin, &pocket}) {
            *out++ = p->amount;
            *out++ = p->amount * p->color.tracer;
        }
    }
    return n;
}
void bp_transport_stats(const Engine *e, int tool, double *out) {
    double held = 0;
    for (const Hair &a : e->brushes[tool].hairs)
        for (const Paint *p : {&a.tip, &a.belly, &a.skin, &a.pocket})
            held += double(p->amount) * p->color.tracer;
    out[0] = e->supplied_tracer;
    out[1] = e->wiped_tracer;
    out[2] = held;
    out[3] = e->deposited_tracer;
    out[4] = e->picked_tracer;
    out[5] = double(e->ridge.steps);
    out[6] = e->ridge.moved;
    out[7] = double(e->ridge.limited_donors);
}
// Effective firm indentation summed over pressing tufts at the sampled pose.
double bp_firm_overlap_mm(const Engine *e, int tool) {
    return e->brushes[tool].firm_approach * e->full_indent_um * .001;
}
void bp_contact(const Engine *e, int tool, double *out) {
    int pressing = 0, bridging = 0, immersed = 0;
    double x = 0, y = 0, xmin = 0, xmax = 0, ymin = 0, ymax = 0;
    for (const Hair &a : e->brushes[tool].hairs) {
        if (!a.down)
            continue;
        if (!a.mechanical_contact) {
            if (a.immersed_only)
                ++immersed;
            else
                ++bridging;
            continue;
        }
        if (pressing == 0) {
            xmin = xmax = a.x;
            ymin = ymax = a.y;
        }
        ++pressing;
        x += a.x;
        y += a.y;
        xmin = std::min(xmin, double(a.x));
        xmax = std::max(xmax, double(a.x));
        ymin = std::min(ymin, double(a.y));
        ymax = std::max(ymax, double(a.y));
    }
    out[0] = pressing;
    out[1] = bridging;
    out[8] = immersed;
    out[2] = pressing ? x / pressing : 0;
    out[3] = pressing ? y / pressing : 0;
    out[4] = xmin;
    out[5] = ymin;
    out[6] = xmax;
    out[7] = ymax;
}
double bp_canvas_amount(const Engine *e) {
    double total = 0;
    for (const Cell &c : e->canvas)
        total += RidgeFlow::height(c);
    return total * e->cell_area;
}
double bp_canvas_donor(const Engine *e) {
    double donor = 0;
    for (const Cell &c : e->canvas)
        donor += c.bound_tracer + RidgeFlow::upper(c) * c.pass.color.tracer +
                 RidgeFlow::lower(c) * c.exposed.color.tracer + RidgeFlow::undercoat(c)*c.buried.color.tracer;
    return donor * e->cell_area;
}
// Begin a passive observation between actions on a private replay. The first
// replay tracks all source volume, the second its original tagged constituent.
// No recorded layer observation may share this temporary tracer channel.
static int begin_origin(Engine *e, int x, int y, int w, int h, int tool, int store, int pigment_only) {
    if (e->tracking_origin || e->layers.width) return 0;
    e->surface_tiles.invalidate();
    double brush_volume=0;
    for (size_t idx=0; idx<e->brushes.size(); ++idx) {
        for (auto &hair : e->brushes[idx].hairs) {
            Paint *stores[]={&hair.tip,&hair.belly,&hair.skin,&hair.pocket};
            for (int j=0; j<4; ++j) {
                auto &paint=*stores[j];
                bool selected=int(idx)==tool && j==store;
                paint.color.tracer=selected ? (pigment_only ? paint.color.tracer : 1.f) : 0.f;
                if (selected) brush_volume+=double(paint.amount)*paint.color.tracer;
            }
            hair.lateral_in.color.tracer=0;
        }
    }
    for (int row=0; row<e->h; ++row) {
        for (int col=0; col<e->w; ++col) {
            size_t i=size_t(row)*e->w+col;
            auto &c=e->canvas[i];
            bool selected=col>=x && col<x+w && row>=y && row<y+h;
            for (auto *p : {&c.pass,&c.exposed,&c.buried})
                p->color.tracer=selected ? (pigment_only ? p->color.tracer : 1.f) : 0.f;
            c.bound_tracer=selected ? (pigment_only ? c.bound_tracer : c.bound) : 0.f;
            if (const auto &fixed=e->curing[i])
                fixed->donor=selected ? (pigment_only ? fixed->donor : fixed->bound) : 0.;
        }
    }
    e->tracking_origin=true;
    e->supplied_tracer=tool>=0 ? brush_volume : bp_canvas_donor(e);
    e->wiped_tracer=e->deposited_tracer=e->picked_tracer=0;
    return 1;
}
int bp_begin_origin(Engine *e, int x, int y, int w, int h, int pigment_only) {
    if (x<0 || y<0 || w<=0 || h<=0 || w>e->w || h>e->h || x>e->w-w || y>e->h-h) return 0;
    return begin_origin(e,x,y,w,h,-1,-1,pigment_only);
}
int bp_begin_store_origin(Engine *e, int tool, int store, int pigment_only) {
    if (tool<0 || size_t(tool)>=e->brushes.size() || store<0 || store>=4) return 0;
    return begin_origin(e,0,0,0,0,tool,store,pigment_only);
}
void bp_stats(const Engine *e, int tool, double *v) {
    const Brush &b = e->brushes[tool];
    Paint tip, skin;
    double held = 0, capacity = 0, between_hairs = 0;
    for (const Hair &a : b.hairs) {
        held += double(a.tip.amount) + a.belly.amount + a.skin.amount + a.pocket.amount;
        between_hairs += a.pocket.amount;
        capacity += double(a.tip_capacity) + a.belly_capacity;
        tip.add(a.tip.amount, a.tip.color);
        tip.add(a.skin.amount, a.skin.color);
        tip.add(a.pocket.amount, a.pocket.color);
        skin.add(a.skin.amount, a.skin.color);
        skin.add(a.pocket.amount, a.pocket.color);
    }
    Color color = optics.appearance(tip.color.parts, e->palette.get());
    v[0] = held;
    v[1] = capacity;
    v[2] = tip.amount;
    v[3] = std::lround(255 * color.r);
    v[4] = std::lround(255 * color.g);
    v[5] = std::lround(255 * color.b);
    v[6] = double(b.hairs.size());
    v[7] = std::max(e->time, e->ridge.time);
    v[8] = e->supplied;
    v[9] = e->waste;
    v[10] = e->paper_paint;
    v[11] = e->transferred_out;
    v[12] = e->transferred_in;
    Color surface = optics.appearance(skin.color.parts, e->palette.get());
    v[13] = skin.amount;
    v[14] = std::lround(255 * surface.r);
    v[15] = std::lround(255 * surface.g);
    v[16] = std::lround(255 * surface.b);
    v[17] = between_hairs;
    v[18] = e->lift_film;
    v[19] = e->interhair_print;
}
double bp_release_bead(const Engine *e) {
    return e->edge_bead;
}
void bp_release_timing(const Engine *e, double *out) {
    for (const ReleaseTiming *r : {&e->moving_film, &e->pinned_foot}) {
        *out++=r->volume;
        *out++=r->time_moment;
        *out++=r->last_ms;
        *out++=r->clearance_moment;
        *out++=r->above_surface;
        *out++=r->at_break;
    }
}
void bp_peeling_supply(const Engine *e, double *out) {
    std::copy(e->peeling_supply.begin(), e->peeling_supply.end(), out);
}
double bp_pickup_film(const Engine *e) {
    return e->pickup_film;
}
}

#include "checkpoint.hpp"
#include "studio_lens.hpp"
