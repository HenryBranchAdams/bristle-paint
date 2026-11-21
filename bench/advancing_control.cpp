extern "C" void arrival_settings(int mode,int refine) {
    arrival_mode=mode;
    split_pose_step=.72/refine;
    split_tip_step=.78f/refine;
}

// Prescribe the geometry independently of film-height feedback. Keep all
// finite supplies and the canvas exchange live, including the next print.
extern "C" void arrival_coupon(int grid,int steps,int count,bool reverse,int bed,double phase,double *out) {
    Engine panel(12*grid,10*grid,3,0xffffff,86400,false,grid);
    panel.full_indent_um=split_unit_um;
    panel.paint_unit_um=0;
    panel.full_rework_depth=1;
    panel.stroke_number=1;
    panel.contact_feed.wet_length_widths=1;
    Brush brush{};
    brush.width=10;
    brush.hairs.resize(count);
    for (int i=0;i<count;++i) {
        Hair &h=brush.hairs[i];
        h.ordinal=i; h.radius=1; h.skin_capacity=8;
        h.skin={bed==1 ? 0.f : 2.f,{1,0,0,0}};
    }
    for (int y=0;y<panel.h;++y) for (int x=0;x<6*grid;++x) {
        auto &c=panel.canvas[size_t(y)*panel.w+x];
        c.contact=1;
        if (bed==1) c.exposed={.2f,{0,0,1,1}};
        if (bed==2) c.bound=c.bound_tracer=.2f;
    }
    double initial=bp_canvas_amount(&panel)+(bed==1 ? 0 : 2*count);
    double tag=bp_canvas_donor(&panel);
    auto increment=[&](float x,float before,float after) {
        std::vector<Engine::LeavingTip> tips;
        for (auto &hair:brush.hairs)
            tips.push_back({&hair,x+float(phase/grid),4+float(phase/grid),after,0,1,before});
        if (reverse) std::reverse(tips.begin(),tips.end());
        panel.recede(brush,tips,0,0);
    };
    for (int i=1;i<=steps;++i) increment(3,float(i-1)/steps,float(i)/steps);
    out[0]=panel.receding_area; out[1]=panel.split_deposit; out[2]=panel.split_uptake;
    double before=bp_canvas_amount(&panel);
    increment(3,1,1);
    out[3]=bp_canvas_amount(&panel)-before;
    double prior=bp_canvas_donor(&panel);
    increment(9,0,1);
    out[6]=bp_canvas_donor(&panel)-prior;
    double total=bp_canvas_amount(&panel),blue=bp_canvas_donor(&panel);
    for (auto &h:brush.hairs) {
        total+=h.skin.amount;
        blue+=h.skin.amount*h.skin.color.tracer;
    }
    out[4]=total-initial; out[5]=blue-tag;
}
