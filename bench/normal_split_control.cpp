// Uniform material beneath one or two prescribed contacts at their last wet pose.
extern "C" void split_coupon(int grid, int count, float spacing, float phase, float charge,
                             float room, float depth, int bed, float share, bool reverse, double *out) {
    Engine panel(12*grid,12*grid,11,0xffffff,86400,false,grid);
    panel.stroke_number=1;
    panel.full_indent_um=500;
    panel.paint_unit_um=40;
    panel.full_rework_depth=.75f;
    panel.ordered_aging=true;
    panel.contact_feed.wet_length_widths=1;
    const Color blue{0,0,1,1}, red{1,0,0,0};
    for (size_t k=0;k<panel.canvas.size();++k) {
        Cell &cell=panel.canvas[k];
        cell.contact=1;
        if (bed==0) cell.exposed={depth,blue};
        else if (bed==1) cell.bound=cell.bound_tracer=depth;
        else {
            cell.buried={depth,blue};
            cell.bound=.1f;
            auto &cover=panel.curing[k].strata[2];
            cover.add(1,.1f,0,red,false);
            if (bed==3) cover.fold_last(1);
        }
    }
    Brush brush{};
    brush.width=10;
    brush.hairs.resize(count);
    std::vector<Engine::LeavingTip> tips;
    for (int j=0;j<count;++j) {
        auto &hair=brush.hairs[j];
        hair.ordinal=j;
        hair.radius=1;
        hair.skin={charge,red};
        hair.skin_capacity=charge+room;
        tips.push_back({&hair,5+spacing*j+phase/grid,5+phase/grid,.1f,.1f,1});
    }
    if (reverse) std::reverse(tips.begin(),tips.end());
    split_to_ground=share;
    double paper=bp_canvas_amount(&panel), donor=bp_canvas_donor(&panel);
    panel.split_departing(brush,tips,0,0);
    double held=0, blue_held=0;
    for (const auto &h:brush.hairs) {
        held+=h.skin.amount;
        blue_held+=h.skin.amount*h.skin.color.tracer;
    }
    out[0]=panel.split_deposit;
    out[1]=panel.split_uptake;
    out[2]=bp_canvas_amount(&panel)-paper+held-count*charge;
    out[3]=bp_canvas_donor(&panel)-donor+blue_held;
    out[4]=brush.hairs.front().skin.amount;
}

// Prescribed 8 µm blue undercoat at the press. The two print sites start clean.
extern "C" void split_seed(Engine *e, bool fixed) {
    Color blue=pigment(rgb(0x22499b));
    blue.tracer=1;
    float depth=8/e->paint_unit_um;
    double volume=0;
    for (int y=20;y<96;++y) for (int x=64;x<160;++x) {
        Cell &cell=e->canvas[size_t(y)*e->w+x];
        if (fixed) {
            cell.bound=cell.bound_tracer=depth;
            cell.base=optics.coat(cell.base,blue,depth,0,e->optical_depth_scale);
        } else cell.exposed={depth,blue};
        volume+=depth*e->cell_area;
    }
    e->supplied=e->supplied_tracer=e->paper_paint=volume;
}
