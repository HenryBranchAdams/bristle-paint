// Coincident wet flanks print on a clean plane, with both travel directions.
extern "C" void trial_line(int hairs, int mirrored, double step, float fed, float peel, double *out) {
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
        a.mechanical_contact=true;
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
            panel.touch(tips[j],x,4,delta,fed*delta,1,i*delta,15,0,0,peel,1,dir,0,0,1,dir*delta,0);
    }
    double held=0, donor=0;
    for (int j=0; j<hairs; ++j)
        for (const Paint *p : {&tips[j].tip,&tips[j].belly,&tips[j].skin,&tips[j].pocket}) {
            held+=p->amount;
            donor+=p->amount*p->color.tracer;
        }
    double first_moment=0;
    for (int y=0;y<panel.h;++y) for (int x=0;x<panel.w;++x) {
        double position=(x+.5)*panel.pitch;
        if (mirrored) position=40-position;
        first_moment+=position*RidgeFlow::height(panel.canvas[size_t(y)*panel.w+x])*panel.cell_area;
    }
    out[0]=bp_canvas_amount(&panel);
    out[3]=first_moment/out[0];
    out[1]=held;
    out[2]=bp_canvas_donor(&panel)+donor-hairs*double(1.2f);
}
