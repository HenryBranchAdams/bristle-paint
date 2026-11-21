// Experimental stage exchange. Build this translation unit only in the benchmark.
#include "../engine/src/bristle.cpp"

extern "C" int trial_import_receiver(Engine *dst, const Engine *src, int index) {
    if (dst->supplied != 0 || dst->stroke_number != 0 || dst->ridge.enabled() ||
        src->ridge.enabled() || dst->seed != src->seed ||
        unsigned(index) >= dst->brushes.size() || unsigned(index) >= src->brushes.size())
        return 0;
    Brush &target = dst->brushes[index];
    const Brush &original = src->brushes[index];
    if (target.width != original.width || target.hairs.size() != original.hairs.size())
        return 0;
    for (size_t i = 0; i < target.hairs.size(); ++i) {
        const Hair &a = target.hairs[i], &b = original.hairs[i];
        if (a.u != b.u || a.v != b.v || a.tip_capacity != b.tip_capacity ||
            a.belly_capacity != b.belly_capacity || a.skin_capacity != b.skin_capacity)
            return 0;
    }
    target = original; // All geometry, wet feet, coatings and four finite stores.
    dst->time = src->time;
    dst->stroke_number = src->stroke_number;
    for (const Hair &a : target.hairs) {
        for (const Paint *p : {&a.tip, &a.belly, &a.skin, &a.pocket}) {
            dst->supplied += p->amount;
            dst->supplied_tracer += double(p->amount) * p->color.tracer;
        }
    }
    return 1;
}

// Refine a completed paint bed as piecewise constant layer depths. Each child
// keeps the separately sampled relief and contact texture of its own ground.
extern "C" int trial_import_bed(Engine *dst, const Engine *src) {
    int ratio = dst->pixels_per_unit / src->pixels_per_unit;
    if (ratio < 1 || ratio * src->pixels_per_unit != dst->pixels_per_unit ||
        dst->w != ratio * src->w || dst->h != ratio * src->h ||
        dst->seed != src->seed || dst->stroke_number || dst->supplied ||
        dst->ridge.enabled() || src->ridge.enabled() || src->layers.width || dst->layers.width)
        return 0;
    for (int y = 0; y < dst->h; ++y) {
        for (int x = 0; x < dst->w; ++x) {
            Cell &target = dst->canvas[size_t(y) * dst->w + x];
            const Cell &parent = src->canvas[size_t(y / ratio) * src->w + x / ratio];
            float bed = target.bed, ground = target.ground_um, tooth = target.tooth;
            target = parent;
            target.bed = bed;
            target.ground_um = ground;
            target.tooth = tooth;
        }
    }
    dst->brushes = src->brushes;
    dst->stroke_number = src->stroke_number;
    dst->time = src->time;
    dst->paper_paint = src->paper_paint;
    dst->supplied = src->supplied;
    dst->waste = src->waste;
    dst->supplied_tracer = src->supplied_tracer;
    dst->wiped_tracer = src->wiped_tracer;
    return 1;
}
