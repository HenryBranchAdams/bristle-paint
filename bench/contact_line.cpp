// A uniformly supplied, translating circular tip on a level support. Replenish
// only the paint removed at each sample so the ideal steady line is uniform.
extern "C" void trial_moving_line(int scale, int hairs, double step, double phase, int mode, double *result) {
    int w = 48*scale, h = 8*scale;
    Engine e(w,h,11,0xffffff,60,false,scale);
    e.stroke_number = 1;
    bp_integrate_footprint(&e,mode);
    for (auto &cell : e.canvas) cell.tooth = .8f;
    Hair tip{};
    tip.radius = .52f;
    tip.tip_capacity = tip.belly_capacity = 16;
    tip.skin_capacity = 1;
    Color color = pigment(rgb(0x134ee3));
    color.tracer = 1;
    double consumed = 0;
    int count = int(std::ceil(36/step));
    double dx = 36./count;
    for (int i=0; i<count; ++i) {
        float x = float(6+(i+1)*dx+phase);
        for (int j=0; j<hairs; ++j) {
            tip.tip = {16,color};
            tip.belly = {16,color};
            e.touch(tip,x,4,float(dx),float(dx),1,float((i+1)*dx),15,0,0,0,1,1,0,0,1,float(dx),0);
            consumed += (16-tip.tip.amount)+(16-tip.belly.amount);
        }
    }
    // Integrate across the full transverse profile in each column. Ignore
    // the first/last 6 units, which include the physical ends of the stripe.
    double sum=0, squares=0, low=1e9, high=0;
    for (int x=12*scale; x<36*scale; ++x) {
        double line=0;
        for (int y=0; y<h; ++y) line += RidgeFlow::height(e.canvas[y*w+x])*e.pitch;
        sum += line;
        squares += line*line;
        low=std::min(low,line);
        high=std::max(high,line);
    }
    double mean=sum/(24*scale);
    result[0]=mean;
    result[1]=std::sqrt(std::max(0.,squares/(24*scale)-mean*mean))/mean;
    result[2]=(high-low)/mean;
    result[3]=consumed;
    result[4]=bp_canvas_amount(&e);
    result[5]=bp_canvas_donor(&e);
}

extern "C" void trial_line(int scale, int hairs, double step, double phase, double *result) {
    trial_moving_line(scale,hairs,step,phase,1,result);
}
