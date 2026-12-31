// Intersect reflected and transmitted paths with the same cubic surface
// as the primary camera. Tighten the sampling only where a segment could
// pass over a crest and through the material between both its endpoints.
struct Intersector {
    const Relief &r;
    // For a cubic B-spline the second partials are convex combinations
    // of second differences. Axial step is at most one in each direction.
    // Bound dz²/dt² = u²zxx + 2uvzxy + v²zyy including the next cell.
    static constexpr int size = 4;
    int cols;
    std::vector<float> bends;
    explicit Intersector(const Relief &relief)
        : r(relief), cols((r.w + size - 1) / size), bends(cols * ((r.h + size - 1) / size)) {
        render_rows(0, (r.h + size - 1) / size, cols * size * size, [&](int j) {
            for (int i = 0; i < cols; ++i) {
                float xx = 0, yy = 0, xy = 0;
                int x0 = std::max(-2, size * i - 3), y0 = std::max(-2, size * j - 3);
                int x1 = std::min(r.w + 1, size * (i + 1) + 3), y1 = std::min(r.h + 1, size * (j + 1) + 3);
                for (int y = y0; y < y1; ++y)
                    for (int x = x0; x < x1; ++x) {
                        float a = r.cell(x, y), b = r.cell(x + 1, y), c = r.cell(x, y + 1);
                        xy = std::max(xy, std::abs((a - b) + (r.cell(x + 1, y + 1) - c)));
                        if (x > x0)
                            xx = std::max(xx, std::abs((b - a) + (r.cell(x - 1, y) - a)));
                        if (y > y0)
                            yy = std::max(yy, std::abs((c - a) + (r.cell(x, y - 1) - a)));
                    }
                bends[j * cols + i] = .5f * (xx + yy + 2 * xy);
            }
        });
    }
    float curvature(V3 p) const {
        int x = std::clamp(int(p.x + .5f), 0, r.w - 1);
        int y = std::clamp(int(p.y + .5f), 0, r.h - 1);
        return bends[(y / size) * cols + x / size];
    }
    float gap(V3 p) const {
        return p.z - r.evaluate(std::clamp(p.x, -.5f, r.w - .5f), std::clamp(p.y, -.5f, r.h - .5f));
    }
    // A lower bound for the entire gap is its chord minus
    // (.5 * bound * length² * t * (1-t)), with 0 <= t <= 1.
    // Check left subintervals first to recover the *first* intersection.
    bool cross(V3 a, V3 b, float ga, float gb, float bound, int remaining, V2 *contact) const {
        if (gb >= 0 && ga + gb >= bound)
            return false;
        if (!remaining) {
            if (gb >= 0)
                return false;
            if (contact) {
                float t = clamp(ga / (ga - gb));
                *contact = {mix(a.x, b.x, t), mix(a.y, b.y, t)};
            }
            return true;
        }
        if (!contact && gb < 0)
            return true;
        V3 c = (a + b) * .5f;
        float gc = gap(c), k = bound * .25f;
        return cross(a, c, ga, gc, k, remaining - 1, contact) ||
               cross(c, b, gc, gb, k, remaining - 1, contact);
    }
    // First visible point from the lens. The ray is specified where
    // it pierces z=0. Clip to the relief slab as well as the support.
    // Calling cross even for two clear endpoints prevents narrow
    // foreground crests from leaking the color behind them.
    bool camera(V2 &p, V3 eye) const {
        float scale = std::max(std::abs(eye.x), std::abs(eye.y));
        if (scale < 1e-7f)
            return r.inside(p.x, p.y);
        V3 dir = eye * (-1 / scale);
        double margin = .001 + 1e-6 * (r.ceiling - r.floor);
        double start = (r.ceiling + margin) / dir.z, end = (r.floor - margin) / dir.z;
        auto clip = [&](double x, double d, int n) {
            if (std::abs(d) < 1e-12)
                return x >= -.5 && x < n - .5;
            double a = (-.5 - x) / d, b = (n - .5 - x) / d;
            start = std::max(start, std::min(a, b));
            end = std::min(end, std::max(a, b));
            return start < end;
        };
        if (!clip(p.x, dir.x, r.w) || !clip(p.y, dir.y, r.h))
            return false;
        V3 a{float(p.x + start * dir.x), float(p.y + start * dir.y), float(start * dir.z)};
        V3 from = a;
        float ga = gap(a);
        if (ga < 0)
            return false;
        float stop = float(end - start);
        for (float t = 0; t < stop;) {
            float skip = r.skip(a, dir);
            float next = std::min(stop, t + std::max(skip, .94f));
            V3 b = from + dir * next;
            float gb = gap(b);
            if (skip < .94f && cross(a, b, ga, gb, curvature(a) * sq(next - t), 10, &p))
                return r.inside(p.x, p.y);
            if (gb <= 0) {
                p = {b.x, b.y};
                return r.inside(p.x, p.y);
            }
            t = next;
            ga = gb;
            a = b;
        }
        return false;
    }
    // Origin lies on the surface. All secondary rays leave the upper
    // hemisphere of the local tangent frame, including downward rays
    // reflected from the wall of a steep ridge.
    bool bounce(V3 at, V3 wi, V2 *contact = nullptr) const {
        float scale = std::max(std::abs(wi.x), std::abs(wi.y));
        if (scale < 1e-6f)
            return false;
        V3 dir = wi * (1 / scale);
        auto limit = [](float x, float dx, float width) {
            return std::abs(dx) < 1e-8f ? 1e20f : ((dx > 0 ? width : 0) - (x + .5f)) / dx;
        };
        float end = std::min(limit(at.x, dir.x, r.w), limit(at.y, dir.y, r.h));
        float epsilon = std::max(.00015f, 4e-7f * std::abs(at.z));
        at.z += epsilon;
        V3 a = at;
        float ga = epsilon;
        for (float t = 0; t < end;) {
            if (a.z >= r.ceiling && dir.z >= 0)
                break;
            if (t > 0) {
                float s = r.skip(a, dir);
                if (s > 1) {
                    t += s;
                    if (t >= end)
                        break;
                    a = at + dir * t;
                    // At a descending height bound the clearance can be
                    // arbitrarily small. Do not extrapolate the old gap.
                    ga = 0;
                    continue;
                }
            }
            float length = std::min(.94f, end - t);
            float k = curvature(a);
            V3 b = at + dir * (t + length);
            if (!t && b.z >= r.ceiling && b.z - r.ceiling >= k * sq(length) && dir.z > 0)
                return false;
            float gb = gap(b);
            if (cross(a, b, ga, gb, k * sq(length), 7, contact))
                return true;
            if (t + length >= end)
                break;
            t += length;
            a = b;
            ga = gb;
        }
        return false;
    }
};
