// Surface tension drives an arrested thin film. Work only along the
// contacted strip, not the full bounding box of a long diagonal stroke.
// Directed transfers are gathered before any incoming paint is applied.
struct Node {
    int index;
    float pressure;
    float out[4];
    Oil incoming;
    float pressure_load = 0, area = 0, clearance = 0, excluded = 0;
    float when = 0;
    int ribbon = -1;
    float last_touch = 0, passage = 0, shaped = 0;
    int tine = -1;
    size_t exposure = SIZE_MAX;
};
Worklist<Node> active;
Worklist<Oil> streaks;
ContactIndex map;
float travel_clock = 0, revisit_distance = 0;
void touch(int i) {
    if (map[i] < 0) {
        map.put(i, int(active.size()));
        active.push_back({i, 0, {}, {}});
    }
    active[map[i]].when = stroke_time;
    active[map[i]].last_touch = travel_clock;
}
void clear_active() {
    dirty = {};
    for (const auto &n : active) {
        dirty.include(n.index % w, n.index / w);
        map.erase(n.index);
    }
    active.clear();
    streaks.clear();
    accessible.clear();
    if (accessible.capacity() > 4194304)
        accessible.shrink_to_fit();
    cool();
}
void neighbors(int i, int *j) const {
    j[0] = i % w == 0 ? i : i - 1;
    j[1] = i % w == w - 1 ? i : i + 1;
    j[2] = i < w ? i : i - w;
    j[3] = i >= w * (h - 1) ? i : i + w;
}
// Resolve the pressurized film between bristles at a physical length,
// independent of sample pitch. Model the load carried by each cell as
// an elastic pressure k*h, with oil escaping through neighbouring pores.
// For one axis: (I - div D grad k) u = deposited u. Column sums are 1.
// The same positive inverse transports thickness and every pigment.
void sole(Brush &b) {
    float radius = std::min(192.f, b.width * pitch * .115f);
    for (auto &n : active) {
        auto &c = bed[n.index];
        n.out[0] = 0;
        n.out[1] = 1;
        if (c.mark != stroke || c.top.h() <= 0)
            continue;
        float h = c.top.h();
        float f = clamp(n.pressure_load);
        float clearance = n.area > 0 ? n.clearance / n.area : c.height() - h;
        float height = c.height() - clearance;
        float length = std::sqrt(1.f / (1 + c.top.strength() / 920.f));
        float support = (14 + .82f * h) * (.55f + .68f * f) * length;
        if (b.head == Head::mop)
            support *= 1.6f;
        if (b.head == Head::scumble)
            support *= .49f;
        n.out[0] = std::min(radius, support);
        n.out[1] = std::clamp(1 + (.24f + 1.04f * f) * (height - .43f * h) / (58 + h) + .24f * f, .35f, 2.6f);
    }
    int order = stroke % 2;
    for (int axis = 0; axis < 2; axis++) {
        bool horizontal = axis == order;
        int step = horizontal ? 1 : w;
        auto left = [&](int i) { return horizontal && i % w == 0 ? -1 : i - step; };
        auto right = [&](int i) { return horizontal && i % w == w - 1 ? -1 : i + step; };
        auto exists = [&](int i) { return i >= 0 && i < w * h && map[i] >= 0; };
        // Extrapolate each contact by one meniscus radius. Only the
        // boundary of the mark needs extra storage.
        int count = int(active.size());
        for (int m = 0; m < count; ++m) {
            int i = active[m].index;
            float length = active[m].out[0] - pitch;
            if (length <= .54f * pitch)
                continue;
            for (int s : {-1, 1}) {
                float length2 = length;
                int j = s < 0 ? left(i) : right(i);
                for (; j >= 0 && j < w * h && length2 > .54f * pitch;
                     j = s < 0 ? left(j) : right(j), length2 -= pitch) {
                    if (!exists(j)) {
                        touch(j);
                        active[map[j]].out[1] = 1;
                    }
                    auto &t = active[map[j]];
                    if (t.out[0] >= length2)
                        break;
                    t.out[0] = length2;
                }
            }
        }
        for (auto &first : active) {
            if (exists(left(first.index)))
                continue;
            int i = first.index;
            float d0 = 0, k0 = 0, c0 = 0;
            Oil previous;
            while (true) {
                auto &n = active[map[i]];
                int j = right(i);
                float d1 = 0, k1 = 0;
                float k = n.out[1];
                if (exists(j)) {
                    auto &t = active[map[j]];
                    k1 = t.out[1];
                    float extent = .5f * (n.out[0] + t.out[0]);
                    d1 = sq(std::min(90.f, extent / pitch));
                }
                float f = 1 / (1 + (d0 + d1) * k - d0 * k0 * c0);
                n.out[2] = c0 = d1 * k1 * f;
                auto &c = bed[i];
                if (c.mark == stroke)
                    n.incoming.add(c.top, f);
                n.incoming.add(previous, f * d0 * k0);
                previous = n.incoming;
                if (!exists(j))
                    break;
                i = j;
                d0 = d1;
                k0 = k;
            }
            Oil next;
            while (true) {
                auto &n = active[map[i]];
                n.incoming.add(next, n.out[2]);
                if (n.incoming.h() > 0) {
                    auto &c = bed[i];
                    c.open(store, stroke);
                    moved += std::max(0.f, n.incoming.h() - c.top.h());
                    c.top = n.incoming;
                }
                next = n.incoming;
                n.incoming = {};
                if (i == first.index)
                    break;
                i = left(i);
            }
        }
    }
}

