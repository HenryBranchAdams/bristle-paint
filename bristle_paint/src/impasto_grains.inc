// A resolved paste still contains a finite population of aggregates.
// Sample segregation during the last separation of the meniscus. Work
// in material space on the freshly deposited stratum. Each event moves
// a single constituent, displacing vehicle in the opposite direction.
// Subsequent lifts, flow and scraping carry the resulting composition.
//
// Sizes are effective aggregate sizes, not crystallite measurements.
// The paint-equivalent concentration includes a notional 25% solids
// volume. This fraction sets both packet count and excluded volume.
static constexpr float solids = .25f;
// Relative effective clump diameters. Narrower distributions for fine
// precipitates, broader for earths, lakes and ground glassy particles.
// These are dispersion parameters, not measurements of the tube paints.
// The order here matches TUBES in pigments.py, then the studio palette.
static float grade(int component) {
    constexpr float historical[20] = {.83f,  1.10f, .79f, .48f, .58f,  .94f,  1.02f, 1.08f, 1.13f, .87f,
                                      1.04f, .44f,  .62f, .73f, 1.07f, 1.19f, .89f,  .86f,  .58f,  .67f};
    constexpr float studio[5] = {.75f, .81f, .92f, 1.12f, .67f};
    if constexpr (pigments == 20)
        return historical[component - 2];
    if (component == Oil::size - 1)
        return .89f;
    return studio[component - 2];
}
static void cluster(Oil &a, Oil &b, int k, float q, float displace = .69f) {
    // q is a fraction of this colorant. Most of the displaced vehicle
    // escapes back to the source. A protruding cluster retains the rest.
    float rock = solids * (a.v[k] * q);
    float fluid = std::max(0.f, b.h() - solids * b.colorant());
    float backflow = std::min(fluid, displace * rock);
    float dh = rock - backflow;
    float strength = std::min(a.v[1], rock * a.strength() * 1.36f);
    a.v[0] -= dh;
    b.v[0] += dh;
    a.v[1] -= strength;
    b.v[1] += strength;
    auto slide = [&](int i) {
        float m = a.v[i] * q;
        a.v[i] -= m;
        b.v[i] += m;
    };
    if constexpr (pigments == 14) {
        if (k == Oil::size - 1)
            for (int i = 7; i < Oil::size - 1; i++)
                slide(i);
    }
    slide(k);
}
void aggregate() {
    const float packet = (pi / 6) * grind * sq(grind / pitch) / solids;
    uint32_t salt = hash(seed + 35213u * stroke);
    for (auto &node : active) {
        int i = node.index;
        if (bed[i].mark != stroke || bed[i].top.h() < .1f)
            continue;
        Oil &a = bed[i].top;
        uint32_t rng = hash(salt + global(i));
        int dx[8] = {-1, 0, 1, 1, 1, 0, -1, -1}, dy[8] = {-1, -1, -1, 0, 1, 1, 1, 0};
        int x = i % w + dx[rng & 7], y = i / w + dy[rng & 7];
        if (x < 0 || x >= w || y < 0 || y >= h)
            continue;
        int j = y * w + x;
        Oil &b = bed[j].top;
        if (bed[j].mark != stroke || b.h() < .1f)
            continue;
        // One Bernoulli variate stands for the fluctuation of a packet
        // population. Moving f*B with probability A/(A+B) and -f*A
        // otherwise has zero mean and variance f^2*A*B. Truncate f to
        // keep the continuous fraction positive even in a thin scumble.
        auto exchange = [&](int k) {
            float u = a.v[k], v = b.v[k];
            if (u <= 0 || v <= 0)
                return;
            uint32_t key = hash(rng + uint32_t(k) * 29347);
            float var = (key & 255) < 12 ? .91f : .144f;
            float d = grade(k);
            float f = std::min(.76f, std::sqrt(var * packet * d * d * d / (u + v)));
            if ((key >> 8) * 0x1p-24f * (u + v) < u)
                cluster(b, a, k, f);
            else
                cluster(a, b, k, f);
        };
        float h0 = a.h();
        for (int k = 2; k < 2 + Oil::tubes; k++)
            exchange(k);
        if constexpr (pigments == 14)
            exchange(Oil::size - 1);
        moved += std::abs(a.h() - h0);
    }
}

