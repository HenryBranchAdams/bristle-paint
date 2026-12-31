// A tap drives plugs through the wet brush. The discretization along
// the ferrule is in physical units, independent of the drawing grid.
// Use SI for free flight and momentum, panel units for the ledger.
static constexpr float oil_density = 1380;
struct Ejection {
    float length = 0, speed = 0, peak = 0;
};
float shear_viscosity(float rate) const {
    return viscosity / std::pow(1 + sq(.062f * rate), .39f);
}
// An unsteady capillary with a half-sine acceleration pulse, a Bingham
// threshold and the same high-rate thinning as wet contact. In the
// Newtonian sliding limit the drag is 32 mu u/(rho D^2). Compare
// Champougny et al. (arXiv:2311.11377), single-pore experiment.
// Keep the instantaneous viscous term implicit even for microscopic D.
Ejection empty_pore(float d, float length, float yield, float speed, float seconds) const {
    Ejection out;
    if (speed <= 0 || length <= 0)
        return out;
    float sigma = tension * 1.e-6f;
    float peak = .5f * pi * speed / seconds;
    float threshold = 4 * (yield + sigma / length) / (oil_density * d);
    if (peak <= threshold)
        return out;
    float u = 0, impulse = 0;
    constexpr int n = 48;
    float dt = seconds / n;
    for (int k = 0; k < n; ++k) {
        float a = peak * std::sin((k + .5f) * (pi / n)) - threshold;
        float rate = 32 * shear_viscosity(8 * u / d) / (oil_density * d * d);
        float response = -std::expm1(-rate * dt);
        float du = (a / rate - u) * response;
        u = std::max(0.f, u + du);
        float dl = std::min(length - out.length, u * dt);
        impulse += dl * u;
        out.peak = std::max(out.peak, u);
        out.length += dl;
        if (out.length >= length)
            break;
    }
    // The packet must pull away against an entire perimeter.
    if (out.length * peak * oil_density * d <= 4 * sigma)
        return {};
    out.speed = impulse / out.length;
    return out;
}
struct Rain {
    V2 offset{};   // metres
    V3 velocity{}; // +z points towards the table
    float time = 0;
};
static Rain flight(float height, V3 velocity, float diameter) {
    // Schiller-Naumann drag on nearly spherical drops. Integrate the
    // velocity analytically within each short piece of the descent.
    Rain f{{}, velocity, 0};
    constexpr float g = 9.81f, air = 1.2f;
    float z = 0;
    for (int k = 0; k < 96 && z < height; k++) {
        float speed = std::sqrt(dot(f.velocity, f.velocity));
        float re = std::max(.001f, speed * diameter * air / 1.82e-5f);
        float drag = re < 1e3f ? 24 * (1 + .15f * std::pow(re, .687f)) / re : .44f;
        float a = .75f * drag * air * speed / (diameter * oil_density);
        float dz = std::min(height - z, height * (1.f / 24));
        float vz = f.velocity.z;
        float dt = 2 * dz / (vz + std::sqrt(vz * vz + 2 * g * dz));
        float e = std::exp(-a * dt);
        float tau = -std::expm1(-a * dt) / a;
        float down = vz * tau + g * (a * dt < .015f ? .5f * dt * dt * (1 - a * dt / 3) : (dt - tau) / a);
        z += down;
        f.time += dt;
        f.offset = f.offset + V2{f.velocity.x, f.velocity.y} * tau;
        f.velocity = f.velocity * e + V3{0, 0, g * tau};
    }
    return f;
}
float sample_height(V2 p) const {
    float x = std::clamp(p.x - .5f, 0.f, float(w - 1));
    float y = std::clamp(p.y - .5f, 0.f, float(h - 1));
    auto row = [&](int j) {
        int i = int(x);
        return mix(bed[j * w + i].height(), bed[j * w + std::min(i + 1, w - 1)].height(), x - i);
    };
    return mix(row(int(y)), row(std::min(h - 1, int(y) + 1)), y - int(y));
}
void impact(V2 center, V3 velocity, const Oil &drop) {
    float metres = pitch * 1.e-6f;
    float diameter = std::cbrt(drop.h() * metres * metres * (6.e-6f / pi));
    float cells = diameter / metres;
    float reach = 5 * cells + 2;
    if (center.x + reach <= 0 || center.x - reach >= w || center.y + reach <= 0 || center.y - reach >= h) {
        missed += drop.h();
        return;
    }
    float ground = sample_height(center);
    Impact sim(cells);
    auto sample = [&](V2 delta) { return (sample_height(center + delta) - ground) * 1.e-6f / diameter; };
    sim.run(diameter, velocity, oil_density, viscosity, drop.strength() * (1 - thixotropy), tension * 1.e-6f,
            sample);
    double lost = 0, total = 0;
    std::vector<int> received;
    // Integrate the B-spline over each finite volume. Summing these
    // weights telescopes to one, even for subpixel drops.
    float spacing = sim.spacing;
    float radius = .5f + 1.5f * spacing;
    auto cdf = [](float x) {
        float d = std::abs(x);
        if (d < .5f)
            return .5f + x * (.75f - x * x / 3);
        float u = std::max(0.f, 1.5f - d);
        float t = u * u * u / 6;
        return x < 0 ? t : 1 - t;
    };
    auto kernel = [&](float v) { return cdf((v + .5f) / spacing) - cdf((v - .5f) / spacing); };
    for (int k : sim.active) {
        const auto &g = sim.grid[k];
        V2 c = center + sim.position(k) - V2{.5f, .5f};
        V2 motion = g.motion * sim.spacing;
        for (int y = int(std::ceil(c.y - radius)); y <= int(c.y + radius); ++y) {
            float sy = kernel(c.y - y);
            for (int x = int(std::ceil(c.x - radius)); x <= int(c.x + radius); ++x) {
                float q = sy * g.h * kernel(c.x - x);
                if (q <= 0)
                    continue;
                total += q;
                if (x < 0 || x >= w || y < 0 || y >= h) {
                    lost += q;
                    continue;
                }
                int i = y * w + x;
                touch(i);
                auto &a = active[map[i]];
                if (a.area == 0)
                    received.push_back(i);
                a.area += q;
                a.out[0] += motion.x * q;
                a.out[1] += motion.y * q;
            }
        }
    }
    if (total <= 0) {
        missed += drop.h();
        return;
    }
    missed += lost * drop.h() / total;
    std::vector<int> shifted;
    float dynamic = oil_density * dot(velocity, velocity);
    for (int i : received) {
        auto &c = bed[i];
        if (c.wet() <= 0)
            continue;
        auto &a = active[map[i]];
        float drive = clamp((dynamic - resistance(c)) / (dynamic + 680));
        V2 travel = V2{a.out[0], a.out[1]} * (drive / a.area);
        float length = travel.norm();
        if (length < .02f)
            continue;
        float depth = std::min(c.wet(), drop.h() * float(a.area / total));
        travel = travel * std::min(.26f, depth / (length * pitch) * .26f);
        float x = std::clamp(float(i % w) + travel.x, 0.f, float(w - 1));
        float y = std::clamp(float(i / w) + travel.y, 0.f, float(h - 1));
        Oil displaced = c.strip(store, depth * drive * .38f);
        for (int row = 0; row < 2; ++row)
            for (int col = 0; col < 2; ++col) {
                float q = (col ? x - int(x) : 1 - (x - int(x))) * (row ? y - int(y) : 1 - (y - int(y)));
                if (q <= 0)
                    continue;
                int j = int(x) + col + (int(y) + row) * w;
                if (i != j)
                    moved += q * displaced.h();
                touch(j);
                auto &v = active[map[j]].incoming;
                if (v.h() == 0)
                    shifted.push_back(j);
                v.add(displaced, q);
            }
    }
    for (int i : shifted) {
        auto &v = active[map[i]].incoming;
        auto &c = bed[i];
        c.open(store, stroke);
        c.top.add(v);
        c.last_shear = elapsed;
        v = {};
    }
    for (int i : received) {
        auto &c = bed[i];
        auto &v = active[map[i]];
        if (c.mark == stroke && c.top.h() > 2)
            c.mark = 0;
        c.open(store, stroke);
        c.top.add(drop, float(v.area / total));
        c.last_shear = elapsed;
        v.out[0] = v.out[1] = v.area = 0;
    }
}