// The rapid recoil on lifting a loaded brush precedes capillary
// levelling. A thick, just sheared paste stores compressive stress.
// Model its brief pressure impulse as a nonlinear slope-dependent
// mobility. The reach of the impulse is proportional to the disturbed
// depth. It falls to zero beyond the contact line. All constants in
// this closure are estimates.
//
// q[i] crosses face i from left to right. Use the *relaxed* slope
//   d = z[i]-z[i+1]+q[i-1]-2 q[i]+q[i+1]
// in the constitutive law q=l^2 d^3/(d^2+s^2). Newton's method is a
// tridiagonal solve with positive diagonal margin at every iteration.
// q may cross many cells. Sweep each connected stream in flow order,
// taking the outer skin first before drawing on continued influx.
struct Release {
    int index;
    float z, length, resistance, slope, gain, threshold;
    float flux, c, f;
};
// Move the outside lamella faster than the interior. Integrating a
// no-slip parabolic profile over the outer fraction x of the layer
// gives a share (3x-x^3)/2. Retain depth ordering when a parcel goes
// through several cells. A pigment which was hidden can emerge again.
struct Parcel {
    Oil skin, under;
    float h() const { return skin.h() + under.h(); }
    void add(const Parcel &other) {
        skin.add(other.skin);
        under.add(other.under);
    }
    Parcel take(float q) {
        if (q >= h()) {
            Parcel temp = *this;
            *this = {};
            return temp;
        }
        float f = q / h();
        return {skin.take(skin.h() * f), under.take(under.h() * f)};
    }
};
Parcel entrain(Site &c, float q) {
    float wet = c.wet();
    if (wet <= 0 || q <= 0)
        return {};
    q = std::min(wet, q);
    float moving = std::min(wet, std::max(q * 1.5f, .49f * wet));
    float x = std::min(1.f, c.top.h() / moving);
    float skin = q * x * (1.5f - .5f * x * x);
    Oil a = c.top.take(skin);
    Oil b = c.strip(store, q - a.h(), true);
    if (!a.h())
        std::swap(a, b);
    return {a, b};
}
void receive(Site &c, Parcel &parcel) {
    if (parcel.h() <= 0)
        return;
    c.open(store, stroke);
    if (parcel.under.h() > .8f && c.top.h() + parcel.skin.h() > 1.4f) {
        if (c.head && store[c.head].h() < 8) {
            store.add(c.head, parcel.under);
        } else {
            c.head = store.push(c.head, parcel.under);
            if (!c.base)
                c.base = c.head;
        }
        c.buried = store[c.head].depth;
    } else
        c.top.add(parcel.under);
    c.top.add(parcel.skin);
}
void sweep_run(std::vector<Release> &run, int dir, std::vector<Parcel> &flow) {
    int m = int(run.size()) - 1;
    flow.clear();
    size_t head = 0;
    double total = 0;
    for (int i = dir < 0 ? m : 0; i >= 0 && i <= m; i += dir) {
        float q = dir < 0 ? (i ? -run[i - 1].flux : 0) : run[i].flux;
        if (q < .001f)
            q = 0;
        if (!q && head == flow.size())
            continue;
        auto &c = bed[run[i].index];
        if (q > 0) {
            auto a = entrain(c, std::max(float(q - total), std::min(q, .6f * c.wet())));
            total += a.h();
            if (a.h() > 0)
                flow.push_back(a);
        }
        Parcel landing;
        while (head < flow.size()) {
            float drop = q > 0 ? float(total - q) : flow[head].h();
            if (drop <= 0)
                break;
            auto &a = flow[head];
            if (drop >= a.h()) {
                total -= a.h();
                landing.add(a);
                ++head;
            } else {
                auto part = a.take(drop);
                landing.add(part);
                total -= part.h();
                break;
            }
        }
        if (head == flow.size())
            total = 0;
        receive(c, landing);
        moved += total;
    }
}
void recoil(int iterations) {
    std::vector<Release> run;
    std::vector<Parcel> flow;
    for (int axis = 0; axis < 2; ++axis) {
        bool horizontal = axis == int(stroke & 1);
        int step = horizontal ? 1 : w;
        auto left = [&](int i) { return horizontal && i % w == 0 ? -1 : i - step; };
        auto right = [&](int i) { return horizontal && i % w == w - 1 ? -1 : i + step; };
        auto exists = [&](int i) { return i >= 0 && i < w * h && map[i] >= 0; };
        size_t count = active.size();
        for (auto &n : active) {
            auto &c = bed[n.index];
            float h = c.wet();
            float f = std::sqrt(1 / (1 + c.strength(store) / 800.f));
            float length = h > 0 ? (.23f * std::min(h, 850.f) + 9) * f : 0;
            // The portion already drawn out by the rising tool carries
            // much less compressive stress than a flat loaded film.
            n.pressure = length * (1 - .60f * ramp(n.shaped));
        }
        for (size_t k = 0; k < count; ++k) {
            int i = active[k].index;
            float reach = active[k].pressure;
            if (reach < .4f * pitch)
                continue;
            for (int dir : {-1, 1}) {
                int j = dir < 0 ? left(i) : right(i);
                float length = reach - .5f * pitch;
                for (; j >= 0 && j < w * h && length > 0;
                     j = dir < 0 ? left(j) : right(j), length -= .5f * pitch) {
                    if (!exists(j))
                        touch(j);
                    auto &b = active[map[j]];
                    if (b.pressure >= length)
                        break;
                    b.pressure = length;
                }
            }
        }
        for (auto &a : active) {
            if (exists(left(a.index)) || !exists(right(a.index)))
                continue;
            run.clear();
            for (int i = a.index; exists(i); i = right(i)) {
                auto &c = bed[i];
                float strength = c.strength(store);
                float slope = .3f + .48f * std::sqrt(strength / 640) + .54f * (1 - ramp(c.wet() / 32));
                run.push_back(
                    {i, c.height(), active[map[i]].pressure / pitch, slope * pitch, 0, 0, 0, 0, 0, 0});
            }
            int m = int(run.size()) - 1;
            for (int i = 0; i < m; ++i) {
                auto &a = run[i], &b = run[i + 1];
                a.gain = sq(std::min(.5f * (a.length + b.length), 80.f));
                a.threshold = sq(.5f * (a.resistance + b.resistance));
                a.slope = a.z - b.z;
            }
            for (int it = 0; it < iterations; it++) {
                float c = 0, f = 0;
                for (int i = 0; i < m; i++) {
                    auto &a = run[i];
                    float d = a.slope + (i > 0 ? run[i - 1].flux : 0) - 2 * a.flux + run[i + 1].flux;
                    float s = sq(d) / (sq(d) + a.threshold);
                    float l = a.gain * s;
                    float k = l * (3 - 2 * s);
                    float w = 1 / (1 + k * (2 - c));
                    a.f = f = (k * (a.slope + f) + (l - k) * d) * w;
                    a.c = c = k * w;
                }
                float q = 0;
                for (int i = m - 1; i >= 0; i--) {
                    auto &a = run[i];
                    a.flux = q = a.f + a.c * q;
                }
            }
            // Split a diverging flux fairly if the rigid substrate
            // prevents the requested excavation.
            for (int i = 1; i < m; i++)
                if (run[i - 1].flux < 0 && run[i].flux > 0) {
                    auto &a = run[i - 1].flux, &b = run[i].flux;
                    float f = std::min(1.f, bed[run[i].index].wet() / (b - a));
                    a *= f;
                    b *= f;
                }
            for (int dir : {-1, 1})
                sweep_run(run, dir, flow);
        }
    }
}

