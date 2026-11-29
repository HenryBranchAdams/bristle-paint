    void brayer_column(WetTool &tool, int sector, int x, int first_y, double pressure, double now) {
        last_sample_time = float(now);
        if (x < 0 || x >= w || pressure <= 0.) return;
        auto &brayer = tool.brayer;
        const int start_y = std::max(0,first_y);
        const int end_y = std::min(h,first_y + brayer.width);
        if (start_y >= end_y) return;
        double crest = free_surface_um(canvas[size_t(start_y) * w + x]);
        for (int y = start_y + 1; y < end_y; ++y)
            crest = std::max(crest,free_surface_um(canvas[size_t(y) * w + x]));
        const double capacity = tool.bin_capacity();
        for (int y = start_y; y < end_y; ++y) {
            const double height = free_surface_um(canvas[size_t(y) * w + x]);
            // A linear bearing window below the highest site under the axle.
            const double bearing = pressure * std::max(0.,1. - (crest - height) /
                                                        (pressure * brayer.compliance_um));
            if (bearing <= 0.) continue;
            auto &bin = brayer.bins[size_t(sector) * brayer.width + y - first_y];
            const double starting_load = bin.amount;
            // Collect from the old canvas, print from the old charge, then retain pickup.
            auto pickup = tool_take(x,y,.9 * bearing * (capacity - starting_load),now);
            tool_release(bin,false,x,y,.82 * bearing * starting_load,now);
            bin.add_fraction(pickup,1.);
            transferred_in += pickup.amount;
            picked_tracer += pickup.tag;
        }
    }

    void brayer_stroke(WetTool &tool, const Pose *poses, int count, Observer observe, double interval) {
        auto &brayer = tool.brayer;
        const double start = time;
        const auto wrap = [&](double arc) {
            const double circumference = brayer.circumference_px;
            const double phase = std::fmod(arc,circumference);
            if (phase >= 0.) return phase;
            return std::min(phase + circumference,std::nextafter(circumference,0.));
        };
        if (observe) observe(0.);
        double anchor_x = poses[0].x * pixels_per_unit;
        double anchor_phase = brayer.phase_px;
        double next = interval;
        for (int i = 1; i < count; ++i) {
            const Pose &a = poses[i-1], &b = poses[i];
            const double x0 = a.x * pixels_per_unit, x1 = b.x * pixels_per_unit;
            const double dx = x1 - x0;
            if (a.pressure <= 0. && b.pressure <= 0.) {
                anchor_x = x1;
                anchor_phase = brayer.phase_px;
                continue;
            }
            if (dx == 0.) continue;
            const int first_y = int(std::lround(a.y * pixels_per_unit)) - brayer.width / 2;
            const int step = dx > 0. ? 1 : -1;
            const auto boundary = [&](double x) {
                return int(step > 0 ? std::ceil(x - .5) : std::floor(x - .5));
            };
            // Visit canvas columns at their centers. Off-canvas travel still rotates the cylinder.
            const auto clip = [&](int column) {
                return step > 0 ? std::clamp(column,0,w) : std::clamp(column,-1,w-1);
            };
            const int end = clip(boundary(x1));
            for (int x = clip(boundary(x0)); x != end; x += step) {
                const double distance = x + .5 - x0;
                const double u = distance / dx;
                const double pressure = a.pressure + (b.pressure - a.pressure) * u;
                const double ms = a.ms + (b.ms - a.ms) * u;
                // The signed distance from one contact origin avoids phase drift at added vertices.
                const double arc = wrap(anchor_phase + (x + .5 - anchor_x));
                brayer.phase_px = arc;
                const int sector = std::min(brayer.sectors - 1,
                                           int(arc * brayer.sectors / brayer.circumference_px));
                brayer_column(tool,sector,x,first_y,pressure,start + ms / 1000.);
                if (observe && ms >= next) {
                    observe(ms);
                    next = (std::floor(ms / interval) + 1.) * interval;
                }
            }
            brayer.phase_px = wrap(anchor_phase + (x1 - anchor_x));
        }
        const double end_ms = poses[count-1].ms;
        last_sample_time = float(start + end_ms / 1000.);
        finish_time(start + end_ms / 1000.);
        if (observe) observe(end_ms);
    }
