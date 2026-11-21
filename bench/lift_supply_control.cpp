// Pull identical tip inventories over a uniform level support. Each core is
// metered, with no recharge, receipt from the canvas, or other wet stock.
extern "C" void lift_line(int hairs,int grid,float max_step,int reverse,double *out) {
    Engine panel(42*grid,12*grid,17,0xffffff,86400,false,grid);
    panel.stroke_number=1;
    bp_integrate_footprint(&panel,2);
    panel.contact_feed.wet_length_widths=1;
    for (Cell &cell : panel.canvas) cell.tooth=.5f;
    Color blue=pigment(rgb(0x22499b));
    blue.tracer=1;
    Hair tips[2]{};
    for (int j=0;j<hairs;++j) {
        Hair &hair=tips[j];
        hair.ordinal=j;
        hair.radius=.52f;
        hair.tip_capacity=hair.belly_capacity=hair.skin_capacity=16;
        hair.tip={1.2f,blue};
    }
    int count=int(std::ceil(30/max_step));
    float step=30.f/count, direction=reverse ? -1.f : 1.f;
    for (int i=1;i<=count;++i) {
        float x=reverse ? 36-i*step : 6+i*step;
        for (int j=0;j<hairs;++j)
            panel.touch(tips[j],x,6,step,step,.65f,i*step,15,0,0,.85f,.46f,
                        direction,0,0,1,direction*step,0);
    }
    double held=0.;
    for (int j=0;j<hairs;++j) held+=tips[j].tip.amount+tips[j].skin.amount;
    out[0]=bp_canvas_amount(&panel);
    out[1]=held;
    out[2]=bp_canvas_donor(&panel);
    out[3]=hairs*BrushFeed::swept_volume(1.2f,30*.65f,15);
}
