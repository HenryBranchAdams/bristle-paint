    bool tool_site(int x, int y) const {
        return x >= 0 && y >= 0 && x < w && y < h;
    }

    int tool_workable_strata(size_t index) const {
        const auto &fixed = curing[index];
        if (oil_clock || !fixed) return 3;
        if (fixed->strata[2].amount > 0) return 1;
        if (fixed->strata[1].amount > 0) return 2;
        return 3;
    }

    static constexpr double unlimited=std::numeric_limits<double>::infinity();
    // A sponge or pad can reach through its print. As with brush hairs,
    // the fresh film takes up part of the reach and stays on the panel.
    double tool_available(int x, int y, double now, double request=unlimited, bool printing=false) {
        const size_t index = size_t(y)*w+x;
        Cell &c = canvas[index];
        settle_workable(c,float(now));
        if (oil_clock) {
            const double fresh = printing && c.contact == stroke_number ? RidgeFlow::upper(c) : 0.;
            // Bare canvas and a print resting directly on it have no older
            // mobile layer to lift. Settling above still advances the paint.
            if (!curing[index] && RidgeFlow::upper(c) <= fresh &&
                RidgeFlow::lower(c) <= 0. && RidgeFlow::undercoat(c) <= 0.) return 0.;
            return cell_area*std::max(0.,contact_depth(c,request/cell_area)-fresh);
        }
        const int strata = tool_workable_strata(index);
        const auto depth = [](const Paint &paint, double roundoff) {
            return std::max(0., double(paint.amount) + roundoff);
        };
        double available = depth(c.pass,c.pass_roundoff);
        if (strata >= 2) available += depth(c.exposed,c.exposed_roundoff);
        if (strata >= 3) available += depth(c.buried,c.buried_roundoff);
        return std::min(request,available * cell_area);
    }

    // Tool parcels use volume. Canvas strata and the pressure solver use cell depth.
    RidgeFlow::Mixture tool_take(int x, int y, double volume, double now, double room=unlimited, double reach=0.) {
        if (!tool_site(x,y) || volume <= 0 || room <= 0) return {};
        Cell &c = canvas[size_t(y)*w+x];
        settle_workable(c,float(now));
        // A short sample of a deep cut still touches the full depth.
        double budget = contact_depth(c,std::max(volume,reach)/cell_area);
        if (reach > volume) budget *= volume/reach;
        return tool_lift(x,y,std::min(budget,room/cell_area),false);
    }

    RidgeFlow::Mixture tool_lift(int x, int y, double budget, bool printing) {
        RidgeFlow::Mixture parcel, result;
        size_t index = size_t(y)*w+x;
        Cell &c = canvas[index];
        const int strata = tool_workable_strata(index);
        const double height = RidgeFlow::height(c);
        if (!printing || c.contact != stroke_number)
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

    void tool_print(int x, int y, RidgeFlow::Mixture &parcel, double now, bool ordered_contact) {
        parcel.wet = parcel.amount;
        parcel.workable_until = deposition_clock ? float(now) + 12.f * open_seconds : 0.f;
        receive_displacement(x,y,parcel,1./cell_area,true,float(now),0,0,ordered_contact);
        paper_paint += parcel.amount;
        transferred_out += parcel.amount;
        deposited_tracer += parcel.tag;
    }

    double tool_collect(WetTool &tool, const RidgeFlow::Mixture &parcel) {
        tool.retained.add_fraction(parcel,1.);
        transferred_in += parcel.amount;
        picked_tracer += parcel.tag;
        return parcel.amount;
    }

    double tool_collect(WetTool &tool, int x, int y, double volume, double now, double limit=unlimited) {
        return tool_collect(tool,tool_take(x,y,volume,now,std::min(limit,tool.capacity-tool.retained.amount)));
    }

    static RidgeFlow::Mixture withdraw(RidgeFlow::Mixture &retained, double volume) {
        if (volume <= 0. || retained.amount <= 0.) return {};
        const double fraction = std::min(volume/retained.amount,1.);
        RidgeFlow::Mixture parcel, remainder;
        parcel.add_fraction(retained,fraction);
        remainder.add_fraction(retained,1.-fraction);
        retained = remainder;
        return parcel;
    }

    double tool_release(RidgeFlow::Mixture &retained, bool ordered_contact,
                        int x, int y, double volume, double now) {
        if (!tool_site(x,y)) return 0;
        auto parcel = withdraw(retained,volume);
        if (parcel.amount <= 0.) return 0;
        tool_print(x,y,parcel,now,ordered_contact);
        return parcel.amount;
    }

    double tool_release(WetTool &tool, int x, int y, double volume, double now) {
        return tool_release(tool.retained,tool.kind == 2,x,y,volume,now);
    }

    // Volumes at one position. In oil, collect is the paint accessible
    // within the reach, before limiting the whole footprint by capacity.
    struct ToolContact {
        int x, y;
        double release, collect, reach = 0., push = 0.;
        double u = 0., v = 0.; // Position on the tool, from -1 to 1.
    };
    // A single touch can print its old load and leave with fresh pickup.
    // Share both the load and the free space over the whole footprint.
    void tool_exchange(WetTool &tool, const std::vector<ToolContact> &sites, double now) {
        if (sites.empty()) return;
        double request = 0.;
        for (const auto &site : sites) request += site.collect;
        if (!oil_clock || (request == 0. && tool.bins.empty())) {
            double release = 0.;
            for (const auto &site : sites) release += site.release;
            const double start = tool.retained.amount;
            const double print = release > start ? start / release : 1.;
            for (const auto &site : sites)
                if (site.release > 0.) tool_release(tool,site.x,site.y,site.release*print,now);
            for (const auto &site : sites)
                if (site.collect > 0.) tool_collect(tool,site.x,site.y,site.collect,now);
            return;
        }
        const auto shape = tool.face(pixels_per_unit);
        const int cols = shape.first, rows = shape.second;
        if (tool.bins.empty()) tool.bins.resize(size_t(cols)*rows);
        // Deposit and retrieve with the same four weights so the color
        // follows a turn of the tool without snapping to a new cell.
        const auto visit = [&](const ToolContact &c, auto use) {
            const double x = std::clamp(.5*(c.u+1.)*cols-.5, 0., cols-1.);
            const double y = std::clamp(.5*(c.v+1.)*rows-.5, 0., rows-1.);
            const int i = std::min(cols-2,int(x)), j = std::min(rows-2,int(y));
            const double fx = x-i, fy = y-j;
            const int at = j*cols+i;
            use(at,(1.-fx)*(1.-fy));
            use(at+1,fx*(1.-fy));
            use(at+cols,(1.-fx)*fy);
            use(at+cols+1,fx*fy);
        };
        // Meet the request from local pickup first. Only the shortfall
        // draws from the uniform charge. New pickup is held for the next touch.
        struct Print { double demand=0., missing=0.; RidgeFlow::Mixture pigment; };
        std::vector<Print> face(tool.bins.size());
        for (const auto &site : sites)
            if (site.release>0.) visit(site,[&](int i,double w) {face[i].demand += site.release*w;});
        double needed=0.;
        for (size_t i=0; i<face.size(); ++i) {
            auto &cell=face[i];
            if (cell.demand<=0.) continue;
            cell.pigment=withdraw(tool.bins[i],cell.demand);
            cell.missing=std::max(0.,cell.demand-cell.pigment.amount);
            needed+=cell.missing;
        }
        if (needed>0. && tool.retained.amount>0.) {
            const double total=std::max(needed,tool.retained.amount);
            for (auto &cell : face)
                if (cell.missing>0.) cell.pigment.add_fraction(tool.retained,cell.missing/total);
            RidgeFlow::Mixture left;
            left.add_fraction(tool.retained,1.-needed/total);
            tool.retained=left;
        }
        double room = std::max(0.,tool.capacity - tool.load());
        const double share = request > room ? room / request : 1.;
        for (const auto &site : sites) {
            RidgeFlow::Mixture taken, mark;
            if (site.collect > 0. && share > 0.) {
                const double take = std::min(site.collect*share,room);
                if (take > 0.) taken=tool_lift(site.x,site.y,take/cell_area,tool.kind!=0);
                transferred_in+=taken.amount;
                picked_tracer+=taken.tag;
                room-=taken.amount;
            }
            if (site.release<=0. && taken.amount<=0.) continue;
            visit(site,[&](int i,double w) {
                if (w<=0.) return;
                if (taken.amount>0.) tool.bins[i].add_fraction(taken,w);
                const auto &cell=face[i];
                if (site.release>0. && cell.pigment.amount>0.)
                    mark.add_fraction(cell.pigment,site.release*w/cell.demand);
            });
            if (mark.amount>0.) tool_print(site.x,site.y,mark,now,tool.kind==2);
        }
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
        auto advance = [&](const Pose &previous, const Pose &pose) {
            const double now = start + pose.ms*.001;
            ridge.advance(canvas,now,open_seconds);
            last_sample_time = float(now);
            if (pose.pressure <= 0) return;
            WetToolStep step{previous,pose,now,pose.ms-previous.ms,
                             std::hypot(pose.x-previous.x,pose.y-previous.y),previous.pressure <= 0};
#ifdef BRISTLE_KNIFE_CONTACT
            if (tool.kind == 0) knife_contact(tool,step);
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
        const double spacing = oil_clock ? std::min(.72, double(pitch)) : .72;
        for (int i=1; i<count; ++i) {
            const Pose &a = poses[i-1], &b = poses[i];
            const double turn = std::remainder(b.angle-a.angle,360.);
            const double length = std::hypot(b.x-a.x,b.y-a.y);
            const double span = b.ms-a.ms;
            const double extent = std::max(tool.width,tool.depth);
            const bool contact = a.pressure > 0 || b.pressure > 0;
            const double sweep = length + extent * (std::abs(turn)*pi/360.
                + .3*std::abs(b.pressure-a.pressure) + .2*std::abs(b.lean-a.lean));
            const double steps = contact ? std::max(sweep/spacing, std::clamp(span/12.5,1.,64.)) : 1.;
            const int n = int(std::ceil(steps));
            // A fractional last step keeps the earlier contacts in place.
            const double intervals = oil_clock ? steps : n;
            Pose prior = a;
            for (int j=1; j<=n; ++j) {
                double u = j == n ? 1. : j/intervals;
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
        if (peak_slump_um > 0.f && count > 0) {
            const double pad_u = std::max(tool.width, tool.depth) + 8. * pitch;
            int bx0 = w, by0 = h, bx1 = 0, by1 = 0;
            for (int i = 0; i < count; ++i) {
                bx0 = std::min(bx0, int(std::floor((poses[i].x - pad_u) / pitch)));
                bx1 = std::max(bx1, int(std::ceil((poses[i].x + pad_u) / pitch)));
                by0 = std::min(by0, int(std::floor((poses[i].y - pad_u) / pitch)));
                by1 = std::max(by1, int(std::ceil((poses[i].y + pad_u) / pitch)));
            }
            slump_region(bx0, by0, bx1, by1, float(time));
        }
    }
