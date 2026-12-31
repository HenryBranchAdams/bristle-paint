// Distance for choosing a palette recipe, never for blending the paint.
// Linear sRGB to Oklab, B. Ottosson (2021), bottosson.github.io/posts/oklab/
inline V3 lab(V3 rgb) {
    float l = std::cbrt(dot(rgb, {.41222147f, .53633254f, .05144599f}));
    float m = std::cbrt(dot(rgb, {.21190350f, .68069955f, .10739696f}));
    float s = std::cbrt(dot(rgb, {.08830246f, .28171884f, .62997870f}));
    V3 a{l, m, s};
    return {dot(a, {.21045426f, .79361779f, -.00407205f}), dot(a, {1.97799850f, -2.42859221f, .45059371f}),
            dot(a, {.02590404f, .78277177f, -.80867577f})};
}
// A colorimetric inverse, constrained to four physically mixable paints.
// Preserve the same forward solve as the panel, including finite film
// thickness. A cover request also fits a thin pass across a dark ground
// and a generous pass on light ground, to avoid relying on the backing.
struct Mixer {
    using Recipe = std::array<float, pigments>;
    struct Sample {
        V3 lab[3];
    };
    struct Candidate {
        Recipe q{};
        float score = 1e30f;
    };
    const Palette &table;
    V3 target;
    float weights[3];
    float thickness;
    int count = 0, n;
    int ids[pigments]{};

    Mixer(const Palette &table, V3 rgb, float depth, float cover, uint32_t allowed)
        : table(table), target(lab(rgb)), weights{1 - .8f * cover, .49f * cover, .31f * cover},
          thickness(depth), n(cover > 0 ? 3 : 1) {
        for (int i = 0; i < pigments; ++i)
            if (allowed & (1u << i))
                ids[count++] = i;
    }
    Sample run(const Recipe &q) const {
        Sample value{};
        constexpr float relative[3] = {1.f, .59f, 2};
        // Internal diffuse reflectances of near black and near white.
        constexpr float grounds[3] = {0, .043f, .90f};
        for (int i = 0; i < n; ++i) {
            Oil parcel;
            parcel.v[0] = thickness * relative[i];
            for (int j = 0; j < pigments; ++j)
                parcel.v[2 + j] = parcel.h() * q[j];
            Spectrum light = table.paper;
            if (i)
                light.fill(grounds[i]);
            table.coat(light, parcel);
            value.lab[i] = lab(table.color(light));
        }
        return value;
    }
    float error(const Sample &a) const {
        float sum = 0;
        for (int k = 0; k < n; ++k) {
            V3 d = a.lab[k] - target;
            sum += weights[k] * dot(d, d);
        }
        return sum;
    }
    void try_add(Candidate &c, const Recipe &q) const {
        float score = error(run(q));
        if (score < c.score)
            c = {q, score};
    }
    // Tangent-space Gauss-Newton. Express x_base as one minus the
    // smaller fractions, so tiny quantities of strong paints like
    // Prussian blue remain accurate. Project each trial onto the simplex.
    void refine(Candidate &c, int steps) const {
        float damping = .001f;
        int index[4];
        int rank = 0;
        for (int i = 0; i < pigments; i++)
            if (c.q[i] > 0)
                index[rank++] = i;
        if (rank <= 1)
            return;
        int dim = rank - 1;
        for (int it = 0; it < steps && c.score > 2e-9f; it++) {
            for (int i = 0; i < dim; ++i)
                if (c.q[index[i]] > c.q[index[dim]])
                    std::swap(index[i], index[dim]);
            const int base = index[dim];
            Sample value = run(c.q), d[3];
            for (int i = 0; i < dim; i++) {
                Recipe q = c.q;
                float dx = 2e-6f + q[index[i]] * .0015f;
                q[index[i]] += dx;
                q[base] -= dx;
                auto moved = run(q);
                for (int k = 0; k < n; ++k)
                    d[i].lab[k] = (moved.lab[k] - value.lab[k]) * (1 / dx);
            }
            float h[3][4]{};
            for (int i = 0; i < dim; i++) {
                for (int k = 0; k < n; ++k) {
                    auto row = d[i].lab[k] * weights[k];
                    for (int j = 0; j < dim; j++)
                        h[i][j] += dot(row, d[j].lab[k]);
                    h[i][dim] += dot(row, target - value.lab[k]);
                }
                h[i][i] += (h[i][i] + 1e-3f) * damping + 1e-8f;
            }
            for (int i = 0; i < dim; i++) {
                for (int j = 0; j < dim; j++)
                    if (i != j) {
                        float r = h[j][i] / h[i][i];
                        for (int k = i; k <= dim; k++)
                            h[j][k] -= r * h[i][k];
                    }
            }
            float before = c.score;
            for (float step : {1.f, .42f, .14f, .04f}) {
                Recipe q = c.q;
                float sum = 0;
                for (int i = 0; i < dim; i++) {
                    int j = index[i];
                    q[j] = clamp(q[j] + step * h[i][dim] / h[i][i]);
                    sum += q[j];
                }
                q[base] = std::max(0.f, 1 - sum);
                if (sum > 1)
                    for (float &x : q)
                        x /= sum;
                try_add(c, q);
                if (c.score < before)
                    break;
            }
            if (c.score == before) {
                if (damping > 1)
                    break;
                damping *= 65.f;
            } else {
                damping = std::max(1e-5f, damping * .25f);
                if (before - c.score < 2e-9f)
                    break;
            }
        }
    }
    Candidate solve() const {
        Candidate best;
        // Keep several families of binary mixtures. Some of the best
        // single-pass recipes cannot be reached from the nearest pair.
        Candidate seeds[pigments];
        for (int i = 0; i < count; ++i) {
            Candidate &c = seeds[i];
            int a = ids[i];
            Recipe q{};
            q[a] = 1;
            try_add(c, q);
            for (int j = 0; j < count; ++j)
                if (i != j) {
                    int b = ids[j];
                    for (float f : {.00035f, .0016f, .007f, .026f, .082f, .20f, .35f, .5f}) {
                        q[b] = f;
                        q[a] = 1 - f;
                        try_add(c, q);
                    }
                    q[b] = 0;
                }
            refine(c, 6);
        }
        std::sort(seeds, seeds + count, [](const auto &a, const auto &b) { return a.score < b.score; });
        for (int i = 0; i < std::min(count, 6); i++) {
            auto c = seeds[i];
            if (c.score < best.score)
                best = c;
            for (int rank = 3; rank <= 4 && best.score > 1e-8f; rank++) {
                auto base = c;
                for (int j = 0; j < count; j++) {
                    int b = ids[j];
                    if (base.q[b] > 0)
                        continue;
                    Candidate next;
                    for (float f : {.0001f, .0007f, .004f, .02f, .09f, .29f, .62f}) {
                        Recipe q = base.q;
                        for (float &v : q)
                            v *= 1 - f;
                        q[b] = f;
                        try_add(next, q);
                    }
                    if (next.score <= 1.2f * base.score || next.score < .00015f)
                        refine(next, 5);
                    if (next.score < c.score)
                        c = next;
                }
                if (c.score == base.score)
                    break;
                if (c.score < best.score)
                    best = c;
            }
        }
        refine(best, 10);
        return best;
    }
};
