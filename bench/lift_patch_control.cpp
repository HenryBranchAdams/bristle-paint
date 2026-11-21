// Integrated squared-ellipse deposit has area pi*a*b/3 before normalization.
// Give each independent hair ample tip stock, zero solid contact and zero skin.
// The only transfer on the flat panel is its finite peeling dose.
extern "C" void lift_patch(int grid,int hairs,int footprint,float phase,float angle,
                           float segment,float peel,double *out) {
    Engine panel(12*grid,12*grid,11,0xffffff,86400,false,grid);
    bp_integrate_footprint(&panel,footprint);
    panel.stroke_number=1;
    panel.contact_feed.wet_length_widths=1;
    for (Cell &cell: panel.canvas) cell.tooth=.5f;
    Color blue=pigment(rgb(0x124799));
    blue.tracer=1;
    float ux=std::cos(angle),uy=std::sin(angle);
    float dx=segment*ux,dy=segment*uy;
    double held=0;
    for (int j=0;j<hairs;++j) {
        Hair h{};
        h.radius=.25f;
        h.flex=1;
        h.skin_capacity=h.belly_capacity=h.tip_capacity=1;
        h.tip={1,blue};
        panel.touch(h,6+phase/grid+.5f*dx,6+phase/grid+.5f*dy,1,1,0,0,15,0,0,
                    peel,1,ux,uy,0,1,dx,dy);
        held+=h.tip.amount;
    }
    out[0]=bp_canvas_amount(&panel);
    out[1]=bp_canvas_donor(&panel);
    out[2]=held;
    out[3]=hairs*.25*.19*peel*(.70+.32*.5);
    double transverse=0;
    for (int y=0;y<panel.h;++y) for (int x=0;x<panel.w;++x) {
        double u=(x+.5)/grid-(6+phase/grid),v=(y+.5)/grid-(6+phase/grid);
        double across=v*ux-u*uy;
        transverse+=across*across*RidgeFlow::height(panel.canvas[y*panel.w+x])*panel.cell_area;
    }
    out[4]=std::sqrt(transverse/out[0]);
}
