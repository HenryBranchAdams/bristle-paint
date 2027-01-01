// A panel-wide stroke can touch tens of millions of cells. A single
// growing vector momentarily holds both the old and doubled buffers.
// Segment only the scratch list, preserving insertion and reduction order.
template<class T>
struct Worklist {
    static constexpr size_t block = 1024;
    using Block = std::array<T, block>;
    static constexpr size_t keep = (8u << 20) / sizeof(Block);
    std::vector<std::shared_ptr<Block>> pages;
    std::unique_ptr<Depot> overflow;
    size_t count = 0;
    Worklist() = default;
    Worklist(const Worklist &a) : count(a.count) {
        for (size_t i = 0; i < count; i += block)
            pages.push_back(std::make_shared<Block>(*a.pages[i / block]));
    }
    size_t size() const { return count; }
    size_t capacity() const { return pages.size() * block; }
    bool empty() const { return count == 0; }
    void shrink_to_fit() { pages.resize((count + block - 1) / block); }
    void clear() {
        count = 0;
        overflow.reset();
        if (pages.size() > keep)
            pages.resize(keep);
    }
    T &operator[](size_t i) { return (*pages[i / block])[i % block]; }
    const T &operator[](size_t i) const { return (*pages[i / block])[i % block]; }
    T &back() { return (*this)[count - 1]; }
    void push_back(const T &v) {
        if (count == capacity()) {
            if (pages.size() >= keep && !overflow)
                overflow = std::make_unique<Depot>();
            pages.push_back(overflow ? overflow->page<Block>() : std::make_shared<Block>());
        }
        (*this)[count++] = v;
    }
    void emplace_back() { push_back({}); }
    struct Iterator {
        Worklist &list;
        size_t position;
        T &operator*() { return list[position]; }
        bool operator!=(const Iterator &b) const { return position != b.position; }
        void operator++() { ++position; }
    };
    Iterator begin() { return {*this, 0}; }
    Iterator end() { return {*this, count}; }
};
