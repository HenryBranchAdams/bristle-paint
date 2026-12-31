// Sweep bristle bundles instead of stamping the outline of the brush.
// A tine owns an area of contact equal to its pitch times the distance
// it actually travelled. Distribute that area continuously over the bed.
struct Contact {
    int index;
    float weight;
};
struct Patch {
    Contact *point;
    int count = 0;
    float depth = 0, solid = 0, sum = 0;
    float z() const { return depth / sum; }
};
// Cell integrals under a finite hair. A tent in each axis models the
// pressure under the flattened contact. Integrate its CDF at the faces
// (including a clipped patch at a panel edge). This quadrature stays
// normalized for a fibre smaller than one cell or many cells across.
// Only one patch is consumed at a time, including during blade contact.
std::vector<Contact> contact_points;
struct Weights {
    int lo, hi;
    float area[128];
    Weights(float u, int extent, float radius) {
        lo = std::max(0, int(std::floor(u - radius)));
        hi = std::min(extent, int(std::ceil(u + radius)));
        float inv = 1 / radius;
        auto integral = [&](int x) {
            float d = (x - u) * inv;
            float q = .5f * sq(std::max(0.f, 1 - std::abs(d)));
            return d < 0 ? q : 1 - q;
        };
        float start = integral(lo);
        for (int x = lo; x < hi; ++x) {
            float stop = integral(x + 1);
            area[x - lo] = stop - start;
            start = stop;
        }
    }
};
#include "impasto_footprint.hpp"
float tip_radius = 0;
// Shear is nonlinear. Exposing all of a large cell to the mean traction
// lets a single hair scrape paint far beyond its reach. Track the depth
// still accessible at quadrature points during *this* pass. These are
// not extra oil stores. Only the actual layer stack funds the withdrawal.
std::vector<float> accessible;
int subdivisions = 1;
float swept_depth(int i, V2 centre, V2 step, float weight, float strain, float existing, float reach,
                  float &hindrance) {
    if (strain <= 0)
        return 0;
    int n = subdivisions;
    if (n == 1) {
        float q = std::min(reach, existing) * -std::expm1(-strain);
        if constexpr (swept_toe)
            hindrance = clamp(drag_integral(existing, reach, strain, q));
        return q;
    }
    touch(i);
    auto &start = active[map[i]].exposure;
    if (start == SIZE_MAX) {
        start = accessible.size();
        accessible.resize(start + n * n, existing);
    }
    float *film = accessible.data() + start;
    if constexpr (swept_toe) {
        // Integrate the *same* path at contact and exposure resolution.
        // Only local resistance is area averaged. The actual layer stack
        // is debited once, by the sum of the withdrawals.
        SweptContact path({(centre.x - i % w) * n, (centre.y - i / w) * n},
                          step * float(n), n, n, tip_radius * n);
        float work = n * n * strain / weight, total = 0, drag = 0;
        path.apply([&](int j, float f) {
            float &z = film[j];
            float s = work * f;
            float q = std::min(z, reach) * -std::expm1(-s);
            drag += (f / weight) * drag_integral(z, reach, s, q);
            z -= q;
            total += q;
        });
        hindrance = clamp(drag);
        return std::min(existing, total / (n * n));
    }
    Weights u((centre.x - i % w) * n, n, tip_radius * n);
    Weights v((centre.y - i / w) * n, n, tip_radius * n);
    float work = n * n * strain / weight, total = 0;
    for (int y = v.lo; y < v.hi; ++y)
        for (int x = u.lo; x < u.hi; ++x) {
            float &z = film[y * n + x];
            float a = work * u.area[x - u.lo] * v.area[y - v.lo];
            float q = std::min(z, reach) * -std::expm1(-a);
            z -= q;
            total += q;
        }
    return std::min(existing, total / (n * n));
}
// The wet layer squeezed ahead of a moving tip is advected with a
// shorter residence time than the surface film carried on the hair.
// A second flat pass puts the advected parcel *below* the fresh coat.
float bearing_surface(int i) const {
    const auto &c = bed[i];
    if (c.mark != stroke)
        return c.height();
    return c.height() - c.top.h() + (map[i] < 0 ? 0.f : active[map[i]].excluded);
}
void return_plug(Node &n) {
    if (n.incoming.h() <= 0)
        return;
    Site &c = bed[n.index];
    c.open(store, stroke);
    if (c.top.h() == 0) {
        c.top = n.incoming;
    } else {
        if (c.head && store[c.head].oil.h() < 15) {
            auto &base = store[c.head];
            base.oil.add(n.incoming);
            base.depth += n.incoming.h();
        } else {
            c.head = store.push(c.head, n.incoming);
            if (!c.base)
                c.base = c.head;
        }
        c.buried = store[c.head].depth;
    }
    n.incoming = {};
}
// A lamella from the outside of a loaded bundle can ride *over*
// its fresh paint. It stays distinct from the much larger mixed
// reservoir until the bristles separate, or it is reworked again.
void lay_ribbon(Node &n) {
    if (n.ribbon < 0)
        return;
    Oil &m = streaks[n.ribbon];
    Site &c = bed[n.index];
    c.open(store, stroke);
    if (m.h() > 1.24f && c.top.h() > 1.24f) {
        c.mark = 0;
        c.open(store, stroke);
    }
    c.top.add(m);
    n.ribbon = -1;
}
void carry(int i, Tine &a, float area, float pressure, float bearing, float raised, float travel, Brush &b) {
    if (a.wick.h() <= 0 && a.tongue.h() <= 0)
        return;
    float retention = clamp(.46f + .41f * a.channel + .26f * a.recess - .27f * a.tilt + .29f * a.grip);
    float hold = b.spacing * (215 / pitch + b.width * (.038f + .42f * retention));
    a.tongue.add(a.wick.take(a.wick.h() * clamp(area / hold)));
    float space = b.spacing * (135 / pitch + b.width * (.07f + .37f * retention));
    float head = a.tongue.h() / space;
    float lock = clamp(.52f + .38f * a.channel - .46f * a.spring + .2f * a.root + .22f * a.crown);
    float restraint = (4 + 23 * lock + 9 * bearing) * (1.21f - .72f * pressure);
    float shape = std::clamp(raised / 143, -1.f, 1.f);
    float strain = -.76f * shape + .45f * a.tilt - .64f * a.row;
    float open = ramp((head / std::max(2.f, restraint) + strain + .8f * a.opened - .74f) / .89f);
    a.opened += clamp(travel * pitch / 194) * (open - a.opened);
    float q = area * head * (.054f + 1.96f * sq(a.opened));
    if (q < (fibres ? .01f / sq(pitch) : .001f))
        return;
    touch(i);
    Node &n = active[map[i]];
    if (n.ribbon < 0) {
        n.ribbon = int(streaks.size());
        streaks.emplace_back();
    }
    Oil parcel = a.tongue.take(q);
    parcel.add(a.bead.take(parcel.h() * (.11f + .87f * bearing)));
    streaks[n.ribbon].add(parcel);
}
// A contact train shares one free surface. When the brush loops back
// through its own trail it finds the deposited material on the canvas,
// even if the artist has not lifted the brush in between.
void revisit(int i) {
    if (map[i] < 0)
        return;
    auto &node = active[map[i]];
    if (travel_clock - node.last_touch <= revisit_distance)
        return;
    return_plug(node);
    lay_ribbon(node);
    auto &c = bed[i];
    if (c.mark == stroke) {
        c.mark = 0;
        c.open(store, stroke);
    }
    node.last_touch = travel_clock;
    node.pressure_load = node.area = node.clearance = node.excluded = 0;
    node.tine = -1;
    node.exposure = SIZE_MAX;
}
// A scooping pass draws paint into the spaces between the hairs.
// The last paint encountered displaces the earlier charge away from
// the contact surface into the deeper, slower reservoir.
float gathering = 0;
void charge(Tine &a, Oil &source) {
    if (!gathering || source.h() <= 0)
        return;
    float capacity = a.capacity * std::max(0.f, 570.f + 127.f * a.grip) - a.core.h() - a.bead.h();
    float q = std::min(capacity, source.h() * gathering);
    if (q <= 0)
        return;
    Oil parcel = source.take(q);
    float face = std::max(.05f * a.capacity, .109f * (a.bead.h() + a.core.h() + q));
    float into = std::min(q, .76f * face);
    float extra = std::max(0.f, a.bead.h() + into - face);
    float bin = a.capacity * (5.5f + 14.f * clamp(.41f + .33f * a.channel + .46f * a.depth));
    a.core.pack(a.bead.take(extra), bin);
    a.bead.add(parcel.take(into));
    a.core.pack(parcel, bin);
    picked += q;
}
void displace(int i, Tine &a, float q) {
    if (q <= 0)
        return;
    auto &c = bed[i];
    touch(i);
    c.open(store, stroke);
    Oil parcel = c.strip(store, q, true);
    active[map[i]].excluded += parcel.h();
    charge(a, parcel);
    a.plug.add(parcel);
    moved += parcel.h();
}
Patch patch_at(V2 centre, V2 step = {}) {
    Patch a{contact_points.data()};
    if constexpr (swept_toe) {
        if (step.x || step.y) {
            float rx = tip_radius + .5f * std::abs(step.x), ry = tip_radius + .5f * std::abs(step.y);
            if (centre.x < -rx || centre.y < -ry || centre.x >= w + rx || centre.y >= h + ry)
                return a;
            SweptContact path(centre, step, w, h, tip_radius);
            path.apply([&](int i, float f) {
                revisit(i);
                a.point[a.count++] = {i, f};
                const Site &c = bed[i];
                a.depth += f * bearing_surface(i);
                a.solid += f * (c.ground + c.dry);
                a.sum += f;
            });
            return a;
        }
    }
    if constexpr (fibres) {
        float r = tip_radius;
        if (centre.x <= -r || centre.y <= -r || centre.x >= w + r || centre.y >= h + r)
            return a;
        Weights u(centre.x, w, r), v(centre.y, h, r);
        for (int y = v.lo; y < v.hi; ++y)
            for (int x = u.lo; x < u.hi; ++x) {
                int i = y * w + x;
                float f = u.area[x - u.lo] * v.area[y - v.lo];
                if (f <= 0)
                    continue;
                revisit(i);
                a.point[a.count++] = {i, f};
                const Site &c = bed[i];
                a.depth += f * bearing_surface(i);
                a.solid += f * (c.ground + c.dry);
                a.sum += f;
            }
        return a;
    }
    if (centre.x < -.5f || centre.y < -.5f || centre.x >= w + .5f || centre.y >= h + .5f)
        return a;
    const int left = int(std::floor(centre.x - .5f)), top = int(std::floor(centre.y - .5f));
    float fx = centre.x - .5f - left, fy = centre.y - .5f - top;
    for (int y = 0; y < 2; ++y)
        for (int x = 0; x < 2; ++x) {
            if (left + x < 0 || left + x >= w || top + y < 0 || top + y >= h)
                continue;
            int i = (top + y) * w + left + x;
            float weight = (x ? fx : 1 - fx) * (y ? fy : 1 - fy);
            if (weight == 0)
                continue;
            revisit(i);
            a.point[a.count++] = {i, weight};
            const Site &c = bed[i];
            a.depth += weight * bearing_surface(i);
            a.solid += weight * (c.ground + c.dry);
            a.sum += weight;
        }
    return a;
}
void lift_coat(int i, Tine &a, V2 side, float remove, float bank) {
    if (remove <= 0)
        return;
    auto &c = bed[i];
    touch(i);
    c.open(store, stroke);
    Oil lifted = c.strip(store, remove, true);
    active[map[i]].excluded += lifted.h();
    charge(a, lifted);
    // Expel the edge bank laterally, retaining the remainder
    // on the contact film. A boundary never drains the panel.
    if (bank > .001f) {
        float d = std::copysign(1.1f + std::min(3.f, remove * .45f / pitch), a.u);
        int bx = i % w + int(std::round(side.x * d)), by = i / w + int(std::round(side.y * d));
        if (bx >= 0 && bx < w && by >= 0 && by < h) {
            int j = by * w + bx;
            touch(j);
            bed[j].open(store, stroke);
            Oil lip = lifted.take(bank * remove);
            bed[j].top.add(lip);
            moved += lip.h();
        }
    }
    picked += lifted.h();
    float outside =
        clamp(.27f - .49f * a.depth + .23f * a.grip + .21f * a.tilt + .54f * a.channel - .34f * a.grit);
    a.wick.add(lifted.take(lifted.h() * (.89f * ramp((outside - .48f) / .37f))));
    a.foot.add(lifted);
}
void deposit(int i, const Oil &coat, float area, float pressure, float clearance, int tine) {
    if (coat.h() <= 0)
        return;
    Site &c = bed[i];
    touch(i);
    c.open(store, stroke);
    auto &node = active[map[i]];
    node.tine = tine;
    node.passage = travel_clock;
    node.pressure_load += area * pressure;
    node.area += area;
    node.clearance += area * clearance;
    c.top.add(coat);
}
#include "impasto_roll.inc"
#include "impasto_knife.inc"
// A contact can slip across unyielded paint. Below the surface
// network's yield stress the bristle rides over it. Above it, share
// velocity between interfacial slip and shear of the active depth.
// The shear-thinning time and effective traction are closure parameters.
float fraction_yielding(const Site &c, float force, float speed, float depth) const {
    float stress = resistance(c, stroke);
    if (force <= stress)
        return 0;
    float rate = 1000 * speed / std::max(depth, 35.f);
    float viscous = viscosity * rate / std::pow(1 + sq(.062f * rate), .39f);
    return (force - stress) / (force + viscous);
}
#include "impasto_badger.inc"
void exchange(Brush &b, Tine &a, V2 centre, V2 side, float area, float pressure, float feed, float shear,
              float speed, float travel, V2 step) {
    if (area <= 0 || pressure <= 0)
        return;
    Patch patch = patch_at(centre, step);
    if (!patch.count)
        return;
    float z = patch.z();
    // A tuft rides over broad changes of level, but individual high
    // threads and previous ridges meet the tips before the hollows do.
    if (!std::isfinite(a.track))
        a.track = z;
    a.track += clamp(travel / (.26f * b.width + 420 / pitch)) * (z - a.track);
    if (b.head == Head::badger) {
        soften(b, a, patch, pressure, area, speed, shear, feed);
        return;
    }
    bool mop = b.head == Head::mop, scumble = b.head == Head::scumble;
    float fill = a.core.h() / a.capacity;
    float pocket = (b.width * (.054f) + 188 / pitch) * b.spacing;
    float pressureChange = (pressure - a.last_p) * b.width / std::max(fibres ? 3 / pitch : .1f, travel);
    a.last_p = pressure;
    float extrusion = std::clamp(pressureChange, -1.7f, 1.7f);
    float swelling = a.bead.h() / pocket;
    float saturation = clamp((fill + .25f * swelling) / (scumble ? 92 : 48));
    float bridge = scumble ? -8 + 31 * sq(saturation)
                           : 18 * sq(saturation) +
                                 std::min(250.f, 1.6f * std::min(fill, swelling)) * ramp(pressure / .55f);
    float need = std::max(0.f, 2 * fill - swelling);
    float flux = feed * need * (mix(a.flow, 1, .23f + .21f * saturation)) *
                 (.68f + .58f * pressure + .31f * extrusion);
    float gap = 1.27f - .59f * pressure + .22f * a.tilt - .28f * extrusion;
    float throat = 1.16f * ramp(pressure / .28f) * std::max(.08f, gap) * (1 + .14f * a.grip);
    // The bead ahead of the points is filled from the deeper reservoir.
    // Closing a gap charges the meniscus. A lifting tine releases it.
    a.bead.add(a.core.take(flux * area * patch.sum));
    float coreFlow = feed * throat * a.bead.h() / pocket;
    // Paint on the outside of a hair travels a shorter distance than
    // the pigment in its core. This leaves comets of lifted color.
    float retention = std::clamp(1 + .72f * a.channel + .35f * a.tilt + .24f * a.root, .28f, 2.f);
    float release = std::max(fibres ? 1e-10f : .1f,
                             ((mop ? .52f : .26f) * b.width + 340 / pitch) * b.spacing * retention);
    // A supplied bead separates the hair from the bed. Pickup is vigorous
    // on a deflected, starved tuft and weak beneath a loaded meniscus.
    float bearing = std::max(0.f, coreFlow) / (22 + 49 * pressure);
    float shield = mop ? 0 : .94f * (1 - 1 / (1 + sq(bearing)));
    float cut =
        mop ? 1
            : ramp((pressure - .34f + .29f * a.row + .32f * a.channel + .32f * a.tilt - .17f * a.shear) /
                   .46f);
    float exposure = 1 - shield * (1 - .72f * cut);
    a.shear = 0;
    for (int k = 0; k < patch.count; ++k) {
        const auto [i, weight] = patch.point[k];
        Site &c = bed[i];
        float dz = bearing_surface(i) - a.track;
        float compression = (scumble ? 79.f : 132.f) * pressure + dz + bridge;
        float contact = ramp(compression / 54.f) * ramp(pressure / .22f);
        if (scumble)
            contact *= ramp(.42f + dz / 47 + .41f * (pressure - .65f));
        float shoe = ramp((-310.f - dz) / 140.f);
        if (!scumble)
            contact = std::max(contact, (1 - shoe) * ramp(pressure / .57f) * saturation * .84f);
        if (contact <= 0)
            continue;
        float areaHere = weight * area * contact;

        float p = clamp(pressure + .0036f * dz);
        // Shear acts only through the active depth of this wet bed.
        Oil coat;
        float existing = c.mark == stroke ? c.buried : c.wet();
        float hindrance = ramp(existing / 71);
        if (existing > 0 && shear > 0) {
            float traction =
                (410 + 2720 * sq(p) + 1640 * cut + 460 * ramp(dz / 75)) * (.19f + .81f * exposure);
            traction *= std::max(.42f, 1 + .32f * a.grip + .22f * a.tilt) * (.16f + .84f * shear);
            float strain = shear * areaHere * (.32f + 3.2f * sq(p) + 2.12f * cut + 2.8f * ramp(dz / 75));
            float depth = std::min(existing, 18.f + 306 * p + std::max(0.f, dz));
            float flow = fraction_yielding(c, traction, speed, depth);
            float moving = fibres ? swept_depth(i, centre, step, weight, strain * flow, existing,
                                                18.f + 306 * p + std::max(0.f, dz), hindrance)
                                  : depth * clamp(strain * flow);
            float remove = moving * (mop ? .84f : .71f * exposure);
            displace(i, a, moving - remove);
            lift_coat(i, a, side, remove, .25f * p * sq(a.u));
            float overturn = clamp(.13f + .21f * p + .29f * a.grip + .15f * a.tilt);
            float rinse = overturn * std::min(a.foot.h(), remove) * saturation;
            a.bead.add(a.foot.take(rinse));
            a.shear += weight * clamp(existing / 154);
        }
        carry(i, a, areaHere, p, shield, dz, weight * travel, b);
        if (a.plug.h() > 0) {
            float carry = b.spacing * (b.width * (.105f + .14f * p) + 152 / pitch) * retention;
            float f = clamp(areaHere * std::max(.27f, 1 + .75f * a.tilt) / carry);
            Oil slide = a.plug.take(a.plug.h() * f);
            touch(i);
            active[map[i]].incoming.add(slide);
        }
        // A loaded brush fills troughs, and flexing over a high point
        // leaves a thinner coat. Starved tufts print only the crowns.
        float level = clamp(.5f + dz / 70);
        float grazing = 1 - ramp(pressure / .45f);
        float slip = ramp((pressure - .26f) / .48f);
        float skid = mix(2.35f * ramp((level - .24f - .18f * grazing) / .41f), 1,
                         saturation + slip * sq(1 - saturation) * saturation);
        float target = coreFlow * skid * std::max(.18f, 1 - .51f * cut * hindrance);
        if (target <= 0 && a.foot.h() <= 0)
            continue;
        float toe = .82f - .48f * p + .15f * a.grip;
        if (target > 0) {
            float relief = dz;
            float correction = std::clamp(-.31f * relief, -.29f * target, .4f * target);
            float throat = mop ? .58f : (scumble ? .75f : 1.f);
            coat = a.bead.take(areaHere * (target + correction) * throat);
        }
        if (a.foot.h() > 0)
            coat.add(a.foot.take(a.foot.h() *
                                 clamp(areaHere * (.32f + .81f * exposure + .31f * a.tilt) / release)));
        float shove = (scumble ? .12f
                       : mop   ? .43f
                               : .73f) *
                      ramp((p + .16f * extrusion) * 1.57f) * (.19f + .81f * saturation);
        a.contact = std::max(a.contact, contact);
        a.roll.add(coat.take(shove * coat.h()));
        deposit(i, coat, areaHere, 2.1f * p, a.track + toe * fill, int(&a - b.tips.data()));
    }
}
void begin_pull(Brush &b) {
    if (map.empty())
        map.resize(bed.size(), -1);
    ++stroke;
    bearing = false;
    if constexpr (fibres) {
        // The flattened toe occupies part of the full fibre spacing.
        // Even at the minimum pitch (0.5 um), at most 121 cells per axis.
        tip_radius = std::min(60.f, b.toe_um() / pitch);
        int diameter = 2 + int(std::ceil(2 * tip_radius));
        // The two supports are translated along a hop of at most
        // 1.16 station lengths, including a turning or lifting wrist.
        if constexpr (swept_toe)
            diameter += 2 + int(std::ceil(1.16f * b.station_um() / pitch));
        contact_points.resize(diameter * diameter);
        subdivisions = std::clamp(int(std::round(pitch / 16)), 1, 10);
        accessible.clear();
    } else
        contact_points.resize(4);
    bool blade = b.head == Head::blade;
    for (Tine &a : b.tips)
        a.track = std::numeric_limits<float>::quiet_NaN();
    travel_clock = 0;
    slip_velocity = {};
    revisit_distance = blade ? std::max(2.f, .28f * b.width) : std::max(2.f, .44f * b.width + 395 / pitch);
    for (Tine &a : b.tips)
        a.gate = a.drag = a.shear = a.last_p = a.deflect = a.slip = a.tilt = a.lock = a.contact = a.last =
            a.bend = a.normal = 0;
}

