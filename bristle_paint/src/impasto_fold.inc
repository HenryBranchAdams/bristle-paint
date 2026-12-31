// Incompletely worked paint on a palette. Trace a sample of each
// reservoir packet back through alternating transverse shears. Each
// shear has determinant one (random sine flow on a periodic square).
// Position across the tuft and depth in the load span that square.
// This is a small model of kneading, independent of the canvas grid.
// See
// https://www.cambridge.org/core/journals/journal-of-fluid-mechanics/article/mixing-as-a-correlated-aggregation-process/B174302155A6CA9B9CFABF1B4DF308E8#sec3
// for related mixing maps.
struct Charge {
    int index;
    float u, volume;
};
void fold(const std::vector<Charge> &loads, float band, const Oil *colors, int count, const float *weight,
          int turns, uint32_t key) {
    if (loads.empty())
        return;
    struct Pass {
        float x, y, u, v;
    };
    std::array<Pass, 16> passes;
    for (int i = 0; i < turns; i++) {
        uint32_t k = key + 1717u * i;
        passes[i] = {pi * random_signed(k), pi * random_signed(k + 1), .361f + .084f * random_signed(k + 2),
                     .312f + .103f * random_signed(k + 3)};
    }
    auto source = [&](float u, float v) {
        for (int i = turns - 1; i >= 0; --i) {
            auto &a = passes[i];
            v -= a.v * std::sin(2 * pi * u + a.y);
            u -= a.u * std::sin(2 * pi * v + a.x);
        }
        return u - std::floor(u);
    };
    // Stratify more finely at the mouth of the ferrule, where a
    // short mark spends its charge. Probe above and below each layer.
    // The entrained homogeneous fraction stands for unresolved lamellae.
    constexpr int layers = 14, across = 2, into = 3;
    struct Sample {
        float at, h;
        int packet;
    };
    std::vector<Sample> slices;
    slices.reserve(loads.size() * across * into * layers);
    double total = 0, parts = std::accumulate(weight, weight + count, 0.);
    Oil average;
    for (int i = 0; i < count; i++)
        average.add(colors[i], float(weight[i] / parts));
    float held = std::exp(-.135f * turns - .014f * turns * turns);
    for (auto [i, u, q] : loads) {
        auto &a = tips[i];
        auto &pack = a.core.packets;
        pack.resize(layers);
        float dv = .061f * a.depth + .033f * a.row + .023f * a.channel;
        float du = .012f * a.root + .006f * a.depth;
        for (int j = 0; j < layers; j++) {
            float lo = sq(float(j) / layers), hi = sq(float(j + 1) / layers);
            float amount = q * (hi - lo);
            int step = layers - 1 - j;
            pack[step].add(average, amount * (1 - held));
            float h = amount * held / (across * into);
            for (int b = 0; b < across; b++)
                for (int c = 0; c < into; c++) {
                    float x = u + du + ((b + .5f) / across - .5f) / (columns * band);
                    float y = mix(lo, hi, (c + .5f) / into) + dv;
                    slices.push_back({source(x, y), h, i * layers + step});
                    total += h;
                }
        }
    }
    // Quantiles in *volume* coordinates, not equal numbers of samples.
    // The actual volume at each bristle is irregular and even a partial
    // dip must account for every constituent in the artist's recipe.
    std::sort(slices.begin(), slices.end(), [](const Sample &a, const Sample &b) {
        return a.at == b.at ? a.packet < b.packet : a.at < b.at;
    });
    int color = 0;
    double remaining = total * weight[0] / parts;
    for (const auto &s : slices) {
        Oil &packet = tips[s.packet / layers].core.packets[s.packet % layers];
        double h = s.h;
        while (color + 1 < count && h > remaining) {
            packet.add(colors[color], float(remaining));
            h -= remaining;
            remaining = total * weight[++color] / parts;
        }
        packet.add(colors[color], float(h));
        remaining -= h;
    }
    for (auto [i, u, q] : loads) {
        auto &a = tips[i];
        for (auto &m : a.core.packets)
            a.core.volume += m.h();
        prime(a, q);
    }
}
