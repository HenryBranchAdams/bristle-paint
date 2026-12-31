// One-way nested grid. The parent brush paints the complete panel.
// Overlapping intervals in ferrule coordinates give a conservative
// prolongation of its loads, ordered reservoirs and travelling beads.
// The fine brush takes this boundary condition outside the tile. Inside
// the tile it reacts only to its own paint, including wet pickup.
struct Boundary {
    struct Link {
        int x, y;
        float f, g, t;
    };
    float ratio;
    bool left = true, top = true, right = true, bottom = true;
    void edges(int x, int y, int w, int h, int wide, int high) {
        left = x > 0;
        top = y > 0;
        right = x + w < wide;
        bottom = y + h < high;
    }
    bool exterior(float x, float y, int w, int h, float gap) const {
        return (left && x < -gap) || (top && y < -gap) || (right && x > w + gap) || (bottom && y > h + gap);
    }
    std::vector<Link> links;
    Boundary(const Brush &a, const Brush &b) : ratio(a.pitch / b.pitch), links(b.tips.size()) {
        int nx = a.columns, ny = b.columns;
        if (ny < nx || a.lanes != b.lanes)
            throw std::logic_error("incompatible brush grids");
        std::vector<float> total(a.tips.size());
        for (int k = 0; k < int(b.tips.size()); ++k) {
            int j = k % ny, start = j * nx, end = (j + 1) * nx;
            int i = start / ny;
            int x = i + k / ny * nx, y = (end - 1) / ny + k / ny * nx;
            float t = std::max(0.f, float(end - (i + 1) * ny) / nx);
            float f = (1 - t) * b.tips[k].capacity, g = t * b.tips[k].capacity;
            links[k] = {x, y, f, g, t};
            total[x] += f;
            total[y] += g;
        }
        for (auto &a : links) {
            a.f *= sq(ratio) / total[a.x];
            a.g *= sq(ratio) / total[a.y];
        }
    }
    void transfer(const Brush &a, Brush &b, int k, bool motion, V2 origin) const {
        const Link &link = links[k];
        int u = link.x, v = link.y;
        float f = link.f, g = link.g, t = link.t;
        const Tine &x = a.tips[u], &y = a.tips[v];
        auto &q = b.tips[k];
        auto blend = [&](const Oil &a, const Oil &b, Oil &m) {
            m = {};
            m.add(a, f);
            if (g)
                m.add(b, g);
        };
        blend(x.core.root, y.core.root, q.core.root);
        auto &p = q.core.packets;
        auto &left = x.core.packets;
        auto &right = y.core.packets;
        size_t count = std::max(left.size(), right.size());
        p.resize(count);
        q.core.volume = 0;
        for (size_t j = 0; j < count; j++) {
            auto &m = p[count - 1 - j];
            m = {};
            if (j < left.size())
                m.add(left[left.size() - 1 - j], f);
            if (j < right.size())
                m.add(right[right.size() - 1 - j], g);
            q.core.volume += m.h();
        }
        blend(x.bead, y.bead, q.bead);
        blend(x.foot, y.foot, q.foot);
        blend(x.plug, y.plug, q.plug);
        blend(x.wick, y.wick, q.wick);
        blend(x.roll, y.roll, q.roll);
        blend(x.tongue, y.tongue, q.tongue);
        if constexpr (fibres)
            blend(x.web, y.web, q.web);
        q.opened = mix(x.opened, y.opened, t);
        q.gate = mix(x.gate, y.gate, t);
        q.bond = mix(x.bond, y.bond, t);
        if (!motion)
            return;
        auto point = [&](V2 x, V2 y) { return (x * (1 - t) + y * t) * ratio - origin; };
        q.pos = point(x.pos, y.pos);
        q.anchor = point(x.anchor, y.anchor);
        q.track = mix(x.track, y.track, t);
        q.tilt = mix(x.tilt, y.tilt, t);
        q.deflect = ratio * mix(x.deflect, y.deflect, t);
        q.slip = ratio * mix(x.slip, y.slip, t);
        q.clump = ratio * mix(x.clump, y.clump, t);
        q.adhesion = mix(x.adhesion, y.adhesion, t);
        q.crown = mix(x.crown, y.crown, t);
        q.lock = mix(x.lock, y.lock, t);
        q.last_p = mix(x.last_p, y.last_p, t);
        q.drag = mix(x.drag, y.drag, t);
        q.shear = mix(x.shear, y.shear, t);
        q.last = mix(x.last, y.last, t);
        q.bend = mix(x.bend, y.bend, t);
        q.normal = mix(x.normal, y.normal, t);
    }
    // Cull distant columns in a separate, cheaper pass on the parent
    // clock. Keep a collar for tangential flux and bending. Once near
    // the window, use the fine tip position to decide when to let go.
    void adapt(const Brush &a, Brush &b, V2 origin, int width, int height, bool gap) const {
        if (b.lanes == 1 || b.columns < 160) {
            refresh(a, b, origin, width, height, gap);
            return;
        }
        float close = 753 / b.pitch + 4 * ratio;
        float reach = close + .112f * b.width + std::min(.16f * b.width, 2450 / b.pitch);
        int n = a.columns, m = b.columns;
        for (int j = 0; j < b.lanes; j++) {
            int lo = m, hi = 0;
            auto &span = b.sheets[j];
            for (int i = 0; i < n; i++) {
                V2 pt = a.tips[j * n + i].pos * ratio - origin;
                if (exterior(pt.x, pt.y, width, height, reach))
                    continue;
                lo = std::min(lo, i * m / n);
                hi = ((i + 1) * m + n - 1) / n;
            }
            lo += j * m;
            hi += j * m;
            if (!gap)
                for (int i = span.start; i < span.end; i++) {
                    V2 pt = b.tips[i].pos;
                    if (!exterior(pt.x, pt.y, width, height, close)) {
                        lo = std::min(lo, i);
                        hi = std::max(hi, i + 1);
                    }
                }
            for (int i = lo; i < hi; i++) {
                V2 pt = b.tips[i].pos;
                bool enter = gap || i < span.start || i >= span.end;
                if (enter || exterior(pt.x, pt.y, width, height, ratio))
                    transfer(a, b, i, enter, origin);
            }
            span = {lo, std::max(lo, hi)};
        }
    }
    void refresh(const Brush &a, Brush &b, V2 origin, int width, int height, bool all) const {
        for (int j = 0; j < b.lanes; j++) {
            auto &span = b.sheets[j];
            if (span.start > j * b.columns || span.end < (j + 1) * b.columns) {
                for (int i = j * b.columns; i < span.start; i++)
                    if (!all)
                        transfer(a, b, i, true, origin);
                for (int i = span.end; i < (j + 1) * b.columns; i++)
                    if (!all)
                        transfer(a, b, i, true, origin);
                span = {j * b.columns, (j + 1) * b.columns};
            }
        }
        for (int k = 0; k < int(links.size()); k++) {
            V2 p = b.tips[k].pos;
            if (all || exterior(p.x, p.y, width, height, ratio))
                transfer(a, b, k, all, origin);
        }
    }
};
