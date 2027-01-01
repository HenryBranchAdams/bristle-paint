// In the studio palette a hex colour uses the ten metamer components
// and a tube recipe uses five direct concentrations. Most paintings use
// the former almost everywhere. Preserve every bit of the actual mixture.
// A page with even one nonzero tube component also owns a direct plane.
struct Coats {
    static constexpr int direct = pigments == 14 ? 5 : 0;
    static constexpr int block = 128;
    struct Layer {
        std::array<float, Oil::size - direct> ink;
        float depth;
        uint32_t above, below;
        float h() const { return ink[0]; }
        float strength() const { return h() > 0 ? ink[1] / h() : 0; }
    };
    using Recipe = std::array<float, direct>;
    Pages<Layer, block> chunks;
    Pages<Recipe, block> tube;
    uint32_t unused = 1, free_list = 0;
    Layer &operator[](uint32_t id) {
        return chunks.write(id / block, [](auto &) {})[id % block];
    }
    const Layer &operator[](uint32_t id) const { return (*chunks.read(id / block))[id % block]; }
    Oil oil(uint32_t id) const {
        const auto &ink = (*this)[id].ink;
        Oil paint;
        std::copy_n(ink.begin(), 2, paint.v.begin());
        std::copy(ink.begin() + 2, ink.end(), paint.v.begin() + 2 + direct);
        if constexpr (direct) {
            if (auto *page = tube.read(id / block))
                std::copy_n((*page)[id % block].begin(), direct, paint.v.begin() + 2);
        }
        return paint;
    }
    void encode(uint32_t id, Layer &layer, const Oil &paint) {
        auto &ink = layer.ink;
        std::copy_n(paint.v.begin(), 2, ink.begin());
        std::copy(paint.v.begin() + 2 + direct, paint.v.end(), ink.begin() + 2);
        if constexpr (direct) {
            // A free-list slot may have held a recipe in its previous life.
            constexpr Recipe blank{};
            if (tube.read(id / block) || std::memcmp(paint.v.data() + 2, blank.data(), sizeof(Recipe))) {
                auto &page = tube.write(id / block, [](auto &) {});
                std::copy_n(paint.v.begin() + 2, direct, page[id % block].begin());
            }
        }
    }
    Oil take(uint32_t id, Layer &layer, float volume) {
        Oil paint = oil(id);
        auto part = paint.take(volume);
        encode(id, layer, paint);
        return part;
    }
    void add(uint32_t id, const Oil &other) {
        Oil paint = oil(id);
        paint.add(other);
        auto &layer = (*this)[id];
        encode(id, layer, paint);
        layer.depth += other.h();
    }
    uint32_t push(uint32_t previous, const Oil &material) {
        uint32_t id = free_list;
        if (id)
            free_list = (*this)[id].below;
        else {
            if (unused == UINT32_MAX)
                throw std::bad_alloc();
            if (unused / block == chunks.slots.size()) {
                chunks.slots.emplace_back();
                if constexpr (direct)
                    tube.slots.emplace_back();
            }
            id = unused++;
        }
        auto &next = (*this)[id];
        encode(id, next, material);
        next.depth = material.h();
        next.above = 0;
        next.below = previous;
        if (previous) {
            next.depth += (*this)[previous].depth;
            (*this)[previous].above = id;
        }
        return id;
    }
    void discard(uint32_t &id) {
        auto &last = (*this)[id];
        uint32_t next = last.below;
        last.below = free_list;
        free_list = id;
        id = next;
        if (id)
            (*this)[id].above = 0;
    }
};
