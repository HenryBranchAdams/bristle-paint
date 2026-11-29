// Appended by the bench compiler. Nothing here enters the released kernel.
// A roller stores a bounded ring of native wet-tool parcels, one per contact
// row and angular sector. Axle motion and phase are supplied by the bench.
struct TrialBrayer {
    int width, sectors;
    double compliance_um;
    std::vector<WetTool> bins;

    TrialBrayer(int width_, int sectors_, double capacity, double compliance)
        : width(width_), sectors(sectors_), compliance_um(compliance),
          bins(size_t(width_) * sectors_, WetTool{
              0, 0., 0., capacity / (width_ * sectors_), 0, {}}) {}
};

extern "C" {
TrialBrayer *trial_brayer_create(int width, int sectors, double capacity, double compliance) {
    try {
        return new TrialBrayer(width, sectors, capacity, compliance);
    } catch (const std::bad_alloc &) {
        return nullptr;
    }
}

void trial_brayer_destroy(TrialBrayer *brayer) { delete brayer; }

void trial_brayer_wipe(Engine *e, TrialBrayer *brayer) {
    for (auto &bin : brayer->bins) {
        e->waste += bin.retained.amount;
        e->wiped_tracer += bin.retained.tag;
        bin.retained = {};
    }
}

void trial_brayer_load(Engine *e, TrialBrayer *brayer, uint32_t tint, double fill,
                      float tracer, int low, int high) {
    Color color = pigment(rgb(tint));
    color.tracer = tracer;
    Paint sample;
    sample.add(1., color);
    for (int i = low * brayer->width; i < high * brayer->width; ++i) {
        auto &bin = brayer->bins[i];
        double charge = std::min(bin.capacity * fill, bin.capacity - bin.retained.amount);
        if (charge <= 0.) continue;
        bin.retained.add(sample, 0., charge, charge);
        e->supplied += charge;
        e->supplied_tracer += charge * tracer;
    }
}

double trial_brayer_begin(Engine *e) {
    ++e->stroke_number;
    e->transferred_in = e->transferred_out = e->picked_tracer = e->deposited_tracer = 0.;
    e->squeezed_volume = e->squeezed_donor = e->lift_film = e->pickup_film = e->interhair_print = e->edge_bead = 0.;
    e->moving_film = e->pinned_foot = {};
    e->gap_status.fill(0);
    e->peeling_supply.fill(0);
    return e->time;
}

void trial_brayer_column(Engine *e, TrialBrayer *brayer, int sector, int x, int first_y,
                        double pressure, double now) {
    e->last_sample_time = float(now);
    if (x < 0 || x >= e->w || pressure <= 0.) return;
    const int start = std::max(0, first_y);
    const int end = std::min(e->h, first_y + brayer->width);
    if (start >= end) return;
    double crest = e->free_surface_um(e->canvas[size_t(start) * e->w + x]);
    for (int y = start + 1; y < end; ++y)
        crest = std::max(crest, e->free_surface_um(e->canvas[size_t(y) * e->w + x]));
    for (int y = start; y < end; ++y) {
        const double height = e->free_surface_um(e->canvas[size_t(y) * e->w + x]);
        // The simple axle sits at the highest encountered site. Compliance is
        // a linear bearing window, not a calibrated pressure/deflection law.
        const double bearing = pressure * std::max(0., 1. - (crest - height) /
                                                       (pressure * brayer->compliance_um));
        if (bearing <= 0.) continue;
        auto &bin = brayer->bins[size_t(sector) * brayer->width + y - first_y];
        const double starting_load = bin.retained.amount;
        // Pool the pickup from the pre-existing canvas separately, so this
        // contact never collects its own print or immediately reprints pickup.
        auto pickup = e->tool_take(x, y, .9 * bearing * (bin.capacity - starting_load), now);
        e->tool_release(bin, x, y, .82 * bearing * starting_load, now);
        bin.retained.add_fraction(pickup, 1.);
        e->transferred_in += pickup.amount;
        e->picked_tracer += pickup.tag;
    }
}

void trial_brayer_end(Engine *e, double time) {
    e->last_sample_time = float(time);
    e->finish_time(time);
}

void trial_brayer_snapshot(TrialBrayer *brayer, double *state, bool restore) {
    for (auto &bin : brayer->bins) {
        auto &p = bin.retained;
        if (restore)
            p = {state[0], state[1], state[2], state[3], state[4], state[5], state[6], float(state[7])};
        else {
            const double fields[]{p.amount, p.wet, p.film, p.red, p.green, p.blue, p.tag, p.workable_until};
            std::copy_n(fields, 8, state);
        }
        state += 8;
    }
}
}
