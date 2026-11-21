extern "C" double released_area(Engine *e) { return e->receding_area; }

// A stationary face withdrawing from a prescribed flat film. Suppress surface-height feedback
// here so the analytic geometry stays fixed while pigment and skin stock evolve.
extern "C" void receding_coupon(int grid,int steps,int hairs,float spacing,float phase,bool reverse,
                                 float charge,float depth,bool set,bool blank_print,double *out) {
    Engine e(10*grid,10*grid,11,0xffffff,86400,false,grid);
    e.full_indent_um=split_unit_um;
    e.paint_unit_um=0;
    e.full_rework_depth=1;
    e.stroke_number=1;
    e.contact_feed.wet_length_widths=1;
    Brush brush{};
    brush.width=10;
    brush.hairs.resize(hairs);
    for (int j=0;j<hairs;++j) {
        Hair &hair=brush.hairs[j];
        hair.ordinal=j;
        hair.radius=1;
        hair.skin_capacity=8;
        hair.skin={charge,{1,0,0,0}};
    }
    for (auto &c:e.canvas) {
        c.contact=1;
        if (set) c.bound=c.bound_tracer=depth;
        else c.exposed={depth,{0,0,1,1}};
    }
    double initial=bp_canvas_amount(&e),blue=bp_canvas_donor(&e);
    auto release=[&](float y) {
        for (int k=0;k<steps;++k) {
            float h0=float(steps-k)/steps,h1=float(steps-k-1)/steps;
            std::vector<Engine::LeavingTip> tips;
            for (auto &hair:brush.hairs)
                tips.push_back({&hair,3+phase/grid+spacing*hair.ordinal,y+phase/grid,h0,0,1,h1});
            if (reverse) std::reverse(tips.begin(),tips.end());
            e.recede(brush,tips,0,0);
        }
    };
    release(3);
    out[0]=e.receding_area;
    out[1]=e.split_deposit;
    out[2]=e.split_uptake;
    // A second landing on a clean receiving strip uses the same residual skin.
    double removed=0, tagged_removed=0;
    if (blank_print) {
        for (int y=6*grid;y<e.h;++y) for (int x=0;x<e.w;++x) {
            Cell &c=e.canvas[size_t(y)*e.w+x];
            removed+=RidgeFlow::height(c)*e.cell_area;
            tagged_removed+=(c.exposed.amount*c.exposed.color.tracer+c.bound_tracer)*e.cell_area;
            c.exposed={}; c.bound=c.bound_tracer=0;
        }
        release(8);
    }
    double inventory=0,tagged=0;
    for (const auto &hair:brush.hairs) {
        inventory+=hair.skin.amount;
        tagged+=hair.skin.amount*hair.skin.color.tracer;
    }
    out[3]=bp_canvas_amount(&e)+inventory+removed-initial-hairs*charge;
    out[4]=bp_canvas_donor(&e)+tagged+tagged_removed-blue;
    out[5]=e.split_deposit-out[1];
    out[6]=inventory;
}
