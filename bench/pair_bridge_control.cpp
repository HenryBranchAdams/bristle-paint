// Independent tip and exterior tracers let the isolated pair report which
// stock actually reached the panel. Keep both hair paths prescribed.
extern "C" void pair_pull(float separation, float coat, int grouped, int grid,
                          float max_step, int reverse, double *out) {
    Engine panel(26*grid,18*grid,17,0xffffff,86400,false,grid);
    panel.stroke_number=1;
    bp_integrate_footprint(&panel,2);
    panel.contact_feed.wet_length_widths=1;
    for (auto &cell : panel.canvas) cell.tooth=.5f;
    Color blue=pigment(rgb(0x22499b)), red=pigment(rgb(0xa33128));
    blue.tracer=1;
    Hair hairs[2]{};
    for (int j=0;j<2;++j) {
        Hair &h=hairs[j];
        h.ordinal=j;
        h.radius=.5f;
        h.skin_capacity=1;
        h.tip={2,red};
        h.skin={coat,blue};
        h.peel_contact=.8f;
        h.y=h.sweep_from_y=7+j*separation;
        h.x=reverse ? 21 : 5;
    }
    hairs[1].bridged_left=grouped;
    int count=int(std::ceil(16/max_step));
    float dx=(reverse ? -16.f : 16.f)/count;
    for (int i=0;i<count;++i) {
        for (Hair &h:hairs) { h.sweep_from_x=h.x; h.x+=dx; }
        panel.print_between(hairs[0],hairs[1],reverse ? -1:1,15,.5f,
                            (i+1)*std::abs(dx),i*.5f/count,.5f/count);
    }
    out[0]=bp_canvas_amount(&panel);
    out[1]=bp_canvas_donor(&panel);
    out[2]=hairs[0].tip.amount+hairs[1].tip.amount;
    out[3]=hairs[0].skin.amount+hairs[1].skin.amount;
}
