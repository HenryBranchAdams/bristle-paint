// A flat brush, finite paint carried on individual hairs, and an accessible wet surface.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <vector>

namespace {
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
Color pigment(Color c) {
    return {density(c.r), density(c.g), density(c.b)};
}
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
    Color appearance(Color d) const {
        return {unit(1.02f * exp_minus(d.r) - .02f), unit(1.02f * exp_minus(d.g) - .02f),
                unit(1.02f * exp_minus(d.b) - .02f)};
    }
    Color coat(Color under, Color paint, float amount) const {
        if (amount <= 0)
            return under;
        return mix(under, appearance(paint), 1.f - exp_minus(3.9f * amount));
    }
};
const Tables optics;
struct Paint {
    float amount = 0;
    Color color{};
    void add(float q, Color c) {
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
struct Cell {
    Color base;          // Paper plus pigment already bound to it.
    Paint exposed, pass; // Earlier mobile coat and paint laid during this contact.
    float exposed_at = 0, pass_at = 0, last_touch = 0, tooth = 0, bound = 0;
    uint32_t contact = 0;
};
struct Hair {
    float u, v, radius, reach, grip, wick, flex, tip_capacity, belly_capacity, skin_capacity, skin_share,
        phase;
    float x = 0, y = 0;
    bool down = false;
    Paint belly, tip, skin; // Belly, issuing color, and a surface film picked up from the sheet.
};
struct Brush {
    float width;
    std::vector<Hair> hairs;
};
struct Pose {
    double ms, x, y, pressure, angle, lean;
};
using Observer = void (*)(double);
struct Engine {
    int w, h;
    uint32_t seed, stroke_number = 0;
    double time = 0, supplied = 0, waste = 0, paper_paint = 0, transferred_out = 0, transferred_in = 0;
    float open_seconds;
    std::vector<Cell> canvas;
    std::vector<Brush> brushes;
    Engine(int width, int height, uint32_t s, uint32_t ground, float drying)
        : w(width), h(height), seed(s), open_seconds(drying), canvas(size_t(w) * h) {
        Color paper = rgb(ground);
        for (int y = 0; y < h; ++y)
            for (int x = 0; x < w; ++x) {
                Cell &c = canvas[size_t(y) * w + x];
                float fibers = noise(x * .102f + y * .034f, y * .63f, seed + 231u);
                float pits = noise(x * .24f, y * .26f, seed + 511u);
                float speck = field(x, y, seed + 63u);
                c.tooth = .37f * fibers + .37f * pits + .26f * speck;
                float shade = (c.tooth - .50f) * .024f;
                c.base = {unit(paper.r + shade), unit(paper.g + shade), unit(paper.b + shade)};
            }
    }
    int add_brush(float width, uint32_t id) {
        Brush b{width, {}};
        int n = std::max(14, int(std::ceil(width * 1.83f)));
        b.hairs.reserve(n);
        for (int i = 0; i < n; ++i) {
            uint32_t key = hash32(seed + id * 0x9e3779b1u + uint32_t(i) * 1664525u);
            auto rnd = [&](uint32_t channel) { return random01(key + channel * 0x85ebca77u); };
            float across = (i + .12f + .76f * rnd(1)) / n;
            float tuft = noise(across * width * .16f, 1.74f, seed + id + 77u);
            float power = unit(.68f * tuft + .32f * rnd(2));
            float u = across * 2.f - 1.f;
            Hair a{};
            a.u = u;
            a.v = rnd(3) * 2.f - 1.f;
            a.radius = (.52f + .68f * rnd(4)) * std::clamp(width / 17.f, .70f, 1.0f);
            a.reach = .025f + .23f * rnd(5) + .21f * std::pow(std::abs(u), 3.f);
            // Adjacent hairs share some stiffness and capillarity, forming small tufts.
            float affinity = ease((.75f * tuft + .25f * rnd(6) - .27f) / .50f);
            a.grip = .035f + 2.7f * affinity;
            a.skin_share = .25f + .74f * affinity;
            a.wick = .30f + .62f * power;
            a.flex = .45f + 1.5f * rnd(7);
            float scale = std::clamp(std::sqrt(width / 48.f), .47f, 1.8f);
            a.tip_capacity = scale * (11.f + 21.f * rnd(8)) * (.65f + .65f * a.radius);
            a.belly_capacity = scale *
                               (30.f + 235.f * std::pow(unit(.43f * power + .57f * rnd(9)), 1.45f)) *
                               (.55f + .65f * a.radius);
            a.skin_capacity = (8.f + 24.f * affinity + 8.f * rnd(11)) * (.70f + .40f * a.radius);
            a.phase = 2.f * pi * rnd(10);
            b.hairs.push_back(a);
        }
        brushes.push_back(std::move(b));
        return int(brushes.size() - 1);
    }
    void load(int tool, Color color, float amount, float lo, float hi, bool replace, float feather) {
        for (Hair &a : brushes[tool].hairs) {
            float q = (a.u + 1.f) * .5f;
            float coverage = 1;
            if (feather > 0) {
                q += a.v * feather * .55f;
                if (lo > 0)
                    coverage *= ease((q - lo + feather) / (2 * feather));
                if (hi < 1)
                    coverage *= ease((hi - q + feather) / (2 * feather));
            } else if (q < lo || q > hi)
                continue;
            if (coverage <= 0)
                continue;
            if (replace)
                waste += a.skin.remove(a.skin.amount * coverage);
            for (int j = 0; j < 2; ++j) {
                Paint &p = j ? a.tip : a.belly;
                float capacity = j ? a.tip_capacity : a.belly_capacity;
                if (replace)
                    waste += p.remove(p.amount * coverage);
                float added = std::min(capacity - p.amount, capacity * amount * coverage);
                added = std::max(0.f, added);
                p.add(added, color);
                supplied += added;
            }
        }
    }
    void wipe(int tool, float fraction) {
        for (Hair &a : brushes[tool].hairs)
            for (Paint *p : {&a.tip, &a.belly, &a.skin})
                waste += p->remove(p->amount * fraction);
    }
    void expose(Cell &c, float t, float distance, float width) {
        bool new_contact =
            c.contact != stroke_number || distance - c.last_touch > std::max(8.f, width * .45f);
        if (new_contact) {
            if (c.pass.amount > 0) {
                c.base = optics.coat(c.base, c.exposed.color, c.exposed.amount);
                c.bound += c.exposed.amount;
                c.exposed = c.pass;
                c.exposed_at = c.pass_at;
                c.pass.amount = 0;
            }
            c.contact = stroke_number;
        }
        c.last_touch = distance;
        // Aging binds part of the lower coat in place. Its visible color remains continuous.
        if (c.exposed.amount > 0 && t > c.exposed_at) {
            float age = (t - c.exposed_at) / open_seconds;
            float mobile = age >= 12.f ? 0.f : c.exposed.amount * std::exp(-age);
            c.base = optics.coat(c.base, c.exposed.color, c.exposed.amount - mobile);
            c.bound += c.exposed.amount - mobile;
            c.exposed.amount = mobile;
            c.exposed_at = t;
        }
    }
    void touch(Hair &a, float x, float y, float travel, float contact, float distance, float width, float t,
               float skim) {
        if (travel <= .0001f)
            return;
        float cap = a.tip_capacity;
        float tip_fill = unit(a.tip.amount / cap);
        float belly_fill = unit(a.belly.amount / a.belly_capacity);
        float skin_fill = unit(a.skin.amount / a.skin_capacity);
        float fullness = unit(.68f * tip_fill + .32f * belly_fill + .65f * skin_fill);
        // A lightly rubbed, almost empty flat leaves a thinner film over neighboring fibers.
        // This is a deposit footprint. Only pigment debited from this hair can enter it.
        float radius = a.radius * (.64f + .49f * contact) * (1.f + 3.6f * skim);
        float threshold = .94f - .80f * fullness - .23f * contact;
        float release = ease((tip_fill + skin_fill) / .17f);
        float draw = a.radius * (.27f + .84f * contact) * travel;
        float wanted = draw * (.40f + .49f * fullness) * release * (1.f - .92f * skim);
        float picked = 0, from_tip = 0, from_skin = 0;
        Paint uptake;
        float skin_fraction = ease(skin_fill * 2.1f) * a.skin_share;
        int x0 = std::max(0, int(std::floor(x - radius - .5f)));
        int x1 = std::min(w - 1, int(std::floor(x + radius + .5f)));
        int y0 = std::max(0, int(std::floor(y - radius - .5f)));
        int y1 = std::min(h - 1, int(std::floor(y + radius + .5f)));
        float norm = 1.f / (pi * radius * radius * .5f + .15f);
        for (int iy = y0; iy <= y1; ++iy)
            for (int ix = x0; ix <= x1; ++ix) {
                float dx = (ix + .5f - x) / radius, dy = (iy + .5f - y) / radius;
                float shape = std::max(0.f, 1.f - dx * dx - dy * dy) * norm;
                if (shape <= 0)
                    continue;
                Cell &c = canvas[size_t(iy) * w + ix];
                expose(c, t, distance, width);
                float contact_grain = ease((c.tooth - threshold + .105f) / .21f);
                contact_grain = blend(contact_grain, .16f + .63f * c.tooth, skim);
                float demand = wanted * shape * contact_grain;
                float skin_left = std::max(0.f, a.skin.amount - from_skin);
                float tip_left = std::max(0.f, a.tip.amount - from_tip);
                float qs = std::min(skin_left, demand * skin_fraction);
                float qt = std::min(tip_left, demand - qs);
                qs += std::min(skin_left - qs, std::max(0.f, demand - qs - qt));
                // A swept hair can accumulate an external coat even with a fully loaded belly.
                float room = std::max(0.f, a.skin_capacity - skin_left + qs - picked);
                float available = c.exposed.amount;
                float take = std::min(
                    {room, available, draw * shape * a.grip * (.25f + .75f * std::min(1.f, available))});
                if (take > 0) {
                    uptake.add(take, c.exposed.color);
                    c.exposed.remove(take);
                    picked += take;
                }
                if (qt + qs > 0) {
                    c.pass.add(qt, a.tip.color);
                    c.pass.add(qs, a.skin.color);
                    c.pass_at = t;
                    from_tip += qt;
                    from_skin += qs;
                }
            }
        float laid = from_tip + from_skin;
        a.tip.remove(from_tip);
        a.skin.remove(from_skin);
        a.skin.add(picked, uptake.color);
        float seep =
            std::min({a.skin.amount, std::max(0.f, cap - a.tip.amount), .025f * travel * skin_fill});
        a.tip.add(seep, a.skin.color);
        a.skin.remove(seep);
        float feed = std::min({a.belly.amount, std::max(0.f, cap - a.tip.amount),
                               a.wick * travel * (.25f + 1.55f * belly_fill)});
        a.tip.add(feed, a.belly.color);
        a.belly.remove(feed);
        paper_paint += double(laid) - picked;
        transferred_out += laid;
        transferred_in += picked;
    }
    void sample(Brush &b, const Pose &p, float distance, float delta, float dx, float dy, float t) {
        float pressure = float(p.pressure);
        float theta = float(p.angle * pi / 180.0);
        float cs = std::cos(theta), sn = std::sin(theta);
        float swept = std::hypot(dx, dy), ux = swept > 0.0001f ? dx / swept : 0,
              uy = swept > 0.0001f ? dy / swept : 0;
        float spring = 1.f - std::exp(-std::max(.32f, delta) / 1.55f);
        // The load shared across the tuft distinguishes a depleted brush from a fresh one
        // touching the sheet with the same light pressure.
        float skim = 0.f;
        if (pressure > 0.f && pressure < .59f) {
            float total = 0, capacity = 0;
            for (const Hair &a : b.hairs) {
                total += a.tip.amount + a.belly.amount + a.skin.amount;
                capacity += a.tip_capacity + a.belly_capacity;
            }
            skim = ease((.59f - pressure) / .32f) * ease((.22f - total / capacity) / .15f);
        }
        for (Hair &a : b.hairs) {
            float force = unit((pressure + float(p.lean) * a.u * .56f - a.reach) / (1.f - a.reach));
            float splay = .56f + .51f * std::sqrt(pressure);
            float cross = a.u * b.width * .5f * splay;
            float wander =
                std::sin(distance * .071f + a.phase + 1.25f * std::sin(distance * .037f + a.u * 5.5f));
            cross += wander * (.18f + .46f * force) * std::clamp(b.width / 20.f, .25f, 1.f);
            float drift = std::sin(distance * .055f + a.phase) * (.06f + .20f * force);
            float depth = a.v * b.width * (.041f + .036f * force) + drift;
            float target_x = float(p.x) + cs * cross - sn * depth,
                  target_y = float(p.y) + sn * cross + cs * depth;
            if (pressure <= 0 || force <= 0) {
                a.down = false;
                a.x = target_x;
                a.y = target_y;
                continue;
            }
            target_x -= ux * a.flex * force;
            target_y -= uy * a.flex * force;
            float old_x = a.x, old_y = a.y;
            bool entering = !a.down;
            a.x = entering ? target_x : blend(a.x, target_x, spring);
            a.y = entering ? target_y : blend(a.y, target_y, spring);
            a.down = true;
            float travel = entering ? .62f * std::sqrt(force) : std::hypot(a.x - old_x, a.y - old_y);
            // Rotating the brush also sweeps the outer hairs. Subdivide their own tracks.
            int hops = std::max(1, int(std::ceil(travel / .78f)));
            if (entering) {
                old_x = a.x;
                old_y = a.y;
            }
            for (int i = 1; i <= hops; ++i) {
                float f = float(i) / hops;
                touch(a, blend(old_x, a.x, f), blend(old_y, a.y, f), travel / hops, std::sqrt(force),
                      distance, b.width, t, skim);
            }
        }
    }
    void stroke(int tool, const Pose *poses, int count, Observer observe = nullptr, double interval = 0) {
        Brush &b = brushes[tool];
        ++stroke_number;
        transferred_out = 0;
        transferred_in = 0;
        for (Hair &a : b.hairs)
            a.down = false;
        float distance = 0;
        sample(b, poses[0], 0, 0, 0, 0, float(time));
        double next = interval;
        if (observe)
            observe(0);
        for (int i = 1; i < count; ++i) {
            const Pose &a = poses[i - 1], &z = poses[i];
            double dx = z.x - a.x, dy = z.y - a.y;
            double turn = std::remainder(z.angle - a.angle, 360.0);
            double length = std::hypot(dx, dy);
            double sweep = length + std::abs(turn) * pi / 180.0 * b.width * .52 +
                           std::abs(z.pressure - a.pressure) * b.width * .32 +
                           std::abs(z.lean - a.lean) * b.width * .12;
            int n = std::max(1, int(std::ceil(sweep / .72)));
            for (int k = 1; k <= n; ++k) {
                double f = double(k) / n;
                Pose p{a.ms + (z.ms - a.ms) * f,
                       a.x + dx * f,
                       a.y + dy * f,
                       a.pressure + (z.pressure - a.pressure) * f,
                       a.angle + turn * f,
                       a.lean + (z.lean - a.lean) * f};
                distance += float(sweep / n);
                sample(b, p, distance, float(sweep / n), float(dx / n), float(dy / n),
                       float(time + p.ms * .001));
                if (observe && (p.ms >= next || (i == count - 1 && k == n))) {
                    observe(p.ms);
                    next = (std::floor(p.ms / interval) + 1.0) * interval;
                }
            }
        }
        time += poses[count - 1].ms * .001;
        for (Hair &a : b.hairs)
            a.down = false;
    }
    void image(uint8_t *out, int x, int y, int width, int height) const {
        auto relief = [&](int ix, int iy) {
            const Cell &c = canvas[size_t(std::clamp(iy, 0, h - 1)) * w + std::clamp(ix, 0, w - 1)];
            return 1.f - optics.exp_minus(.62f * (c.bound + c.exposed.amount + c.pass.amount));
        };
        for (int row = y; row < y + height; ++row)
            for (int col = x; col < x + width; ++col) {
                const Cell &c = canvas[size_t(row) * w + col];
                Color color = optics.coat(optics.coat(c.base, c.exposed.color, c.exposed.amount),
                                          c.pass.color, c.pass.amount);
                if (c.bound + c.exposed.amount + c.pass.amount > 0) {
                    float light = .031f * (relief(col + 1, row + 1) - relief(col - 1, row - 1));
                    color = {unit(color.r + light), unit(color.g + light), unit(color.b + light)};
                }
                for (float v : {color.r, color.g, color.b})
                    *out++ = uint8_t(std::lround(255.f * unit(v)));
            }
    }
};
} // namespace
extern "C" {
void *bp_create(int w, int h, uint32_t seed, uint32_t paper, float open_seconds) {
    try {
        return new Engine(w, h, seed, paper, open_seconds);
    } catch (...) {
        return nullptr;
    }
}
void bp_destroy(Engine *e) {
    delete e;
}
int bp_add_brush(Engine *e, float width, uint32_t seed) {
    try {
        return e->add_brush(width, seed);
    } catch (...) {
        return -1;
    }
}
void bp_load(Engine *e, int tool, uint32_t color, float amount, float lo, float hi, int replace,
             float feather) {
    e->load(tool, pigment(rgb(color)), amount, lo, hi, replace != 0, feather);
}
void bp_wipe(Engine *e, int tool, float fraction) {
    e->wipe(tool, fraction);
}
void bp_wait(Engine *e, double seconds) {
    e->time += seconds;
}
void bp_stroke(Engine *e, int tool, const Pose *points, int count) {
    e->stroke(tool, points, count);
}
void bp_observe_stroke(Engine *e, int tool, const Pose *points, int count, Observer observe,
                       double interval) {
    e->stroke(tool, points, count, observe, interval);
}
void bp_image(const Engine *e, uint8_t *out, int x, int y, int w, int h) {
    e->image(out, x, y, w, h);
}
double bp_canvas_amount(const Engine *e) {
    double total = 0;
    for (const Cell &c : e->canvas)
        total += double(c.bound) + c.exposed.amount + c.pass.amount;
    return total;
}
void bp_stats(const Engine *e, int tool, double *v) {
    const Brush &b = e->brushes[tool];
    Paint tip, skin;
    double held = 0, capacity = 0;
    for (const Hair &a : b.hairs) {
        held += double(a.tip.amount) + a.belly.amount + a.skin.amount;
        capacity += double(a.tip_capacity) + a.belly_capacity;
        tip.add(a.tip.amount, a.tip.color);
        tip.add(a.skin.amount, a.skin.color);
        skin.add(a.skin.amount, a.skin.color);
    }
    Color color = optics.appearance(tip.color);
    v[0] = held;
    v[1] = capacity;
    v[2] = tip.amount;
    v[3] = std::lround(255 * color.r);
    v[4] = std::lround(255 * color.g);
    v[5] = std::lround(255 * color.b);
    v[6] = double(b.hairs.size());
    v[7] = e->time;
    v[8] = e->supplied;
    v[9] = e->waste;
    v[10] = e->paper_paint;
    v[11] = e->transferred_out;
    v[12] = e->transferred_in;
    Color surface = optics.appearance(skin.color);
    v[13] = skin.amount;
    v[14] = std::lround(255 * surface.r);
    v[15] = std::lround(255 * surface.g);
    v[16] = std::lround(255 * surface.b);
}
}
