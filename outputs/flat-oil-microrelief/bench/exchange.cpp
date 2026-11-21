// Laboratory-only interchange between stroke boundaries in otherwise intact replays.
#include "../agent/src/bristle.cpp"

extern "C" int experiment_copy(Engine *dest, const Engine *source) {
    if (!dest || !source || dest->trace || source->trace ||
        dest->w != source->w || dest->h != source->h)
        return 0;
    try {
        *dest = *source;
        return 1;
    } catch (...) {
        return 0;
    }
}

extern "C" int experiment_exchange(Engine *dest, const Engine *source) {
    if (!dest || !source || dest->trace || source->trace ||
        dest->brushes.size() != 1 || source->brushes.size() != 1 ||
        dest->stroke_number != source->stroke_number || dest->time != source->time)
        return 0;
    auto &old = dest->brushes.front();
    const auto &incoming = source->brushes.front();
    if (incoming.width != old.width || old.hairs.size() != incoming.hairs.size())
        return 0;
    double entering = 0, leaving = 0, entering_tag = 0, leaving_tag = 0;
    auto inventory = [](const Hair &hair, double &total, double &tag) {
        for (const Paint *p : {&hair.tip, &hair.belly, &hair.skin, &hair.pocket}) {
            total += p->amount;
            tag += double(p->amount) * p->color.tracer;
        }
    };
    for (size_t i = 0; i < old.hairs.size(); ++i) {
        if (incoming.hairs[i].u != old.hairs[i].u || incoming.hairs[i].v != old.hairs[i].v)
            return 0;
        inventory(old.hairs[i], leaving, leaving_tag);
        inventory(incoming.hairs[i], entering, entering_tag);
    }
    try {
        old = incoming;
    } catch (...) {
        return 0;
    }
    // Ledger adjustment for the explicit import. No material is written to a cell.
    dest->supplied += entering - leaving;
    dest->supplied_tracer += entering_tag - leaving_tag;
    return 1;
}

extern "C" int experiment_geometry(const Engine *source, float *out, int capacity) {
    const auto &hairs=source->brushes.front().hairs;
    if (!out || capacity<int(hairs.size()))
        return int(hairs.size());
    for (const Hair &a : hairs) {
        *out++=a.reach;
        *out++=a.radius;
    }
    return int(hairs.size());
}
