// A trial retains previous page handles and snapshots each changed
// brush once, including ordered parcels on the steel.
struct Trial {
    Bounds bounds;
    bool recording = false;
    uint32_t unused = 0, free = 0, count = 0;
    double clock = 0, supply = 0, wipe = 0, pick = 0, flow = 0, loss = 0;
    std::vector<std::pair<int, Brush>> changed;
} undo;
void begin_trial() {
    undo.bounds = dirty;
    undo.unused = store.unused;
    undo.free = store.free_list;
    store.chunks.begin();
    store.tube.begin();
    bed.wet.begin();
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
void revert() noexcept {
    dirty = undo.bounds;
    bed.wet.revert();
    store.chunks.revert();
    store.tube.revert();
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
    undo.changed.clear();
}
