// Output rows are disjoint. All state shared by the row callback must be
// immutable for the duration of the call, and the callback must not throw.
template<class Row>
void render_rows(int first, int rows, int columns, const Row &row, unsigned min_sites = 131072u) {
    constexpr unsigned max_workers = 8;
    const unsigned sites = unsigned(rows) * unsigned(columns);
    if (sites < min_sites || rows < 2) {
        for (int i = first; i < first + rows; ++i) row(i);
        return;
    }
    static const unsigned capacity = std::thread::hardware_concurrency();
    const char *override = std::getenv("BRISTLE_RENDER_THREADS");
    const unsigned limit = override && override[0] >= '1' && override[0] <= '8' && !override[1]
        ? unsigned(override[0] - '0') : std::max(1u, capacity);
    // More costly observations can opt into smaller batches. At the
    // crossover there must be enough work to give at least two workers.
    const unsigned batch = std::clamp(min_sites / 2, 1u, 65536u);
    const unsigned count = std::min({max_workers, limit, std::max(1u, sites / batch), unsigned(rows)});
    if (count <= 1) {
        for (int i = first; i < first + rows; ++i) row(i);
        return;
    }
    auto range = [&](unsigned worker) {
        const int begin = first + int(unsigned(rows) * worker / count);
        const int end = first + int(unsigned(rows) * (worker + 1) / count);
        for (int i = begin; i < end; ++i) row(i);
    };
    std::array<std::thread, max_workers - 1> workers;
    unsigned started = 0;
    try {
        for (; started < count - 1; ++started)
            workers[started] = std::thread(range, started);
    } catch (const std::system_error &) {
        // Thread creation can fail under process limits; finish unclaimed
        // rows on the caller while joining only successfully started threads.
    } catch (const std::bad_alloc &) {}
    for (unsigned i = started; i < count; ++i) range(i);
    for (unsigned i = 0; i < started; ++i) workers[i].join();
}
