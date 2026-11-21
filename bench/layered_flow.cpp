// One stratum is tagged in a central column of a uniform film. The prepared
// film extends far beyond the tracer so the sealed outer walls do not reach it.
extern "C" void trial_layer_slide(int upper,int sign,int repeats,int layered,int swap_rgb,double *out) {
    const int w=64,h=6;
    Engine e(w,h,11,0xffffff,60,false,1);
    e.stroke_number=1; e.paint_unit_um=40; e.gap_pixel_um=50;
    bp_rework_depth(&e,2); bp_sliding_contact(&e,layered ? 2 : 1);
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
        Cell &c=e.canvas[size_t(y)*w+x];
        c.buried.add(2,{float(swap_rgb),0,float(!swap_rgb),float(!upper && x==32)});
        c.exposed.add(3,{float(!swap_rgb),0,float(swap_rgb),float(upper && x==32)});
    }
    double total=bp_canvas_amount(&e),donor=bp_canvas_donor(&e);
    SqueezePatch::Tip wall{32,3,120,200,190,sign*.3,0,true};
    for (int step=0;step<repeats;++step) e.slide_under_tips({wall},0,0,6);
    double moment=0,wrong=0,variance=0;
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
        auto slots=e.wet_slots(e.canvas[size_t(y)*w+x]);
        for (int k=0;k<3;++k) {
            double q=slots[k].depth()*slots[k].paint.color.tracer;
            moment+=(x-32)*q;
            variance+=(x-32)*(x-32)*q;
            if (k!=upper) wrong+=q;
        }
    }
    out[0]=moment/donor; out[1]=wrong/donor;
    out[2]=bp_canvas_amount(&e)-total; out[3]=bp_canvas_donor(&e)-donor;
    out[4]=variance/donor-out[0]*out[0];
}

// Short normal closure, uniform strip between stationary walls, sealed sides.
// A two-color outlet measures which stratum contributes to the pressure flux.
extern "C" void trial_pressure_stack(int route,int pattern,int steps,double closure,double *out) {
    const int w=64,h=6,start=10,end=54;
    Engine e(w,h,11,0xffffff,60,false,1);
    e.stroke_number=1;
    bp_rework_depth(&e,2); bp_sliding_contact(&e,route);
    for (int y=0;y<h;++y) for (int x=start;x<end;++x) {
        Cell &c=e.canvas[size_t(y)*w+x];
        bool edge=x==start || x==end-1;
        bool tagged=pattern==0 || (pattern==1 && edge) || (pattern==2 && !edge);
        c.buried.add(2,{0,0,1,float(tagged)});
        c.exposed.add(3,{1,0,0,float(pattern==3)});
    }
    double total=bp_canvas_amount(&e),donor=bp_canvas_donor(&e);
    for (int s=1;s<=steps;++s) {
        auto &field=e.contact_gap;
        field.reset(start-1,0,end-start+2,h);
        for (int y=0;y<h;++y) for (int x=1;x<field.nx-1;++x)
            field.gap[size_t(y)*field.nx+x]=5.-closure*s/steps;
        e.project_contact_gap(0,0,8);
    }
    double expelled=0,blue=0;
    for (int y=0;y<h;++y) for (int x:{start-1,end}) {
        auto slots=e.wet_slots(e.canvas[size_t(y)*w+x]);
        for (auto &slot:slots) {
            expelled+=slot.depth();
            blue+=slot.depth()*slot.paint.color.tracer;
        }
    }
    out[0]=expelled; out[1]=blue; out[2]=total-bp_canvas_amount(&e);
    out[3]=donor-bp_canvas_donor(&e); out[4]=e.gap_status[ContactGap::unconverged];
}

extern "C" void trial_squeeze_stack(int steps,double closure,double *out) {
    trial_pressure_stack(2,0,steps,closure,out);
}

// 0.4 mm-wide tagged ribbon, run at matched physical width and travel.
// The flat extends past both boundaries. Only the central stripe is observed.
extern "C" void trial_shear_ribbon(int scale,int upper,int reverse,int fed,double *profile) {
    const int w=48*scale,h=3;
    Engine e(w,h,11,0xffffff,60,false,scale);
    e.stroke_number=1; e.paint_unit_um=40; e.gap_pixel_um=200./scale;
    bp_rework_depth(&e,2); bp_sliding_contact(&e,2);
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
        Cell &c=e.canvas[size_t(y)*w+x];
        bool tag=x>=23*scale && x<25*scale;
        c.buried.add(2,{0,0,1,float(!upper && tag)});
        c.exposed.add(3,{1,0,0,float(upper && tag)});
    }
    SqueezePatch::Tip wall{double(w)/2.,1.5,120.*scale,400,190,.3*scale,0,true};
    auto move=[&]() {
        // In the through-flow fixture the measured interior has a continuing
        // supply of uniform paint. Reset the remote inlet and outlet columns
        // between native substeps to prevent an artificial receding dry front.
        int pieces=int(std::ceil(std::abs(wall.dx)/.25));
        auto sub=wall;
        sub.dx/=pieces;
        for (int k=0;k<24*pieces;++k) {
            if (fed) for (int y=0;y<h;++y) for (int x:{0,w-1}) {
                Cell &c=e.canvas[size_t(y)*w+x];
                c.buried={}; c.exposed={};
                c.buried.add(2,{0,0,1,0}); c.exposed.add(3,{1,0,0,0});
                c.buried_roundoff=c.exposed_roundoff=0;
            }
            e.slide_under_tips({sub},0,0,6);
        }
    };
    move();
    if (reverse) {wall.dx*=-1; move();}
    for (int x=0;x<w;++x) {
        auto slots=e.wet_slots(e.canvas[w+x]);
        profile[x]=0;
        for (auto &slot:slots) profile[x]+=slot.depth()*slot.paint.color.tracer/(upper ? 3 : 2);
    }
}

// Equal-length flooded outlets at different roof heights. A small central
// piston releases a prescribed volume through both branches. A common
// entrance cell belongs to the piston; both outlet faces are at zero pressure.
extern "C" void trial_channel_split(int arm,double left_height,double right_height,double *out) {
    const int n=2*arm+3,mid=n/2;
    Engine e(n,1,11,0xffffff,60,false,1);
    e.stroke_number=1; bp_rework_depth(&e,2); bp_sliding_contact(&e,3);
    auto &f=e.contact_gap;
    f.reset(0,0,n,1);
    for (int x=1;x<n-1;++x) {
        double gap=x<mid ? left_height : x>mid ? right_height : (left_height+right_height)*.5;
        e.canvas[x].exposed.add(gap+(x==mid?.0625:0.),{0,0,1,1});
        f.gap[x]=gap;
    }
    double initial=bp_canvas_amount(&e);
    e.project_contact_gap(0,0,4);
    out[0]=RidgeFlow::height(e.canvas.front());
    out[1]=RidgeFlow::height(e.canvas.back());
    out[2]=initial-bp_canvas_amount(&e);
    out[3]=e.gap_status[ContactGap::unconverged];
}
