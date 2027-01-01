struct EdgeTravel {
    const float *values;
    int count;
    float at(float t) const {
        if (count < 2)
            return values[0];
        float r = clamp(t) * (count - 1);
        int i = std::min(int(r), count - 2);
        return mix(values[i], values[i + 1], r - i);
    }
};
struct EdgeMotion {
    EdgeTravel pressure, lean, clearance;
};
// A spring palette knife is stiff across the working edge, compliant at
// the shank. Resolve a common normal reaction across the width before
// either planing the wet stack or breaking contact with a loaded face.
struct SpringEdge {
    struct Sample {
        float floor, surface, resistance, offset;
        bool live;
    };
    const Panel &panel;
    const Brush &blade;
    const EdgeMotion *motion;
    V2 start, travel, side;
    float pitch, length, width, pressure, lean, recovery;
    bool skim;
    std::vector<Sample> cross;
    float plane = 0, load = 0, twist = 0;
    float enter, leave, first, last;
    bool engaged = false;
    SpringEdge(const Panel &p, const Brush &b, V2 a, V2 z, float force, float tilt,
               float speed, bool cut, const EdgeMotion *profile)
        : panel(p), blade(b), motion(profile), start(a), pitch(p.pitch), pressure(force), lean(tilt),
          skim(cut), cross(b.columns) {
        length = (z - a).norm();
        travel = length > 0 ? (z - a) * (1 / length) : V2{};
        side = {-travel.y, travel.x};
        length *= pitch;
        width = pitch * b.width;
        enter = std::min(.30f * length, 48 + .17f * width);
        leave = std::min(.38f * length, 75 + .25f * width);
        first = std::clamp((.22f + .39f * lean) * width, -.26f * length, .26f * length);
        float end = motion ? motion->lean.at(1) : lean;
        last = std::clamp((-.15f + .35f * end) * width, -.24f * length, .24f * length);
        recovery = (27 + std::min(160.f, .074f * width)) * (1 + .48f * clamp(speed / 82));
    }
    Sample support(V2 pos) const {
        if (pos.x < 0 || pos.x >= panel.w || pos.y < 0 || pos.y >= panel.h)
            return {};
        float x = pos.x - .5f, y = pos.y - .5f;
        int i = int(std::floor(x)), j = int(std::floor(y));
        Sample s{};
        for (int a = 0; a < 2; ++a)
            for (int b = 0; b < 2; ++b) {
                float wt = (a ? x - i : 1 - (x - i)) * (b ? y - j : 1 - (y - j));
                int k = std::clamp(i + a, 0, panel.w - 1) +
                        panel.w * std::clamp(j + b, 0, panel.h - 1);
                auto c = panel.bed[k];
                s.floor += wt * (c.ground + c.dry);
                s.surface += wt * c.height();
                s.resistance += wt * (.51f + 1.5f * clamp(panel.resistance(c, panel.stroke) / 900));
            }
        s.live = true;
        return s;
    }
    float offset(float u) const {
        return (25 + .067f * width) * sq(sq(u)) - twist * width * u;
    }
    float across(int i) const {
        V2 at{(i % panel.w + .5f) - start.x, (i / panel.w + .5f) - start.y};
        return std::clamp(2 * (at.x * side.x + at.y * side.y) / blade.width, -1.f, 1.f);
    }
    float force(float u, float s) const {
        // The wrist rolls a shallow bevel into the paint and rolls
        // it away on the opposite corner. Smooth take-up over the
        // contact length gives each side a different engaged interval.
        float on = .5f * (std::abs(first) - first * u);
        float off = .5f * (std::abs(last) - last * u);
        return pressure * ramp((s - on) / enter) * ramp((length - s - off) / leave);
    }
    void station(double t) {
        float pad = .25f * std::min(length, pitch);
        float s = std::clamp(float(t) * length + .5f * pitch, pad, length - pad);
        if (motion) {
            pressure = motion->pressure.at(s / length);
            lean = motion->lean.at(s / length);
        }
        twist = .22f * lean + .064f * (ramp((length - s) / leave) - ramp(s / enter));
        load = 0;
        V2 center = start + travel * (s / pitch);
        float low = INFINITY, high = -INFINITY;
        int count = 0;
        for (int j = 0; j < blade.columns; ++j) {
            float u = blade.tips[j].u;
            Sample &q = cross[j];
            q = support(center + side * (.5f * blade.width * u));
            q.offset = offset(u);
            if (q.live) {
                ++count;
                load += force(u, s);
                low = std::min(low, q.floor - q.offset);
                high = std::max(high, q.surface - q.offset);
            }
        }
        if (!count) {
            engaged = false;
            load = 0;
            return;
        }
        load /= count;
        // Mean force is a pressure-dependent indentation in microns.
        // Monotone force balance between the elastic support and wet
        // film gives one bearing height for the whole blade. Stiffness
        // ratios and the recovery length are empirical closures.
        float drive = (skim ? 284 : 126) * load * (.16f + .84f * load);
        low -= drive / 15;
        for (int iter = 0; iter < 14; ++iter) {
            float mid = .5f * (low + high);
            double reaction = 0;
            for (const auto &q : cross)
                if (q.live) {
                    float z = mid + q.offset;
                    reaction += 15 * std::max(0.f, q.floor - z);
                    reaction += q.resistance * std::max(0.f, q.surface - std::max(q.floor, z));
                }
            if (reaction > count * drive)
                low = mid;
            else
                high = mid;
        }
        float settle = .5f * (low + high);
        // A high point pushes the blade up immediately. On the far
        // side its shank recovers over a finite distance, skipping the
        // next hollow even if the blade now spans only low points.
        if (engaged && settle < plane)
            plane = settle + (plane - settle) * std::exp(-pitch / recovery);
        else
            plane = settle;
        engaged = true;
    }
    float gap(const Site &c, float u) const {
        float support = c.ground + c.dry;
        float z = plane + offset(u);
        return std::max(0.f, z - support);
    }
    // The underside bead can bridge a small gap. As it is drawn
    // down its span contracts with the square root of its section.
    float bridge(const Site &c, float u, float section) const {
        float neck = std::min(145.f, 4 + .27f * std::sqrt(std::max(0.f, section)));
        float clearance = gap(c, u) - c.wet();
        return ramp(.5f + (neck - clearance) / (18 + .55f * neck));
    }
};

