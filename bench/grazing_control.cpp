extern "C" void grazing_coupon(int grid,int count,float gap,float phase,float travel,int steps,double *out) {
    Engine panel(12*grid,12*grid,17,0xffffff,86400,false,grid);
    bp_integrate_footprint(&panel,2);
    panel.stroke_number=1; panel.contact_feed.wet_length_widths=1;
    panel.full_indent_um=500;panel.paint_unit_um=40;
    grazing_mode=1;
    Hair hairs[2]{};
    for (int j=0;j<count;++j) {
        auto &h=hairs[j];
        h.radius=.5; h.tip_capacity=h.belly_capacity=h.skin_capacity=4;
        h.skin={1,{1,0,0,1}};
    }
    for (int k=1;k<=steps;++k) for (int j=0;j<count;++j) {
        Hair &h=hairs[j];
        double depth=GrazingCoat(h.radius,h.skin.amount,10,.2).depth;
        h.nominal_approach=float(-gap*depth*200/panel.full_indent_um);
        float dx=travel/steps;
        // Zero solid demand and sheet feed. Two hairs follow the same track.
        panel.touch(h,4+phase/grid+k*dx,5+phase/grid,dx,0,0,k*dx,10,0,0,1,0,1,0,1,0,dx,0);
    }
    double held=0;
    for (int j=0;j<count;++j) held+=hairs[j].skin.amount+hairs[j].tip.amount;
    out[0]=bp_canvas_amount(&panel); out[1]=held;
    out[2]=held+bp_canvas_donor(&panel)-count; out[3]=count;
}