void settle_spray(float interval, int steps) {
    elapsed += interval;
    if (steps > 0) {
        size_t size = active.size();
        for (size_t k = 0; k < size; ++k) {
            int side[4];
            neighbors(active[k].index, side);
            for (int i : side)
                touch(i);
        }
        if (grind > 0)
            flocs(hash(seed + 35213u * stroke));
        relax(1 + (steps - 1) / 6, .16f, true);
        elapsed += .16;
    }
    if (grind > 0)
        aggregate();
    clear_active();
}
int flick(int index, V2 aim, float mm, float speed, float ms, float angle, float tilt, float spread,
          int steps, Panel *tile) {
    auto &b = use(index);
    begin_pull(b);
    if (tile) {
        tile->elapsed = elapsed;
        tile->begin_pull(tile->brushes[index]);
    }
    const float seconds = ms * .001f, height = mm * .001f;
    float finish = seconds;
    float sigma = tension * 1e-6f;
    float metres = pitch * 1.e-6f, unit = pitch * pitch * 1e-18f;
    float width = metres * b.width;
    int n = b.columns, m = std::clamp(int(std::round(width / .00033f)), 1, 16384);
    float A = angle * pi / 180, T = tilt * pi / 180, S = spread * pi / 180;
    V2 along{std::cos(A), std::sin(A)}, cross{-along.y, along.x};
    uint32_t key = hash(b.seed + stroke * 83771u);
    struct Incoming {
        V2 point;
        V3 velocity;
        Oil load;
        float time;
    };
    std::vector<Incoming> drops;
    // Integrate the available charge over a physical interval. Adjacent
    // outlets draw from adjacent, possibly overlapping, tine intervals.
    std::vector<float> available(n);
    std::vector<float> released(tile ? b.tips.size() : 0);
    for (int row = 0; row < b.lanes; row++) {
        Tine *tips = b.tips.data() + row * n;
        for (int i = 0; i < n; i++) {
            const auto &a = tips[i];
            available[i] = a.core.h() + a.foot.h() + a.bead.h();
        }
        for (int j = 0; j < m; j++) {
            int start = j * n, end = start + n, first = start / m, last = (end - 1) / m;
            auto share = [&](int i) {
                return available[i] * (float(std::min(end, (i + 1) * m) - std::max(start, i * m)) / m);
            };
            float charge = 0, yield = 0;
            for (int i = first; i <= last; i++) {
                float q = share(i);
                charge += q;
                const auto &a = tips[i];
                const Oil &oil =
                    a.foot.h() > 0
                        ? a.foot
                        : (a.bead.h() > 0 ? a.bead
                                          : (a.core.packets.empty() ? a.core.root : a.core.packets.back()));
                yield += q * oil.strength();
            }
            if (charge <= 0)
                continue;
            yield = yield / charge * (1 - .78f * thixotropy);
            uint32_t k = hash(key + uint32_t(j + row * m) * 5723831u);
            auto rand = [&]() {
                k += 0x9e3779b9u;
                return random_signed(k);
            };
            auto bell = [&]() {
                float u = rand(), v = rand(), w = rand();
                return u + v + w;
            };
            float span = width / m;
            float x = (j + .5f + .38f * rand()) * span - .5f * width;
            float depth = (row + .5f + .4f * rand()) / b.lanes - .5f;
            float front = depth * std::min(.27f * width, .004f);
            // A thicker charge bridges more hairs at the outlet.
            float d = std::clamp((345.e-6f + 116.e-6f * bell()) *
                                     std::sqrt(clamp(charge * unit / (span * 1.04e-6f))),
                                 56.e-6f, 750.e-6f);
            float area = pi * .25f * d * d;
            float length = std::min(.015f, charge * unit / area);
            auto stream = empty_pore(d, length, yield, speed * std::max(.38f, 1 + .17f * bell()), seconds);
            if (stream.length <= 0)
                continue;
            float fraction = clamp(area * stream.length / (charge * unit));
            Oil load;
            for (int i = first; i <= last; i++) {
                float q = fraction * share(i);
                auto &a = tips[i];
                Oil blob = a.foot.take(q);
                blob.add(a.bead.take(q - blob.h()));
                blob.add(a.core.take(q - blob.h()));
                if (tile)
                    released[row * n + i] += blob.h();
                load.add(blob);
            }
            if (load.h() <= 0)
                continue;
            // A head outruns its tail for roughly a capillary time. Use
            // the aspect ratio of the stretched thread to estimate the
            // number of Rayleigh-Plateau wavelengths that fit on it.
            float tc = std::sqrt(oil_density * .125f * d * d * d / sigma);
            float strain = std::max(0.f, stream.peak - stream.speed);
            float ell = stream.length + strain * std::min(3 * tc, height / stream.speed);
            float diameter = d * std::sqrt(stream.length / ell);
            float aspect = ell / diameter;
            float Oh = shear_viscosity(8 * stream.speed / d) / std::sqrt(oil_density * sigma * d);
            int parts = std::clamp(int(std::floor(.98f + aspect / (4.51f * (1 + 2 * Oh)))), 1, 24);
            float theta = std::clamp(T + S * bell(), -1.42f, 1.42f);
            float phi = std::clamp(S * bell(), -1.36f, 1.36f);
            float initial = load.h();
            for (int a = 0; a < parts; a++) {
                // A larger leading drop followed by finer satellites
                // thrown as the elastic tip straightens.
                float share = a == 0 ? .50f + .26f * rand() : 1.f / (parts - a);
                Oil drop = load.take(a + 1 == parts ? load.h() : load.h() * share);
                if (drop.h() <= 0)
                    continue;
                float behind = 1 - (drop.h() + load.h()) / initial;
                float speed0 = stream.speed * (1 - .57f * behind);
                float launch = std::clamp(theta + S * behind * (.57f + .16f * rand()), -1.46f, 1.46f);
                float lateral = std::clamp(phi + .21f * S * behind * rand(), -1.40f, 1.40f);
                float cs = speed0 * std::cos(lateral);
                V2 side = along * (std::sin(launch) * cs) + cross * (std::sin(lateral) * speed0);
                float size = std::cbrt(drop.h() * unit * (6 / pi));
                auto f = flight(height, {side.x, side.y, std::cos(launch) * cs}, size);
                V2 center = aim + (cross * x + along * front + f.offset) * (1 / metres);
                finish = std::max(finish, seconds + f.time);
                drops.push_back({center, f.velocity, drop, f.time + seconds * behind});
            }
        }
    }
    std::stable_sort(drops.begin(), drops.end(),
                     [](const Incoming &a, const Incoming &b) { return a.time < b.time; });
    for (auto &d : drops) {
        impact(d.point, d.velocity, d.load);
        if (tile) {
            // Both grids see the same flight but resolve their own impact.
            float ratio = pitch / tile->pitch;
            Oil finer;
            finer.add(d.load, ratio * ratio);
            tile->impact(d.point * ratio - V2{float(tile->origin_x), float(tile->origin_y)}, d.velocity,
                         finer);
        }
    }
    settle_spray(finish, steps);
    if (tile) {
        tile->settle_spray(finish, steps);
        if (!drops.empty()) {
            // Share the pilot flight. Debit only the projected ejection from
            // each local reservoir, retaining its own pickups and deformation.
            auto &fine = tile->brushes[index];
            Boundary boundary(b, fine);
            for (size_t i = 0; i < fine.tips.size(); ++i) {
                const auto &link = boundary.links[i];
                float q = link.f * released[link.x] + link.g * released[link.y];
                auto &a = fine.tips[i];
                q -= a.foot.take(q).h();
                q -= a.bead.take(q).h();
                a.core.take(q);
            }
        }
    }
    return int(drops.size());
}