// Close to the open corner some of the displaced ridge can escape
// sideways. The interior stays confined. Material in the shoulder has
// crossed the edge and is excluded from the tool's pickup ledger.
void shoulder(const SpringEdge &toe, int i, float u, float load, Oil &cut, bool watched) {
    float reach = 7 + .58f * std::min(245.f, cut.h());
    float distance = .5f * toe.width * (1 - std::abs(u));
    if (distance >= reach)
        return;
    float s = 1 - distance / reach;
    float escape = .29f * load * sq(s) * clamp(cut.h() / 46);
    float border = .5f * (std::abs(toe.side.x) + std::abs(toe.side.y));
    float direction = u >= 0 ? 1 : -1;
    float outside = std::max(border, (.33f + .67f * s) * reach / pitch);
    V2 at{float(i % w), float(i / w)};
    at = at + toe.side * (direction * (distance / pitch + outside)) - toe.travel * (.38f * reach / pitch);
    int x = int(std::floor(at.x)), y = int(std::floor(at.y));
    float sum = 0;
    int id[4], n = 0;
    float weights[4];
    for (int a = 0; a < 2; a++)
        for (int b = 0; b < 2; b++) {
            if (x + a < 0 || x + a >= w || y + b < 0 || y + b >= h)
                continue;
            float lateral = (x + a + .5f - toe.start.x) * toe.side.x +
                            (y + b + .5f - toe.start.y) * toe.side.y;
            if (lateral * direction < .5f * toe.blade.width + border)
                continue;
            id[n] = x + a + w * (y + b);
            weights[n] = (a ? at.x - x : 1 - (at.x - x)) * (b ? at.y - y : 1 - (at.y - y));
            sum += weights[n++];
        }
    if (sum <= 0)
        return;
    Oil lip = cut.take(cut.h() * escape);
    for (int j = 0; j < n; ++j) {
        float f = weights[j] / sum;
        if (f <= 0)
            continue;
        Oil parcel;
        parcel.add(lip, f);
        int k = id[j];
        deposit(k, parcel, f, 0, bed[k].height(), -1);
        moved += parcel.h();
        if (watched)
            dirty.include(k % w, k / w);
    }
}
