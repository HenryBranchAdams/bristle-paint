// A dry, supple blender. Only the film within reach of a polished
// tuft exchanges with the hair. The outer film on each hair approaches
// saturation over a short wiping distance, much smaller than the
// reservoir of a hog brush. At equilibrium equal volumes are returned
// and lifted, even as the two mixtures continue to change.
void soften(Brush &b, Tine &a, const Patch &patch, float p, float area, float speed, float shear,
            float feed) {
    float distance = b.width * pitch;
    float hold = std::max(fibres ? 0.f : 2.2f, std::min(4900.f, 451 + .087f * distance) / pitch);
    hold *= std::clamp(1 + .16f * a.flow + .27f * a.depth + .18f * a.flex, .67f, 1.48f);
    float pocket = (b.width * .06f + 330 / pitch) * b.spacing;
    float fill = a.core.h() / a.capacity;
    float flow = std::max(0.f, fill - .64f * a.bead.h() / pocket);
    a.bead.add(a.core.take(area * feed * flow * (.072f + .52f * p)));
    float fresh = a.bead.h() / pocket;
    for (int j = 0; j < patch.count; j++) {
        auto [i, weight] = patch.point[j];
        auto &c = bed[i];
        float dz = bearing_surface(i) - a.track;
        float force = clamp(p + .0023f * dz);
        float ca = area * weight * ramp(force / .34f);
        if (ca <= 0)
            continue;
        Oil delivery;
        if (fresh > 0)
            delivery = a.bead.take(ca * feed * fresh * (.094f + .42f * force));
        float wet = c.wet();
        float depth = 3 + 30.f * force + 22 * force * force;
        float touchDepth = std::min(wet, depth);
        float pickup = 0;
        if (touchDepth > 0 && shear > 0) {
            float load = (250 + 1870 * force + 385 * std::max(0.f, a.tilt)) * shear;
            float mobility = fraction_yielding(c, load, .31f * speed, touchDepth);
            float f = ca * shear * mobility * (.34f + 1.58f * force);
            pickup = touchDepth * f / (1 + f);
        }
        float coat = a.foot.h();
        float bleed = 1.f / (hold * b.spacing);
        float part = std::min(.95f, ca * bleed);
        if (pickup > 0) {
            touch(i);
            c.open(store, stroke);
            if (c.top.h() < touchDepth)
                c.top.add(c.strip(store, touchDepth - c.top.h(), true));
            Oil lifted = c.top.take(pickup);
            delivery.add(a.foot.take(part * coat));
            charge(a, lifted);
            picked += lifted.h();
            a.foot.add(lifted);
            active[map[i]].area += ca;
        } else if (coat > 0) {
            delivery.add(a.foot.take(part * coat * .09f));
        }
        if (delivery.h() > 0)
            deposit(i, delivery, ca, .36f * force, a.track, int(&a - b.tips.data()));
    }
}
