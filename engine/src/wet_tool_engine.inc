    bool tool_site(int x, int y) const {
        return x >= 0 && y >= 0 && x < w && y < h;
    }

    int tool_workable_strata(size_t index) const {
        auto fixed = curing.find(index);
        if (fixed == curing.end()) return 3;
        if (fixed->second.strata[2].amount > 0) return 1;
        if (fixed->second.strata[1].amount > 0) return 2;
        return 3;
    }

    double tool_available(int x, int y, double now) {
        const size_t index = size_t(y)*w+x;
        Cell &c = canvas[index];
        settle_workable(c,float(now));
        const int strata = tool_workable_strata(index);
        const auto depth = [](const Paint &paint, double roundoff) {
            return std::max(0., double(paint.amount) + roundoff);
        };
        double available = depth(c.pass,c.pass_roundoff);
        if (strata >= 2) available += depth(c.exposed,c.exposed_roundoff);
        if (strata >= 3) available += depth(c.buried,c.buried_roundoff);
        return available * cell_area;
    }

    // Tool parcels use volume. Canvas strata and the pressure solver use cell depth.
    RidgeFlow::Mixture tool_take(int x, int y, double volume, double now) {
        RidgeFlow::Mixture parcel, result;
        if (!tool_site(x,y) || volume <= 0) return result;
        size_t index = size_t(y)*w+x;
        Cell &c = canvas[index];
        settle_workable(c,float(now));
        const int strata = tool_workable_strata(index);
        double budget = volume/cell_area;
        const double height = RidgeFlow::height(c);
        lift_wet(c.pass,c.pass_roundoff,c.pass_film,budget,parcel);
        if (strata >= 2)
            lift_wet(c.exposed,c.exposed_roundoff,c.exposed_film,budget,parcel);
        if (strata >= 3)
            lift_buried(c,budget,parcel);
        if (parcel.amount > 0) {
            c.rubbed *= float(std::max(0.,1.-parcel.amount/height));
            ridge.mark(x,y);
            result.add_fraction(parcel,cell_area);
            paper_paint -= result.amount;
        }
        return result;
    }

    void tool_place(int x, int y, const RidgeFlow::Mixture &parcel, double now, bool ordered_contact=false) {
        receive_displacement(x,y,parcel,1./cell_area,true,float(now),0,0,ordered_contact);
        paper_paint += parcel.amount;
    }

    double tool_collect(WetTool &tool, int x, int y, double volume, double now) {
        auto parcel = tool_take(x,y,std::min(volume,tool.capacity-tool.retained.amount),now);
        tool.retained.add_fraction(parcel,1.);
        transferred_in += parcel.amount;
        picked_tracer += parcel.tag;
        return parcel.amount;
    }

    double tool_release(RidgeFlow::Mixture &retained, bool ordered_contact,
                        int x, int y, double volume, double now) {
        if (!tool_site(x,y) || volume <= 0 || retained.amount <= 0) return 0;
        double fraction = std::min(volume/retained.amount,1.);
        RidgeFlow::Mixture parcel, remainder;
        parcel.add_fraction(retained,fraction);
        remainder.add_fraction(retained,1.-fraction);
        retained = remainder;
        parcel.wet = parcel.amount;
        parcel.workable_until = deposition_clock ? float(now) + 12.f * open_seconds : 0.f;
        tool_place(x,y,parcel,now,ordered_contact);
        transferred_out += parcel.amount;
        deposited_tracer += parcel.tag;
        return parcel.amount;
    }

    double tool_release(WetTool &tool, int x, int y, double volume, double now) {
        return tool_release(tool.retained,tool.kind == 2,x,y,volume,now);
    }

    double tool_push(int x, int y, int target_x, int target_y, double volume, double now) {
        if (!tool_site(target_x,target_y) || (x == target_x && y == target_y)) return 0;
        auto parcel = tool_take(x,y,volume,now);
        if (parcel.amount > 0)
            tool_place(target_x,target_y,parcel,now);
        squeezed_volume += parcel.amount;
        squeezed_donor += parcel.tag;
        return parcel.amount;
    }

#ifdef BRISTLE_KNIFE_CONTACT
#include "knife_contact.inc"
#endif
#ifdef BRISTLE_PAD_CONTACT
#include "pad_contact.inc"
#endif