std::shared_ptr<const Stokes> stokes;
void relax(int substeps, float seconds, bool local = false) {
    if (seconds <= 0 || active.empty())
        return;
    float t = tension * seconds / (substeps * 2 * viscosity * pitch);
    if (!(t > 0))
        return;
    if (!stokes || t != stokes->time)
        stokes = std::make_shared<Stokes>(t);
    int margin = local ? std::min(24, 2 + int(140 / pitch)) : 0;
    size_t start = 0;
    for (auto &n : active)
        n.pressure = 1;
    for (int pass = 1; pass <= margin; pass++) {
        size_t count = active.size();
        for (size_t j = start; j < count; j++) {
            int side[4];
            neighbors(active[j].index, side);
            if (bed[active[j].index].wet() <= 0)
                continue;
            for (int i : side)
                if (map[i] < 0) {
                    touch(i);
                    active.back().pressure = ramp(1 - pass / (margin + 1.f));
                }
        }
        if (active.size() == count)
            break;
        start = count;
    }
    for (int step = 0; step < substeps; step++) {
        double now = elapsed + seconds * (step + .5) / substeps;
        if (step && !local) {
            size_t count = active.size();
            for (size_t k = 0; k < count; k++)
                if (bed[active[k].index].wet() > 0) {
                    int side[4];
                    neighbors(active[k].index, side);
                    for (int i : side)
                        if (map[i] < 0) {
                            touch(i);
                            active.back().pressure = 1;
                        }
                }
        }
        int x0 = w, y0 = h, x1 = -1, y1 = -1;
        for (auto &n : active) {
            int x = n.index % w, y = n.index / w;
            x0 = std::min(x0, x);
            y0 = std::min(y0, y);
            x1 = std::max(x1, x);
            y1 = std::max(y1, y);
        }
        int nx = x1 + 1 - x0, ny = y1 + 1 - y0;
        float deep = 0;
        for (auto &n : active)
            deep = std::max(deep, bed[n.index].wet() / pitch);
        if (deep <= 0)
            break;
        int levels = 1;
        while (levels < Stokes::bands && stokes->penetration[levels - 1] < deep * 1.25f + .6f)
            ++levels;
        // Pressure and flux pass through the same stencils in opposite
        // order. Include both radii plus the adjacent face sample so that
        // artificial tile edges cannot affect the retained fluxes.
        int halo = 1;
        for (int b = 1; b < levels; ++b)
            halo += 2 * Stokes::stencil[b].r;
        int span = std::max(64, 4 * halo);
        if (size_t(nx) * ny <= 4 * active.size())
            span = std::max(nx, ny);
        // The same full stencil halo makes strips of a dense solve
        // independent too. Bound the pressure pyramid for broad pulls.
        span = std::min(span, 2560);
        int cols = (nx + span - 1) / span;
        std::vector<unsigned char> used(cols * ((ny + span - 1) / span));
        for (auto &n : active) {
            int x = n.index % w - x0, y = n.index / w - y0;
            used[(y / span) * cols + x / span] = 1;
        }
        std::vector<V2> flux(active.size());
        for (int tile = 0; tile < int(used.size()); ++tile) {
            if (!used[tile])
                continue;
            int u = x0 + (tile % cols) * span, v = y0 + (tile / cols) * span;
            int right = std::min(x1 + 1, u + span), bottom = std::min(y1 + 1, v + span);
            int left = std::max(x0, u - halo), top = std::max(y0, v - halo);
            FilmGrid grid(std::min(x1 + 1, right + halo) - left,
                          std::min(y1 + 1, bottom + halo) - top, levels);
            for (int y = 0; y < grid.ny; y++)
                for (int x = 0; x < grid.nx; x++) {
                    int i = (y + top) * w + x + left, k = y * grid.nx + x;
                    auto &c = bed[i];
                    int j[4];
                    neighbors(i, j);
                    float z = c.height(), pressure = 0;
                    for (int a : j) {
                        float d = (z - bed[a].height()) / pitch;
                        pressure += d / std::sqrt(1 + sq(d));
                    }
                    grid.p[k] = pressure;
                    if (map[i] >= 0)
                        grid.data[k] = stokes->mobilize(c.wet() / pitch, c.strength(store) * pitch / tension *
                                                                             (1 - thixotropy * damaged(c, now)));
                }
            grid.run(*stokes, levels);
            for (int y = v; y < bottom; ++y)
                for (int x = u; x < right; ++x) {
                    int k = map[y * w + x];
                    if (k >= 0)
                        flux[k] = grid.q[(y - top) * grid.nx + x - left];
                }
        }
        // All tiles must see the unmodified film before any transfers.
        for (auto &n : active) {
            int i = n.index, k = map[i];
            float q = 0;
            int j[4];
            neighbors(i, j);
            for (int u = 0; u < 4; u++) {
                V2 v = flux[((u & 1) || map[j[u]] < 0) ? k : map[j[u]]];
                float out = (u < 2 ? v.x : v.y) * (u % 2 ? pitch : -pitch);
                n.out[u] = map[j[u]] < 0 || i == j[u]
                               ? 0
                               : std::max(0.f, out) * std::min(n.pressure, active[map[j[u]]].pressure);
                q += n.out[u];
            }
            if (q <= 0)
                continue;
            Oil flow = bed[i].strip(store, q);
            moved += flow.h();
            for (int u = 0; u < 4; u++)
                if (n.out[u] > 0)
                    active[map[j[u]]].incoming.add(flow, n.out[u] / q);
        }
        for (auto &n : active)
            if (n.incoming.h() > 0) {
                bed[n.index].top.add(n.incoming);
                n.incoming = {};
            }
    }
}
