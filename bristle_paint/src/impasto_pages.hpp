// The spatial index always refers to the same full-pitch cell. Page
// boundaries have no physical meaning. Untouched pages cost one handle.
// A branch copies the directory, then detaches pages on first write.
// Trials use the same barrier, remembering the previous handles even
// when a stroke recycles free-list entries or revisits a buried layer.
template<class T, int N>
struct Pages {
    using Block = std::array<T, N>;
    struct Page {
        std::shared_ptr<Block> data;
        bool saved = false;
    };
    std::shared_ptr<Depot> depot;
    // One kept mark can pin a slab of discarded alternatives. Trial
    // pages therefore have a separate lifetime. Use the heap for RAM
    // and preserve the scratch setting for very large buried stacks.
    std::shared_ptr<Depot> temporary;
    std::vector<Page> slots;
    std::vector<std::pair<size_t, std::shared_ptr<Block>>> history;
    size_t prior = 0;
    bool recording = false;
    explicit Pages(size_t size = 0) : slots(size) {}
    void begin() {
        prior = slots.size();
        recording = true;
    }
    void revert() noexcept {
        for (auto &entry : history)
            slots[entry.first] = {std::move(entry.second), false};
        history.clear();
        temporary.reset();
        slots.resize(prior);
        recording = false;
    }
    const Block *read(size_t page) const { return slots[page].data.get(); }
    std::shared_ptr<Block> allocate() {
        if (!recording)
            return depot->page<Block>();
        if (depot->directory.empty())
            return std::make_shared<Block>();
        if (!temporary)
            temporary = std::make_shared<Depot>(depot->directory);
        return temporary->page<Block>();
    }
    template<class Init>
    Block &write(size_t page, const Init &init) {
        auto &s = slots[page];
        auto &ptr = s.data;
        if (recording && !s.saved) {
            history.emplace_back(page, ptr);
            s.saved = true;
        }
        if (!ptr) {
            ptr = depot ? allocate() : std::make_shared<Block>();
            init(*ptr);
        } else if (!ptr.unique()) {
            if (depot) {
                auto copy = allocate();
                *copy = *ptr;
                ptr = std::move(copy);
            } else
                ptr = std::make_shared<Block>(*ptr);
        }
        return *ptr;
    }
};

// Sparse scratch lookup for the active film solve. Never copy a full
// panel of -1s on fork. An in-progress native solve can still be copied.
struct ContactIndex {
    static constexpr int block = 2048;
    using Page = std::array<int, block>;
    std::vector<std::unique_ptr<Page>> pages;
    size_t count = 0;
    ContactIndex() = default;
    ContactIndex(const ContactIndex &src) : pages(src.pages.size()), count(src.count) {
        if (count)
            for (size_t i = 0; i < pages.size(); i++)
                if (src.pages[i])
                    pages[i] = std::make_unique<Page>(*src.pages[i]);
    }
    bool empty() const { return pages.empty(); }
    void resize(size_t size, int) { pages.resize((size + block - 1) / block); }
    int operator[](int i) const {
        auto &p = pages[i / block];
        return p ? (*p)[i % block] : -1;
    }
    void put(int i, int index) {
        auto &p = pages[i / block];
        if (!p) {
            p = std::make_unique<Page>();
            p->fill(-1);
        }
        (*p)[i % block] = index;
        ++count;
    }
    void erase(int i) {
        (*pages[i / block])[i % block] = -1;
        --count;
    }
};
