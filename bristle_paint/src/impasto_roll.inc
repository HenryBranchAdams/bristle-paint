// Paint in front of the moving contact line travels with it until
// squeezed out sideways or deposited as the bristles spring free.
// The volume in these bins is separate from the brush's feed and heel.
void roll(Brush &b, V2 side, float advance, float load, float lean, float skew, float lift) {
    float ds = advance * pitch;
    float dx = b.spacing * b.lanes * pitch;
    float width = b.width * pitch;
    bool blade = b.head == Head::blade;
    for (auto span : b.sheets) {
        int first = span.start, n = span.end;
        for (int j = first; j < n; ++j) {
            auto &a = b.tips[j];
            float barrier = a.contact * ramp(a.normal / .45f);
            float release = a.last - a.normal;
            float drag = a.tilt * .16f + a.crown * .22f;
            a.bend += clamp(ds / (220 + .07f * width)) * (barrier + drag - a.bend);
            a.last = a.normal;
            a.head = a.bend + .36f * a.contact - std::min(.39f, release);
        }
        // Approximate transverse flux of a squeezing sheet with a linear
        // velocity field. Skew displaces the stagnation point. A pressure
        // difference between adjacent bins limits local piling up.
        for (int j = first; j < n; ++j) {
            auto &a = b.tips[j];
            if (a.roll.h() <= 0)
                continue;
            float mobility = .72f + .28f / (1 + a.roll.strength() / 550);
            float drift = mobility * ((.24f + .75f * load) * (a.u - .63f * lean) - .84f * skew);
            drift *= ramp((a.head + .03f) / .68f);
            float q = a.roll.h(), increment = .0f;
            for (int s : {-1, 1}) {
                if (j + s < first || j + s >= n)
                    continue;
                auto &next = b.tips[j + s];
                float d = (q - next.roll.h()) / (q + next.roll.h() + 1);
                float v = std::max(0.f, s * drift + .72f * d + .44f * (a.head - next.head));
                float f = std::min(.72f - increment, v * ds / dx);
                if (f <= 0)
                    continue;
                next.sideflow.add(a.roll.take(f * q));
                increment += f;
            }
        }
        // Pressure falls rapidly at the edges of the contact. Find the
        // mean position of a small bundle so a meniscus can span split tips.
        int k = std::min(b.columns / 4, int(std::ceil(117 / dx)));
        V2 sum{};
        float bond = 0;
        int r = first, l = first;
        for (int j = first; j < n; ++j) {
            while (r <= std::min(n - 1, j + k)) {
                bond += b.tips[r].head;
                sum = sum + b.tips[r++].pos;
            }
            while (l < std::max(first, j - k)) {
                bond -= b.tips[l].head;
                sum = sum - b.tips[l++].pos;
            }
            auto &a = b.tips[j];
            a.roll.add(a.sideflow);
            a.sideflow = {};
            float contact = a.contact;
            a.contact = 0;
            if (a.roll.h() <= 0)
                continue;
            float gap = 1 - ramp((bond / (r - l) - .29f) / .54f);
            float border = 1 - ramp((1 - std::abs(a.u)) * width / (317 + .081f * width));
            float escape = clamp(border + gap + .47f * lift);
            float length = std::min(5600.f, 649 + .83f * width);
            float open = std::min(425.f, 128 + .044f * width);
            // A pendant ridge bridges the gap when its radius reaches
            // the distance from the bundle to the surface. Once pinned its
            // neck can drain well below that volume before it separates.
            float section = a.roll.h() * pitch / b.spacing;
            float critical = (97 + clamp(a.head) * 158 + 71 * a.recess) * (1 + .19f * a.grip);
            float spread = std::sqrt(section) / std::max(23.f, critical);
            float over = ramp((spread - .78f + .65f * a.gate) / .54f);
            a.gate += clamp(ds / 113) * (over - a.gate);
            float wet = clamp(contact + .51f * a.bend + .86f * a.gate);
            if (blade)
                wet *= ramp(a.bond * 1.37f);
            float fraction = clamp(ds * mix(1 / length, 1 / open, escape));
            float tip = std::max(a.gate, ramp(3 * lift));
            fraction = std::max(fraction, clamp(ds / (open * .69f)) * ramp((spread - 1.37f) / .66f));
            fraction *= wet * (.082f + .918f * tip);
            V2 mid = sum * (1.f / (r - l));
            V2 line = mid + (a.pos - mid) * (blade ? 1 : .52f);
            float outer = border * std::min(.12f * width, std::min(375.f, .56f * std::sqrt(section)));
            line = line + side * (std::copysign(outer / pitch, a.u) * (.19f + .81f * load));
            Patch patch = patch_at(line);
            if (!patch.count)
                continue;
            Oil parcel = a.roll.take(a.roll.h() * fraction * patch.sum);
            for (int k = 0; k < patch.count; ++k) {
                const auto [i, weight] = patch.point[k];
                auto &c = bed[i];
                touch(i);
                c.open(store, stroke);
                c.top.add(parcel, weight / patch.sum);
            }
        }
    }
}
