// A flexible palette knife shares a bearing plane along its edge. The
// steel can shear a wet peak, but the load is carried by the high points
// of the solid substrate. Paint is supplied from the face to a rolling
// bead which can bridge a gap after the edge has left a high spot.
float blade_height = 0;
bool bearing = false;
void blade_step(Brush &b, V2 center, V2 side, V2 forward, float load, float lean, float travel, float lift,
                float arc, float slope, float speed, float feed, float shear, bool start) {
    const float width = b.width * pitch;
    const float run = std::min(1350.f, 200 + .155f * width);
    const float ds = travel * pitch;
    const float pocket = run * b.spacing / pitch;
    float force = 0, bed_mean = 0, high = 0, hard = 0, base = 0;
    // The heel and corners are slightly round in both plan and section.
    for (auto &a : b.tips) {
        float corner = sq(sq(a.u));
        V2 edge = center + side * (.5f * b.width * a.u) + forward * (-.039f * b.width * corner);
        if (start) {
            a.pos = edge;
            a.bond = a.shove = 0;
        }
        a.sweep = edge;
        V2 mid = (a.pos + edge) * .5f;
        a.offset = (16 + std::min(180.f, width * .013f)) * corner - (32 + width * .039f) * a.u * lean;
        Patch patch = patch_at(mid);
        if (!patch.count)
            continue;
        float support = patch.z() - a.offset;
        float floor = patch.solid / patch.sum - a.offset;
        bed_mean += support;
        high += sq(support);
        hard += floor;
        base += sq(floor);
        ++force;
    }
    if (!force) {
        for (auto &a : b.tips)
            a.pos = a.sweep;
        bearing = false;
        return;
    }
    bed_mean /= force;
    hard /= force;
    float variation = std::sqrt(std::max(0.f, high / force - sq(bed_mean)));
    float spread = std::sqrt(std::max(0.f, base / force - sq(hard)));
    float bearing_plane =
        std::max(hard + .68f * spread - 12 * load, bed_mean + .75f * variation - 195.f * sq(load));
    if (!bearing) {
        blade_height = bearing_plane;
        bearing = true;
    }
    float follow = clamp(ds / (117 + run * (bearing_plane > blade_height ? .31f : 1.3f)));
    blade_height += follow * (bearing_plane - blade_height);
    if (start)
        return;
    float approach = 1 - ramp(arc / std::max(fibres ? 8 / pitch : .4f, run * .78f / pitch));
    float line = blade_height + 68 - 76 * load + sq(approach) * 135 * (1 - .63f * load) + 225 * lift;
    // A pressure gradient inside the bead moves oil sideways. On lift,
    // a pinned liquid neck draws fluid off its separating neighbours.
    // Limit each outgoing edge to a quarter of the available inventory.
    for (auto &a : b.tips) {
        float z = a.bead.h() / pocket;
        float strain = clamp(1 - load + lift);
        a.head = z * (1 - .75f * strain * a.bond) + a.shove;
    }
    for (size_t j = 1; j < b.tips.size(); ++j) {
        auto &left = b.tips[j - 1], &right = b.tips[j];
        float dp = left.head - right.head;
        auto &source = dp > 0 ? left : right;
        auto &dest = dp > 0 ? right : left;
        float conductive = clamp(ds * 82 / sq(b.spacing * pitch));
        float f = std::min(.23f * source.bead.h(), .21f * conductive * std::abs(dp) * pocket);
        dest.sideflow.add(source.bead.take(f));
    }
    for (auto &a : b.tips) {
        a.bead.add(a.sideflow);
        a.sideflow = {};
        V2 slide = a.sweep - a.pos;
        float distance = slide.norm();
        int hops = std::max(1, int(std::ceil(distance / (fibres ? 1.14f * b.station_um() / pitch : .78f))));
        float stride = distance / hops;
        float area = stride * b.spacing * (1 - .78f * std::abs(slope));
        float tip = line + a.offset;
        for (int m = 0; m < hops && area > 0; ++m) {
            Patch patch = patch_at(a.pos + slide * ((m + .5f) / hops), slide * (1.f / hops));
            if (!patch.count)
                continue;
            float depth = a.core.h() / a.capacity;
            float swelling = a.bead.h() / pocket;
            float pump = feed * (.43f + 1.06f * load) * std::max(0.f, 1.72f * depth - .76f * swelling);
            a.bead.add(a.core.take(pump * area * patch.sum));
            float bead = a.bead.h() / pocket;
            float dirt = a.foot.h() / pocket;
            float reach = (feed * bead + .41f * dirt);
            float neck = reach * (.74f + .92f * a.bond) + 7.f;
            float distance = tip - patch.z();
            float attach = ramp(.5f + (neck - distance) / (30 + .16f * reach));
            a.bond += clamp(stride * pitch / (42 + .41f * reach)) * (attach - a.bond);
            a.normal = load * a.bond;
            a.contact = std::max(a.contact, attach);
            a.shove = std::max(0.f, -distance) * .47f;
            float edge = ramp((load + .13f * a.bond) / .17f);
            for (int k = 0; k < patch.count; k++) {
                const auto [i, weight] = patch.point[k];
                Site &c = bed[i];
                float surface = c.height() - (c.mark == stroke ? c.top.h() : 0);
                float gap = tip - surface;
                float contact = edge * ramp(.5f + (neck - gap) / (35 + .26f * reach));
                if (contact <= 0)
                    continue;
                float swept = area * weight * contact;
                float existing = c.mark == stroke ? c.buried : c.wet();
                float plough = std::max(0.f, 36.f * load - gap);
                if (existing > 0 && plough > 0 && shear > 0) {
                    float bearing = 1200 + 5300 * load + 8 * std::min(360.f, plough);
                    float mobility = fraction_yielding(c, bearing * (.26f + .74f * shear), speed, existing);
                    float removal = std::min(existing, plough) * clamp(2.5f * swept * shear * mobility);
                    lift_coat(i, a, side, removal, .74f * load * sq(a.u));
                }
                carry(i, a, swept, load, ramp(reach / 110), -gap, weight * stride, b);
                float fresh = bead * feed;
                float film =
                    std::max(.075f * fresh, std::min(1.67f * fresh, .59f * fresh + gap * .79f +
                                                                        std::min(fresh, 57.f) * lift));
                if (film <= 0 && a.foot.h() <= 0)
                    continue;
                Oil coat = a.bead.take(swept * film);
                float drag = clamp(swept * (.17f + .86f * ramp((gap + 42) / 100) + 1.5f * lift) / pocket);
                coat.add(a.foot.take(a.foot.h() * drag));
                float shove = (.16f + .32f * load) * ramp((reach + plough) / 62);
                a.roll.add(coat.take(shove * coat.h()));
                deposit(i, coat, swept, 3.f * load, tip + .35f * fresh, int(&a - b.tips.data()));
            }
        }
        a.pos = a.sweep;
    }
}
