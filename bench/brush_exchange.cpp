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

// Known-thickness blue drawdown, including the limiting case after removal of
// the last covering coat. Layer depths are per unit area, not per pixel.
extern "C" int trial_blue_stripe(Engine *e, double depth, int layer, int period) {
    if ((period != 0 && period != 1 && period != 4) || e->supplied || depth <= 0 || layer < 0 || layer > 3 ||
        e->w < 70 * e->pixels_per_unit || e->h < 50 * e->pixels_per_unit)
        return 0;
    Color blue = pigment(rgb(0x204cb8));
    blue.tracer = 1;
    const int scale = e->pixels_per_unit;
    auto ridge_integral = [period](double x) {
        double cycles = std::floor(x / period);
        return cycles * period + 2 * std::min(x - cycles * period, .5 * period);
    };
    for (int y = 24 * scale; y < 50 * scale; ++y) {
        for (int x = 5 * scale; x < 70 * scale; ++x) {
            Cell &c = e->canvas[size_t(y) * e->w + x];
            double height = depth;
            if (period && x < 69 * scale) {
                double left = double(x) / scale - 5;
                height *= scale * (ridge_integral(left + 1. / scale) - ridge_integral(left));
            }
            if (layer == 2) {
                c.bound = c.bound_tracer = float(height);
                c.base = optics.coat(c.base, blue, height, 0);
            } else if (layer == 3) {
                c.buried.add(float(height * .5), blue);
                c.exposed.add(float(height * .5), blue);
            } else {
                Paint &paint = layer == 0 ? c.exposed : c.buried;
                paint.add(float(height), blue);
            }
        }
    }
    e->supplied = e->paper_paint = e->supplied_tracer = 65 * 26 * double(float(depth));
    return 1;
}

// Recreate only the measured mobile donor-depth field as fresh blue. All variants
// share the same age and coat order for the receiving brush.
extern "C" int trial_seed_wet_blue(Engine *e, const float *depth, size_t count, uint32_t color) {
    if (e->supplied || e->stroke_number || count != e->canvas.size())
        return 0;
    for (size_t i = 0; i < count; ++i)
        if (!std::isfinite(depth[i]) || depth[i] < 0)
            return 0;
    Color blue = pigment(rgb(color));
    blue.tracer = 1;
    double volume = 0;
    for (size_t i = 0; i < count; ++i) {
        e->canvas[i].exposed.add(depth[i], blue);
        volume += depth[i] * e->cell_area;
    }
    e->supplied = e->supplied_tracer = e->paper_paint = volume;
    return 1;
}

// Change only the active swept-tip release law inside an observed stroke.
// The next stroke obtains its normal feed settings from its brush again.
extern "C" void trial_unmeter_active_tip(Engine *e) {
    if (e->contact_feed.active())
        e->contact_feed.wet_length_widths = 1e-8;
}

// Set untagged underpaint with a prescribed firm interface. At fill=0 the
// coat conforms to the ground. At fill=1 its upper surface is level.
extern "C" int trial_level_undercoat(Engine *e, double top_um, double fill) {
    if (e->stroke_number || e->ridge.enabled() || e->full_indent_um <= 0 || fill < 0 || fill > 1) return 0;
    for (const Cell &cell : e->canvas)
        if (fill*cell.ground_um > top_um || cell.bound > 0) return 0;
    double added = 0;
    for (Cell &cell : e->canvas) {
        cell.bound = float((top_um - fill*cell.ground_um) / e->paint_unit_um);
        added += cell.bound * e->cell_area;
    }
    e->paper_paint += added;
    e->supplied += added;
    return 1;
}

// Read the contact solver's interpolated interfaces at specified physical
// positions without changing the painted cell or the state of any bristle.
extern "C" void trial_interfaces(Engine *e, const double *xy, size_t n, double *out) {
    for (size_t i = 0; i < n; ++i) {
        auto heights = e->interfaces_at(xy[2*i], xy[2*i+1], float(e->time));
        out[2*i] = heights.first;
        out[2*i+1] = heights.second;
    }
}

// Lay a prescribed fresh, untagged coat above a seeded wet blue film.
// Keep separate strata so a shallow contact can stop within the cover.
extern "C" int trial_seed_fresh_cover(Engine *e, const float *depth, size_t n, uint32_t color) {
    if (e->stroke_number || n != e->canvas.size() || e->supplied != e->supplied_tracer)
        return 0;
    for (size_t i = 0; i < n; ++i)
        if (depth[i] < 0 || !std::isfinite(depth[i]) || e->canvas[i].pass.amount > 0)
            return 0;
    double added = 0;
    Color tint = pigment(rgb(color));
    for (size_t i = 0; i < n; ++i) {
        e->canvas[i].pass.add(depth[i], tint);
        added += depth[i] * e->cell_area;
    }
    e->paper_paint += added;
    e->supplied += added;
    return 1;
}
