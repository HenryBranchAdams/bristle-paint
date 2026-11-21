// Integrate a translated elliptical patch, including fractional cell phase.
extern "C" double trial_coat_area(double k,double pitch,double shift,double motion) {
    double along=1.23, across=.48;
    auto foot=EllipticFootprint::oriented(along,across,.8,.6,.4*motion,.3*motion);
    int radius=int(std::ceil((along+motion)/pitch))+2;
    double sum=0;
    for (int y=-radius;y<=radius;++y)
        for (int x=-radius;x<=radius;++x)
            sum+=clipped_coat_weight(foot,(x+shift)*pitch,(y-shift)*pitch,pitch,k,true);
    return sum*3*pitch*pitch/(std::acos(-1.)*along*across);
}
extern "C" void trial_coat_sampling(float tip,double pose) {
    coat_tip_step=tip;
    coat_pose_step=pose;
}

// A controlled untagged red film beneath the next two blue prints. Seeding
// at the imported brush's clock gives the fresh and set panels equal relief.
extern "C" void trial_red_drawdown(Engine *e, float micrometers, bool fixed) {
    Color red = pigment(rgb(0xaa432b));
    float amount = micrometers / e->paint_unit_um;
    for (Cell &cell : e->canvas) {
        if (fixed) {
            cell.bound = amount;
            cell.base = optics.coat(cell.base, red, amount, 0, e->optical_depth_scale);
        } else {
            cell.exposed = {amount, red};
            cell.exposed_at = float(e->time);
        }
    }
    double volume = amount * double(e->cell_area) * e->canvas.size();
    e->supplied += volume;
    e->paper_paint += volume;
}

// Coincident wet flanks print on a clean plane, with both travel directions.
extern "C" void trial_coat_overlap(int hairs, int mirrored, double step, double *out) {
    Engine panel(160,32,17,0xffffff,86400,false,4);
    bp_integrate_footprint(&panel,2);
    panel.stroke_number=1;
    panel.split_wet_film=true;
    for (Cell &cell : panel.canvas) cell.tooth=.5f;
    Color blue=pigment(rgb(0x22499b));
    blue.tracer=1;
    Hair tips[2]{};
    for (int j=0; j<hairs; ++j) {
        Hair &a=tips[j];
        a.ordinal=j;
        a.radius=.52f;
        a.tip_capacity=a.belly_capacity=16;
        a.skin_capacity=16;
        a.skin={1.2f,blue};
        a.exterior_share=1;
        a.skin_share=.7f;
    }
    int count=int(std::ceil(30/step));
    float delta=30.f/count;
    float dir=mirrored ? -1.f : 1.f;
    for (int i=1; i<=count; ++i) {
        float x=mirrored ? 35-i*delta : 5+i*delta;
        for (int j=0; j<hairs; ++j)
            panel.touch(tips[j],x,4,delta,delta,1,i*delta,15,0,0,0,1,dir,0,0,1,dir*delta,0);
    }
    double held=0, donor=0;
    for (int j=0; j<hairs; ++j)
        for (const Paint *p : {&tips[j].tip,&tips[j].belly,&tips[j].skin,&tips[j].pocket}) {
            held+=p->amount;
            donor+=p->amount*p->color.tracer;
        }
    out[0]=bp_canvas_amount(&panel);
    out[1]=held;
    out[2]=bp_canvas_donor(&panel)+donor-hairs*double(1.2f);
}
