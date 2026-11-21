// Slide overlapping wet-contact disks over a tagged stripe and a firm ridge.
// Scale, contact spacing and reflection change independently of physical travel.
extern "C" void trial_moving_ridge(int scale,int steps_per_unit,int mode,int mirror,
                                    float film,float crest_um,double *out) {
    const int w=44*scale,h=20*scale;
    Engine e(w,h,17,0xffffff,60,false,scale);
    bp_rework_depth(&e,2);
    e.stroke_number=1; e.full_indent_um=500; e.paint_unit_um=40;
    e.pressure_rim=true;
    if (mode) bp_gap_pitch(&e,200./scale);
    bp_sliding_contact(&e,mode==4 ? 3 : int(mode==2));
    double center0=0;
    for (int y=0;y<h;++y) for (int col=0;col<w;++col) {
        double x=((mirror ? w-1-col : col)+.5)/scale;
        double dy=(y+.5)/scale-10;
        Cell &cell=e.canvas[size_t(y)*w+col];
        double relief=crest_um*std::max(0.,1.-std::abs(x-22.)/2.);
        cell.ground_um=relief;
        if (x>=14 && x<22 && std::abs(dy)<2) {
            cell.exposed.add(film,{0,0,1,1});
            center0+=film*e.cell_area*x;
        }
    }
    double volume=bp_canvas_amount(&e);
    for (int k=0;k<=28*steps_per_unit;++k) {
        double x=6.+double(k)/steps_per_unit;
        if (mirror) x=44.-x;
        SqueezePatch::Tip left{x*scale,9.2*scale,1.75*scale,.25,-100};
        left.dx=(mirror ? -scale : scale)/double(steps_per_unit);
        left.sustained=k>0;
        auto right=left;
        right.y=10.8*scale;
        if (mode==3) e.slide_under_tips({left,right},0,0,5);
        else e.squeeze({left,right},0,0,5);
    }
    double far=0,over=0,center=0;
    for (int y=0;y<h;++y) for (int col=0;col<w;++col) {
        double x=((mirror ? w-1-col : col)+.5)/scale;
        double local=RidgeFlow::height(e.canvas[size_t(y)*w+col])*e.cell_area;
        if (x>=22.) over+=local;
        if (x>=24.) far+=local;
        center+=x*local;
    }
    out[0]=(center-center0)*.2/volume;
    out[1]=over/volume; out[2]=far/volume;
    out[3]=bp_canvas_amount(&e)-volume; out[4]=bp_canvas_donor(&e)-volume;
    out[5]=e.gap_status[ContactGap::sealed]; out[6]=e.gap_status[ContactGap::unconverged];
}
