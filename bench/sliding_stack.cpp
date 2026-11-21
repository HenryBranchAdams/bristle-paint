// Steady shear over a five-unit film. Tag just one stratum in its central
// column and translate a flat upper wall by less than one finite-volume step.
extern "C" void trial_sliding_stack(int upper,double *out) {
    const int w=24,h=12;
    Engine e(w,h,11,0xffffff,60,false,1);
    e.stroke_number=1; e.paint_unit_um=40; e.gap_pixel_um=50;
    bp_rework_depth(&e,2);
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
        Cell &c=e.canvas[size_t(y)*w+x];
        c.buried.add(2,{0,0,1,float(!upper && x==12)});
        c.exposed.add(3,{1,0,0,float(upper && x==12)});
    }
    double volume=bp_canvas_amount(&e),donor=bp_canvas_donor(&e);
    SqueezePatch::Tip wall{12,6,50,100,200,.3,0,true};
    e.slide_under_tips({wall},0,0,6);
    double moment=0;
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
        const Cell &c=e.canvas[size_t(y)*w+x];
        double tag=c.buried.amount*c.buried.color.tracer+c.exposed.amount*c.exposed.color.tracer+
                   c.pass.amount*c.pass.color.tracer+c.bound_tracer;
        moment+=(x-12)*tag;
    }
    out[0]=moment/donor; out[1]=bp_canvas_amount(&e)-volume; out[2]=bp_canvas_donor(&e)-donor;
}