#ifdef BRISTLE_SPONGE_CONTACT
#include "sponge_contact.inc"
#endif
#ifdef BRISTLE_BRAYER_CONTACT
#include "brayer_contact.inc"
#endif

    void wet_tool_stroke(WetTool &tool, const Pose *poses, int count, Observer observe, double interval) {
        ++stroke_number;
        const double start = time;
        transferred_out = transferred_in = picked_tracer = deposited_tracer = 0;
        squeezed_volume = squeezed_donor = lift_film = pickup_film = interhair_print = edge_bead = 0;
        moving_film = pinned_foot = {};
        gap_status.fill(0);
        peeling_supply.fill(0);
#ifdef BRISTLE_BRAYER_CONTACT
        if (tool.kind == brayer_kind) {
            brayer_stroke(tool,poses,count,observe,interval);
            return;
        }
#endif
        const bool oil_smooth = tool.oil_smooth_knife();
        double film_age_ms = 0., film_distance = 0., held_pressure = 0.;
        auto advance = [&](const Pose &previous, const Pose &pose) {
            const double now = start + pose.ms*.001;
            ridge.advance(canvas,now,open_seconds);
            last_sample_time = float(now);
            if (pose.pressure <= 0) return;
            WetToolStep step{previous,pose,now,pose.ms-previous.ms,
                             std::hypot(pose.x-previous.x,pose.y-previous.y),previous.pressure <= 0};
#ifdef BRISTLE_KNIFE_CONTACT
            if (tool.kind == 0) {
                if (oil_smooth) {
                    if (step.touchdown) film_age_ms=film_distance=0.;
                    film_age_ms+=step.elapsed_ms;
                    film_distance+=step.distance;
                    step.bearing_time_ms=film_age_ms;
                    step.bearing_travel=film_distance;
                    if (step.touchdown) held_pressure = pose.pressure;
                    held_pressure = pose.pressure + std::max(0., held_pressure - pose.pressure)
                        * std::exp(-step.elapsed_ms / 1093.75);
                    step.held_lip_pressure = held_pressure;
                }
                knife_contact(tool,step);
            }
#endif
#ifdef BRISTLE_PAD_CONTACT
            if (tool.kind == 1) pad_contact(tool,step);
#endif
#ifdef BRISTLE_SPONGE_CONTACT
            if (tool.kind == 2) sponge_contact(tool,step);
#endif
        };
        Pose hover = poses[0];
        hover.pressure = 0;
        advance(hover,poses[0]);
        if (observe) observe(0);
        double next = interval;
        for (int i=1; i<count; ++i) {
            const Pose &a = poses[i-1], &b = poses[i];
            const double turn = std::remainder(b.angle-a.angle,360.);
            const double length = std::hypot(b.x-a.x,b.y-a.y);
            const double span = b.ms-a.ms;
            const double extent = std::max(tool.width,tool.depth);
            const bool contact = a.pressure > 0 || b.pressure > 0;
            const double sweep = length + extent * (std::abs(turn)*pi/360.
                + .3*std::abs(b.pressure-a.pressure) + .2*std::abs(b.lean-a.lean));
            const bool feathered_knife = oil_smooth && (a.lean != 0. || b.lean != 0.);
            const double sample_span = feathered_knife ? .36 : .72;
            const int n = contact ? std::max(int(std::ceil(sweep/sample_span)),
                int(std::ceil(std::clamp(span/12.5,1.,64.)))) : 1;
            Pose prior = a;
            for (int j=1; j<=n; ++j) {
                double u = double(j)/n;
                Pose p{a.ms+u*span,a.x+u*(b.x-a.x),a.y+u*(b.y-a.y),
                       a.pressure+u*(b.pressure-a.pressure),a.angle+u*turn,
                       a.lean+u*(b.lean-a.lean)};
                advance(prior,p);
                if (observe && (p.ms >= next || (i == count-1 && j == n))) {
                    observe(p.ms);
                    next = (std::floor(p.ms/interval)+1.)*interval;
                }
                prior = p;
            }
        }
        finish_time(start + poses[count-1].ms*.001);
    }
