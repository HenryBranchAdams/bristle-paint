// Two attitudes of one knife. Upright it planes the wet stack, face
// down it meters oil out of the same pockets. Integrate each column
// once. A coarse cell can touch many edge bins, and a bin can straddle
// many cells. Exact polygon overlap gives the areas in both directions.
struct Footprint {
    struct Point { double s, u; };
    Point v[8]; // intersection of a square with a rectangle
    int n;
    void clip(bool along, double at, int sign) {
        if (!n)
            return;
        Footprint out;
        out.n = 0;
        Point a = v[n - 1];
        double da = sign * ((along ? a.s : a.u) - at);
        for (int j = 0; j < n; j++) {
            Point b = v[j];
            double db = sign * ((along ? b.s : b.u) - at);
            if ((da > 0 && db < 0) || (da < 0 && db > 0)) {
                double f = da / (da - db);
                out.v[out.n++] = {a.s + f * (b.s - a.s), a.u + f * (b.u - a.u)};
            }
            if (db >= 0)
                out.v[out.n++] = b;
            a = b;
            da = db;
        }
        *this = out;
    }
    double area() const {
        double sum = 0;
        for (int i = 2; i < n; i++)
            sum += (v[i-1].s - v[0].s) * (v[i].u - v[0].u) -
                   (v[i].s - v[0].s) * (v[i-1].u - v[0].u);
        return .5 * std::abs(sum);
    }
};
// Enumerate in strips one pitch long, in travel order. The major axis
// spans at most sqrt(2) cells per scanline in such a strip. Even on a
// long diagonal the workspace is proportional only to the edge length.
template<class F, class Observer>
void sweep_edge(V2 start, V2 end, const Brush &b, F apply, Observer progress) {
    double dx = double(end.x) - start.x, dy = double(end.y) - start.y;
    double length = std::hypot(dx, dy);
    if (length <= 0)
        return;
    bool flip = std::abs(dy) > std::abs(dx);
    if (flip) {
        std::swap(dx, dy);
        std::swap(start.x, start.y);
    }
    dx /= length;
    dy /= length;
    int nx = flip ? h : w, ny = flip ? w : h;
    double width = b.width, slot = width / b.columns;
    double spread = .5 * (std::abs(dx) + std::abs(dy));
    double mid = (.5 * nx - start.x) * dx + (.5 * ny - start.y) * dy;
    double half = .5 * (nx * std::abs(dx) + ny * std::abs(dy));
    int first = int(std::floor(std::max(-spread, mid - half)));
    int last = int(std::ceil(std::min(length + spread, mid + half)));
    std::vector<double> shares(b.columns);
    for (int k = first; k < last; k++) {
        progress(k / length);
        double v = start.y + (k + .5) * dy, reach = .5 * (width * std::abs(dx) + std::abs(dy)) + 1;
        int lo = std::max(0, int(std::floor(v - reach)));
        int hi = std::min(ny, int(std::ceil(v + reach)));
        for (int y = lo; y < hi; ++y) {
            double ry = y + .5 - start.y;
            int center = int(std::floor(start.x + (k + .5 - ry * dy) / dx));
            for (int x = std::max(0, center - 1); x <= std::min(nx - 1, center + 1); x++) {
                double rx = x + .5 - start.x;
                double s = rx * dx + ry * dy;
                if (s < k || s >= k + 1 || s <= -spread || s >= length + spread)
                    continue;
                double u = (ry * dx - rx * dy) * (flip ? -1 : 1) + .5 * width;
                if (u <= -spread || u >= width + spread)
                    continue;
                int left = std::max(0, int(std::floor((u - spread) / slot)));
                int right = std::min(b.columns, int(std::ceil((u + spread) / slot)));
                Footprint cell;
                cell.n = 0;
                for (int j = 0; j < 4; ++j) {
                    double a = j == 0 || j == 3 ? -.5 : .5, c = j < 2 ? -.5 : .5;
                    cell.v[cell.n++] = {s + a * dx + c * dy, u + (c * dx - a * dy) * (flip ? -1 : 1)};
                }
                if (s < spread)
                    cell.clip(true, 0, 1);
                if (s > length - spread)
                    cell.clip(true, length, -1);
                for (int j = left; j < right; ++j) {
                    Footprint patch = cell;
                    if (u - spread < j * slot)
                        patch.clip(false, j * slot, 1);
                    if (u + spread > (j + 1) * slot)
                        patch.clip(false, (j + 1) * slot, -1);
                    shares[j] = patch.area();
                }
                apply(flip ? x * w + y : y * w + x, clamp(float(s / length)), left, right, shares);
            }
        }
    }
}
static float knife_load(const Tine &a) {
    return a.core.h() + a.bead.h() + a.foot.h();
}
// The ridge beneath one slot is approximated as a similar wedge as
// it empties. If its section is A, the outgoing film is 2k sqrt(A).
// Integrate over the covered length rather than taking a fixed fraction
// per cell. A pinned film remains, available to later scoops and wipes.
Oil meter(Tine &a, float length, float slot, float coefficient) const {
    float section = knife_load(a) * pitch / slot;
    constexpr float pinned = 120;  // µm² of residue per unit edge length
    if (section <= pinned)
        return {};
    float root = std::sqrt(section - pinned);
    float ds = std::min(root, coefficient * length);
    float q = ds * (2 * root - ds) * slot / pitch;
    Oil parcel = a.core.take(q);
    parcel.add(a.bead.take(q - parcel.h()));
    parcel.add(a.foot.take(q - parcel.h()));
    return parcel;
}
#include "impasto_spring.inc"
using Observer = void (*)(int);
double edge(Brush &b, bool skim, V2 start, V2 end, float clearance, float pressure, float lean,
            float ms, int steps, int frames, Observer observe, const EdgeMotion *motion = nullptr) {
    float duration = ms * .001f;
    // Observe only between complete strips. Never break a contact,
    // restart the pressure solve or change the quadrature to take a view.
    std::unique_ptr<SpringEdge> toe;
    int frame = 1;
    auto progress = [&](double t) {
        while (frame < frames && frame <= t * frames)
            observe(frame++);
        if (toe && t < 1)
            toe->station(t);
    };
    dirty = {};
    if (!pressure || (!skim && b.inventory() == 0)) {
        elapsed += duration;
        for (int i = 1; i <= frames; i++)
            observe(i);
        return 0;
    }
    begin_pull(b);
    gathering = tack = 0;
    float speed = (end - start).norm() * pitch / ms;
    if (b.leaf)
        toe = std::make_unique<SpringEdge>(*this, b, start, end, pressure, lean, speed, skim, motion);
    float slot = b.spacing;
    float spread = .29f / std::sqrt(1 + viscosity * speed / 4500);
    // A parcel is a lamella running back up the steel. Preserve the order
    // along the pull and make a new boundary on each fresh pass. Only the
    // oldest parcels pool in the heel when this finite store fills.
    float bin = 72 * 96 * slot / pitch;
    std::vector<unsigned char> loaded(b.columns);
    double total = 0;
    sweep_edge(start, end, b, [&](int i, float t, int left, int right, std::vector<double> &shares) {
        stroke_time = t * duration;
        float u = toe ? toe->across(i) : 0;
        float load = toe ? toe->force(u, t * toe->length) : pressure;
        if (toe && (!toe->engaged || load <= 0))
            return;
        if (!skim) {
            Oil coat;
            float area = 0;
            for (int j = left; j < right; ++j) {
                Tine &a = b.tips[j];
                float p = clamp(pressure * (1 + a.u * lean));
                if (toe)
                    p = load * toe->bridge(static_cast<const Panel &>(*this).bed[i], u,
                                           knife_load(a) * pitch / slot);
                float ds = float(shares[j]) * pitch / slot;
                Oil m = meter(a, ds, slot, spread * p);
                if (m.h() > 0) {
                    area += float(shares[j]);
                    coat.add(m);
                }
            }
            if (coat.h() > 0) {
                if (frames)
                    dirty.include(i % w, i / w);
                deposit(i, coat, area, load, bed[i].height(), left);
                total += coat.h();
            }
            return;
        }
        const Site &bedrock = static_cast<const Panel &>(*this).bed[i];
        float wet = bedrock.wet();
        if (wet <= 0)
            return;
        double q = 0;
        for (int j = left; j < right; ++j) {
            Tine &a = b.tips[j];
            float p = clamp(pressure * (1 + a.u * lean));
            float gap = std::max(0.f, clearance - .04f * b.width * pitch * a.u * lean);
            if (toe) {
                p = load;
                gap = (motion ? motion->clearance.at(t) : clearance) + toe->gap(bedrock, u);
            }
            float depth = std::max(0.f, wet - gap);
            float mobility = p == 1 ? 1 : fraction_yielding(bedrock, 4700 * p, speed, depth);
            double space = std::max(0.f, a.capacity * 920 - knife_load(a));
            float contact = toe ? ramp(p / .24f) : p;
            shares[j] = std::min(space, shares[j] * depth * contact * mix(mobility, 1, p));
            q += shares[j];
        }
        if (q <= 0)
            return;
        if (frames)
            dirty.include(i % w, i / w);
        touch(i);
        Site &c = bed[i];
        // Clear all strata at a full cut even if rounding the cached
        // cumulative depth undershoots the sum of individual thicknesses.
        Oil lifted = c.strip(store, q >= wet * (1 - 1e-12) ? INFINITY : float(q));
        active[map[i]].area = lifted.h() / wet;
        if (toe)
            shoulder(*toe, i, u, load, lifted, frames > 0);
        picked += lifted.h();
        total += lifted.h();
        for (int j = left; j < right; ++j) {
            if (!shares[j])
                continue;
            Oil m;
            m.add(lifted, float(shares[j] / q));
            b.tips[j].core.pack(m, loaded[j] ? bin : 0, 256);
            loaded[j] = 1;
        }
    }, progress);
    progress(1);
    // In upright mode the lifted ridge leaves on the blade. No return
    // bead or artificial recoil of the exposed underpainting. A laydown
    // experiences the usual squeeze, recoil and capillary levelling.
    finish_pull(b, duration, skim ? 0 : steps);
    if (frames)
        observe(frames);
    return total;
}