struct Leg {
    Pose u, v;
    float turn, length, reach, speed, release;
    int count, lift;
    V2 delta;
    Leg(Pose first, Pose last, bool end, const Brush &b) : u(first), v(last) {
        bool blade = b.head == Head::blade;
        turn = std::remainder(v.angle - u.angle, 360.f) * pi / 180;
        delta = {v.x - u.x, v.y - u.y};
        length = delta.norm();
        reach = length + b.width * (.56f * std::abs(turn) + .33f * std::abs(v.pressure - u.pressure) +
                                    .1f * std::abs(v.lean - u.lean));
        count = std::max(1, int(std::ceil(reach / (blade ? .71f : .935f))));
        speed = length * b.pitch / std::max(.01f, v.ms - u.ms);
        release = blade ? std::min(1300 / b.pitch, .19f * b.width) : .24f * b.width * std::sqrt(v.pressure);
        lift = end ? int(std::ceil(release / .70f)) : 0;
        if constexpr (fibres) {
            count = std::max(1, int(std::ceil(reach * b.pitch / b.station_um())));
            lift = end ? int(std::ceil(release * b.pitch / std::min(14.f, b.station_um()))) : 0;
        }
    }
};
void frame(Brush &b, const Leg &leg, int j, float &arc, float feed, float shear) {
    auto &[u, v, turn, length, reach, speed, release, count, lift, delta] = leg;
    bool blade = b.head == Head::blade;
    float t = std::min(float(j) / count, 1.f);
    stroke_time = mix(u.ms, v.ms, t) * .001f;
    float rising = j > count ? float(j - count) / lift : 0;
    float load = mix(u.pressure, v.pressure, t) * (1 - rising);
    float lean = mix(u.lean, v.lean, t);
    float angle = u.angle * pi / 180 + turn * t;
    V2 center{mix(u.x, v.x, t), mix(u.y, v.y, t)}, side{std::cos(angle), std::sin(angle)};
    V2 forward{side.y, -side.x};
    float span = .57f + .62f * std::sqrt(load);
    if (b.head == Head::badger)
        span = .78f + .31f * std::sqrt(load);
    if (b.head == Head::filbert)
        span = .47f + .71f * std::sqrt(load);
    if (b.head == Head::round)
        span = .035f + 1.14f * std::pow(load, .84f);
    float ds = j > count ? release / lift : reach / count;
    travel_clock = arc;
    if (tack > 0 && length > 0 && j <= count)
        slip_velocity = delta * (speed / length);
    float advance = ramp(arc / (.12f * b.width + (fibres ? 15 / pitch : 1)));
    float slope = length > 0 ? (delta.x * side.x + delta.y * side.y) / length : 0;
    if (blade) {
        V2 dir = length > 0 ? delta * (1 / length) : forward;
        blade_step(b, center + dir * (release * rising), side, forward, load, lean, ds, rising, arc, slope,
                   speed, feed, shear, j == 0);
        if (j)
            roll(b, side, ds, load, lean, slope, rising);
        if (j && j <= count)
            arc += length / count;
        return;
    }
    float trail = ds * pitch;
    if constexpr (fibres) {
        if (j)
            b.bind(trail, side, load, slope, lean, speed, viscosity, tension);
    } else
        b.couple(ds, load, slope, lean);
    for (auto spanCols : b.sheets)
        for (int slot = spanCols.start; slot < spanCols.end; ++slot) {
            Tine &a = b.tips[slot];
            float r = sq(a.u);
            float cut = .10f * r * r * r, profile = .019f * r;
            if (b.head == Head::filbert) {
                cut = .88f * r * r;
                profile = .39f * r;
            }
            if (b.head == Head::round) {
                cut = .86f * r;
                profile = .53f * r;
            }
            if (b.head == Head::badger) {
                cut = .57f * r * r;
                profile = .18f * r;
            }
            if (b.head == Head::mop) {
                cut = .56f * r * r;
                profile = .32f * r;
            }
            if (b.head == Head::scumble) {
                cut = .33f * r + .16f;
                profile = .06f * r;
            }
            // The bend stores sideways shear. Friction from passing over
            // individual warp threads can free a clump and spread it again.
            float p = load + .78f * a.u * lean - cut;
            {
                float landing = (1 - advance) * (.24f + .17f * a.spring - .31f * load);
                p -= a.recess * (1 - .26f * load) + landing + .15f * a.tilt + .32f * a.crown + .12f * a.root;
                p += a.drag * .18f - .09f * a.row;
            }
            if (b.head == Head::round)
                p += .07f - .39f * sq(a.depth);
            if (b.head == Head::mop)
                p += .12f - .51f * sq(a.depth);
            if (b.head == Head::badger)
                p = mix(load, p, .31f) - .54f * r * r - .16f * sq(a.depth) + .11f;
            p = clamp(p) * ramp(load / .2f);
            a.normal = p;
            float bend = std::min(1.f, b.width * pitch / 1750);
            float rounded = b.head == Head::round ? .84f : (b.head == Head::mop ? .60f : .24f);
            float section = std::sqrt(std::max(.06f, 1 - rounded * sq(a.depth)));
            float x = .5f * b.width * span * a.u * section;
            x += a.bias * (1.42f - .86f * p) * bend;
            float y = b.width * (a.front - profile - .076f * a.flex * p);
            y += std::min(.105f * b.width, 875 / pitch) * a.crown;
            float belly = b.head == Head::mop       ? .45f
                          : b.head == Head::round   ? .37f
                          : b.head == Head::filbert ? .26f
                                                    : .19f;
            y += std::min(belly * b.width, 2600 / pitch) * a.row * std::sqrt(std::max(.05f, 1 - rounded * r));
            y -= std::min(.16f * b.width, 1400 / pitch) * a.depth * (.39f - p);
            V2 goal = center + side * x + forward * y;
            if (j == 0) {
                a.anchor = a.pos = goal;
                if constexpr (fibres)
                    a.pos = a.pos + side * a.clump;
                continue;
            }
            // The free ends retain their previous displacement through
            // a change of direction; the ferrule does not draw the mark.
            float lag = b.width * a.flex * (.046f + .145f * p) * (1 - .85f * rising);
            float f = lag > 0 ? std::min(1.f, ds / (lag + .52f * ds)) : 1;
            V2 old = a.pos;
            {
                auto bedAt = [&](V2 p) {
                    int i = std::clamp(int(p.x), 0, w - 1), j = std::clamp(int(p.y), 0, h - 1);
                    return bearing_surface(j * w + i);
                };
                float radius = fibres ? 108 / pitch : std::max(1.f, 108 / pitch);
                float grad = (bedAt(old + side * radius) - bedAt(old - side * radius)) / (2 * radius * pitch);
                float hill = std::isfinite(a.track) ? (bedAt(old) - a.track) / 92 : 0;
                float strain = clamp((goal - old).norm() / (lag + (fibres ? 15 / pitch : 1)));
                float twist = a.u * turn * b.width / std::max(reach, fibres ? 15 / pitch : 1.f);
                float comb = std::clamp(grad * 2, -1.f, 1.f);
                float stuck = std::clamp(.33f * hill + .48f * a.shear - .23f * strain, -1.f, 1.f);
                float target = bend *
                               (115 * a.grip * stuck - 83 * comb + 106 * a.spring * twist +
                                112 * a.flex * slope + 49 * a.spring * (1 - p) * slope) /
                               pitch;
                a.deflect += clamp(trail / (245 + 175 * strain)) * (target - a.deflect);
                float torque = clamp(trail / 230);
                a.drag += torque * (stuck - a.drag);
                a.tilt +=
                    torque *
                    (std::clamp(.82f * stuck + .78f * comb * a.spring + .44f * twist, -1.f, 1.f) - a.tilt);
                a.slip += clamp(trail / 232) * (-bend * (stuck * 234 + 93 * comb) * a.flex / pitch - a.slip);
                if (a.lock > 0) {
                    a.lock -= trail;
                } else if (stuck > .34f && a.grip > -.24f && p > .1f) {
                    a.lock = 19 * (.4f + p) * (1 + .56f * a.grip);
                }
                if (a.lock > 0)
                    f *= .61f;
            }
            a.anchor = a.anchor + (goal - a.anchor) * f;
            a.pos = a.anchor + side * (a.clump + a.deflect) + forward * a.slip;
            V2 slide = a.pos - old;
            float travel = slide.norm();
            int hops = std::max(1, int(std::ceil(travel / (fibres ? 1.16f * b.station_um() / pitch : 1.012f))));
            float portion = travel / hops;
            float area = b.spacing * portion * std::min(1.f, span + .08f) * (1 - .53f * std::abs(slope));
            float opening = .75f * std::max(0.f, (u.pressure - v.pressure) * b.width /
                                                          std::max(fibres ? 5 / pitch : .25f, reach));
            area *= 1 + .61f * rising + opening;
            for (int m = 0; m < hops; ++m)
                exchange(b, a, old + slide * ((m + .5f) / hops), side, area, p, feed, shear, speed, portion,
                         slide * (1.f / hops));
        }
    if (j && b.head != Head::badger)
        roll(b, side, ds, load, lean, slope, rising);
    if (j && j <= count)
        arc += length / count;
}
void finish_pull(Brush &b, float duration, int steps) {
    for (auto &a : b.tips) {
        a.foot.add(a.wick);
        a.wick = {};
        a.foot.add(a.tongue);
        a.tongue = {};
        a.opened = 0;
        a.foot.add(a.plug);
        a.plug = {};
        a.bead.add(a.roll);
        a.roll = {};
    }
    for (auto &n : active) {
        return_plug(n);
        auto &c = bed[n.index];
        if (c.wet() <= 0)
            continue;
        float strain = 3.4f * n.area + .017f * n.excluded + .005f * (c.mark == stroke ? c.top.h() : 0);
        if (strain < 1e-5f)
            continue;
        double now = elapsed + n.when;
        float disrupted = 1 - (1 - damaged(c, now)) * std::exp(-strain);
        c.last_shear = now + recovery * std::log(disrupted);
    }
    elapsed += duration;
    stroke_time = 0;
    if (steps > 0) {
        size_t size = active.size();
        for (size_t k = 0; k < size; ++k) {
            int side[4];
            neighbors(active[k].index, side);
            for (int j : side)
                touch(j);
        }
        sole(b);
    }
    if (!streaks.empty())
        for (auto &n : active)
            lay_ribbon(n);
    if (steps > 0) {
        separate(b);
        recoil(3 + steps / 2);
        if (grind > 0)
            flocs(hash(seed + 35213u * stroke));
        relax(1 + (steps - 1) / 6, .16f, true);
        elapsed += .16;
    }
    if (grind > 0)
        aggregate();
    clear_active();
}