// A tail of larger flocs is resolved as individual volumes. Recruit a
// single pigment from the film around each nucleus. The sediment takes
// up space in the surface coat, with a little of the surrounding paste
// caught in it. It has its own optical depth and can be lifted later.
// The volume fraction per octave and size cutoff are artistic estimates.
struct Floc {
    int index;
    float available, cap;
};
void flocs(uint32_t salt) {
    std::vector<Floc> disk;
    for (int octave = 0; octave < 4; ++octave) {
        float d = grind * (1.67f * (1 << octave));
        if (d > 140.f || d < pitch * .84f)
            continue;
        float spacing = (2.54f + .41f * octave * octave) * d / pitch;
        float inv = 1 / spacing;
        uint32_t seed = hash(salt + uint32_t(619 * octave));
        for (auto &node : active) {
            int i = node.index;
            Site &site = bed[i];
            if (site.mark != stroke || site.top.h() < 1)
                continue;
            int x = i % w, y = i / w;
            int col = int((origin_x + x + .5f) * inv), row = int((origin_y + y + .5f) * inv);
            uint32_t key = hash(seed + col + uint32_t(row) * 0x2aa922fbu);
            float cx = (col + .5f + .45f * random_signed(key)) * spacing - origin_x;
            float cy = (row + .5f + .45f * random_signed(key + 1)) * spacing - origin_y;
            if (cx < 0 || cy < 0 || int(cx) != x || int(cy) != y)
                continue;
            float amplitude = .5f + .5f * random_signed(key + 2);
            float diameter = d * (.66f + .7f * amplitude);
            if (site.top.h() < diameter * .27f || diameter < .75f * pitch)
                continue;
            // Sample the colorant of this packet in proportion to the
            // paint available at the nucleation site.
            float portion = site.top.colorant() * (.5f + .5f * random_signed(key + 3));
            if (portion < 1e-7f)
                continue;
            int pigment = 2;
            for (; pigment < 2 + Oil::tubes; ++pigment)
                if ((portion -= site.top.v[pigment]) <= 0)
                    break;
            if (pigment == 2 + Oil::tubes) {
                if constexpr (pigments == 20)
                    continue;
                else
                    pigment = Oil::size - 1;
            }
            // Independent thinning avoids a regular field of inclusions.
            // The tail is patchy. Grains several times larger than the
            // characteristic clump diameter become increasingly rare.
            float size = grade(pigment);
            float px = (origin_x + x) * pitch, py = (origin_y + y) * pitch;
            float density = .71f + .58f * field(px / 374, py / 459, seed + 37) +
                            .41f * field(px / 119, py / 108, seed + 33);
            float chance = density * size / (1 + sq(diameter / (6.05f * grind * size)));
            if (.5f + .5f * random_signed(key + 7) > chance)
                continue;
            float reach = std::min(96.f, 1.63f * diameter / pitch);
            float lens = std::max(.86f, .68f * diameter / pitch);
            float angle = pi * random_signed(key + 5);
            float ax = std::sin(angle), ay = std::cos(angle);
            float aspect = 1.48f + .37f * random_signed(key + 6);
            auto shape = [&](float u, float v) {
                float p = u * ax + v * ay, t = u * ay - v * ax;
                float a = sq(p) / aspect + sq(t) * aspect;
                float b = 1.7f * sq(p + .64f) + 2.2f * sq(t - .22f);
                float c = 1.8f * sq(p - .5f) + 3.7f * sq(t + .28f);
                return std::max(0.f, 1 - std::min({a, b, c}));
            };
            int r = int(std::ceil(reach));
            float supply = 0, cap = 0;
            disk.clear();
            for (int j = std::max(0, y - r); j <= std::min(h - 1, y + r); j++)
                for (int k = std::max(0, x - r); k <= std::min(w - 1, x + r); k++) {
                    int id = j * w + k;
                    const auto &b = bed[id];
                    if (b.mark != stroke || b.top.h() < .1f)
                        continue;
                    float d2 = sq(k + .5f - cx) + sq(j + .5f - cy);
                    if (d2 > sq(reach))
                        continue;
                    float u = (1 - d2 / sq(reach)) * std::min(1.f, diameter / b.top.h());
                    float v = shape((k + .5f - cx) / lens, (j + .5f - cy) / lens);
                    v *= .8f + .39f * random_signed(key + global(id) * 7919u);
                    supply += u * b.top.v[pigment];
                    cap += v;
                    disk.push_back({id, u, v});
                }
            if (supply < .001f || cap <= 0)
                continue;
            Oil rock;
            float volume = .285f * (pi / 6) * diameter * sq(diameter / pitch);
            float f = std::min(.54f, volume / (solids * supply));
            for (auto &c : disk) {
                auto &paint = bed[c.index].top;
                float take = f * c.available;
                c.available *= paint.v[pigment] / supply;
                cluster(paint, rock, pigment, take, 0);
            }
            moved += rock.h();
            float submersion = .5f + .5f * random_signed(key + 4);
            float immersion = .75f + sq(submersion) * 6.3f;
            float sink = .5f + .43f * std::sqrt(submersion);
            Oil returnFlow;
            for (auto &c : disk)
                if (c.cap > 0) {
                    Site &b = bed[c.index];
                    Oil layer;
                    layer.add(rock, c.cap / cap);
                    returnFlow.add(b.top.take(sink * layer.h()));
                    layer.add(b.top.take(layer.h() * immersion));
                    if (layer.h() > 1 && b.top.h() > 1) {
                        b.mark = 0;
                        b.open(store, stroke);
                    }
                    b.top.add(layer);
                }
            moved += returnFlow.h();
            for (auto &c : disk)
                if (c.available > 0)
                    bed[c.index].top.add(returnFlow, c.available);
        }
    }
}
