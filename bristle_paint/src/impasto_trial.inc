// A trial paints on the live wet panel. Log the preimage of a column
// once per contact pass, including its stratigraphy. Quarantine the
// free list until rollback. New allocations can reuse layers discarded
// in this trial but cannot change any older idle slot. Log brushes only
// on first use, including their ordered capillary contents.
struct Trial {
    Bounds bounds;
    bool recording = false;
    uint32_t unused = 0, free = 0, count = 0;
    double clock = 0, supply = 0, wipe = 0, pick = 0, flow = 0, loss = 0;
    std::vector<std::pair<int, Site>> sites;
    std::vector<std::pair<uint32_t, Coats::Layer>> layers;
    std::vector<std::pair<int, Brush>> changed;
} undo;
void begin_trial() {
    undo.bounds = dirty;
    undo.unused = store.unused;
    undo.free = store.free_list;
    store.free_list = 0;
    undo.count = stroke;
    undo.clock = elapsed;
    undo.supply = supplied;
    undo.wipe = wiped;
    undo.pick = picked;
    undo.flow = moved;
    undo.loss = missed;
    undo.recording = true;
}
Brush &use(int index) {
    if (undo.recording) {
        for (const auto &a : undo.changed)
            if (a.first == index)
                return brushes[index];
        undo.changed.emplace_back(index, brushes[index]);
    }
    return brushes[index];
}
void capture(int i) {
    auto &c = bed[i];
    undo.sites.emplace_back(i, c);
    for (auto id = c.head; id; id = store[id].below)
        undo.layers.emplace_back(id, store[id]);
}
void revert() noexcept {
    dirty = undo.bounds;
    for (auto i = undo.sites.rbegin(); i != undo.sites.rend(); ++i)
        bed[i->first] = i->second;
    for (auto i = undo.layers.rbegin(); i != undo.layers.rend(); ++i)
        store[i->first] = i->second;
    for (auto &b : undo.changed)
        brushes[b.first] = std::move(b.second);
    store.unused = undo.unused;
    store.free_list = undo.free;
    stroke = undo.count;
    elapsed = undo.clock;
    supplied = undo.supply;
    wiped = undo.wipe;
    picked = undo.pick;
    moved = undo.flow;
    missed = undo.loss;
    undo.recording = false;
    undo.sites.clear();
    undo.layers.clear();
    undo.changed.clear();
}