void pull(Brush &b, const Pose *poses, int n, float feed, float shear, int steps, Panel *tile = nullptr,
          int index = 0) {
    float duration = poses[n - 1].ms * .001f;
    if (feed == 0 && shear == 0) {
        dirty = {};
        elapsed += duration;
        if (tile)
            tile->elapsed = elapsed;
        return;
    }
    begin_pull(b);
    float arc = 0;
    if (!tile) {
        for (int k = 1; k < n; k++) {
            Leg leg(poses[k - 1], poses[k], k == n - 1, b);
            for (int j = k == 1 ? 0 : 1; j <= leg.count + leg.lift; j++)
                frame(b, leg, j, arc, feed, shear);
        }
        finish_pull(b, duration, steps);
        return;
    }
    Brush &fine = tile->brushes[index];
    tile->elapsed = elapsed;
    tile->gathering = gathering;
    tile->tack = tack;
    tile->begin_pull(fine);
    Boundary boundary(b, fine);
    float ratio = float(tile->full_width) / w;
    boundary.edges(tile->origin_x, tile->origin_y, tile->w, tile->h, tile->full_width,
                   int(std::round(double(tile->full_width) * h / w)));
    V2 origin{float(tile->origin_x), float(tile->origin_y)};
    auto project = [&](Pose v) {
        v.x = v.x * ratio - origin.x;
        v.y = v.y * ratio - origin.y;
        return v;
    };
    float fine_arc = 0;
    bool gap = false;
    for (int k = 1; k < n; k++) {
        Leg leg(poses[k - 1], poses[k], k == n - 1, b);
        Leg local(project(leg.u), project(leg.v), k == n - 1, fine);
        int next = k == 1 ? 0 : 1;
        for (int j = next; j <= leg.count + leg.lift; j++) {
            // Match arrival time at each waypoint, including the
            // releasing stroke after the artist lifts the ferrule.
            auto proportion = [](int n, int j, int d) { return int(int64_t(n) * j / d); };
            int stop = j <= leg.count ? proportion(local.count, j, leg.count)
                                      : local.count + proportion(local.lift, j - leg.count, leg.lift);
            float t = std::min(1.f, float(j) / leg.count);
            float x = mix(local.u.x, local.v.x, t), y = mix(local.u.y, local.v.y, t);
            float limit = 1.04f * fine.width + 763 / tile->pitch + 3 * ratio;
            bool outside = boundary.exterior(x, y, tile->w, tile->h, limit);
            if (!outside && j) {
                boundary.adapt(b, fine, origin, tile->w, tile->h, gap);
                if (gap) {
                    fine_arc = arc * ratio;
                    tile->blade_height = blade_height;
                    tile->bearing = bearing;
                }
            }
            if (!outside)
                for (int a = next; a <= stop; a++)
                    tile->frame(fine, local, a, fine_arc, feed, shear);
            gap = outside;
            next = stop + 1;
            frame(b, leg, j, arc, feed, shear);
        }
    }
    finish_pull(b, duration, steps);
    tile->finish_pull(fine, duration, steps);
    boundary.refresh(b, fine, origin, tile->w, tile->h, gap);
}
