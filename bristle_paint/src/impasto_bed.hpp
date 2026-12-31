// The linen is immutable. After a drying operation only the solid
// relief, roughness and optical boundary survive, exactly as in the
// original coating solver. Do not keep an empty Oil and layer links at
// every fixed cell. A fresh wet page is hydrated from this solid bed.
struct Bed {
    static constexpr int block = 128;
    using Band = std::array<uint16_t, 31>;
    using Moments = std::array<V3, block>;
    struct Solid {
        std::array<float, block> dry, alpha;
        std::array<Band, block> light;
        std::unique_ptr<Moments> moments;
    };
    int count;
    bool dried = false;
    std::shared_ptr<std::vector<float>> linen;
    Pages<Site, block> wet;
    std::vector<std::shared_ptr<Solid>> base;
    explicit Bed(int size) : count(size), wet((size + block - 1) / block), base(wet.slots.size()) {}
    int size() const { return count; }
    int extent(int page) const { return std::min(count - page * block, block); }
    const Band *spectrum(int i) const {
        auto &p = base[i / block];
        return p ? &p->light[i % block] : nullptr;
    }
    V3 moment(int i) const {
        auto &p = base[i / block];
        return p && p->moments ? (*p->moments)[i % block] : V3{};
    }
    void solid(int i, Site &c) const {
        if (linen)
            c.ground = (*linen)[i];
        if (auto &p = base[i / block]) {
            c.dry = p->dry[i % block];
            c.dry_alpha = p->alpha[i % block];
        }
    }
    Site operator[](int i) const {
        if (const auto *cells = wet.read(i / block))
            return (*cells)[i % block];
        Site c;
        solid(i, c);
        return c;
    }
    Site &operator[](int i) {
        int page = i / block;
        auto &cells = wet.write(page, [&](auto &v) {
            if (linen || base[page])
                for (int j = 0; j < extent(page); j++)
                    solid(page * block + j, v[j]);
        });
        return cells[i % block];
    }
    void inventory(double &fluid, double &fixed) const {
        for (int j = 0; j < int(wet.slots.size()); j++) {
            if (const auto *p = wet.read(j))
                for (int k = 0; k < extent(j); k++)
                    fluid += (*p)[k].wet();
            if (auto &p = base[j])
                for (int k = 0; k < extent(j); k++)
                    fixed += p->dry[k];
        }
    }
};
