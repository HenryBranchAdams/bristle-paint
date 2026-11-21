// Two differently charged tips traverse the same wet stripe. Reverse the
// path and mirror the stripe to detect a directional bias from cell order.
static void wet_line_rate(int scale,int hairs,double max_step,int mode,int mirror,int rate,
                          bool charged_exterior,double *out) {
    int w=40*scale, h=8*scale;
    Engine e(w,h,17,0xffffff,60,false,scale);
    bp_integrate_footprint(&e,mode);
    e.stroke_number=1;
    e.split_wet_film=true;
    e.integrate_pickup=rate!=0;
    Color blue=pigment(rgb(0x22499b)), red=pigment(rgb(0xba4926));
    blue.tracer=1;
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
        Cell &c=e.canvas[y*w+x];
        c.tooth=.8f;
        double pos=(mirror ? w-1-x : x)+.5;
        if (pos>=12*scale && pos<14*scale && y>=2*scale && y<6*scale)
            c.exposed={.5f,blue};
    }
    Hair tips[2]{};
    double start=bp_canvas_amount(&e);
    for (int j=0;j<hairs;++j) {
        Hair &a=tips[j];
        a.ordinal=j;
        a.radius=.52f;
        a.tip_capacity=a.belly_capacity=16;
        a.skin_capacity=2;
        a.tip={float(8+4*j),red};
        a.grip=1;
        a.skin_share=.6f;
        if (charged_exterior) a.skin={2.f,red};
        start+=a.tip.amount+a.skin.amount;
    }
    int count=int(std::ceil(30/max_step));
    float dx=float(30./count), dir=mirror ? -1.f : 1.f;
    for (int i=0;i<count;++i) {
        float x=5+(i+1)*dx;
        if (charged_exterior) {
            float outside=0,core=0;
            for (int j=0;j<hairs;++j) {
                outside+=tips[j].skin.amount+tips[j].pocket.amount;
                core+=tips[j].tip.amount+tips[j].belly.amount;
            }
            float fraction=(outside+.0001f)/(outside+core+.0001f);
            for (int j=0;j<hairs;++j) tips[j].exterior_share=fraction*fraction;
        }
        for (int j=0;j<hairs;++j)
            e.touch(tips[j],mirror ? 40-x : x,4,dx,dx,1,(i+1)*dx,15,0,0,0,1,dir,0,0,1,dir*dx,0);
    }
    double printed=0, held=0, held_blue=0;
    for (int y=0;y<h;++y) for (int x=14*scale;x<w;++x) {
        const Cell &c=e.canvas[y*w+(mirror ? w-1-x : x)];
        printed+=e.cell_area*(c.bound_tracer + RidgeFlow::upper(c)*c.pass.color.tracer +
                              RidgeFlow::lower(c)*c.exposed.color.tracer + RidgeFlow::undercoat(c)*c.buried.color.tracer);
    }
    for (int j=0;j<hairs;++j)
        for (const Paint *p : {&tips[j].tip,&tips[j].belly,&tips[j].skin,&tips[j].pocket}) {
            held+=p->amount;
            held_blue+=p->amount*p->color.tracer;
        }
    out[0]=e.picked_tracer;
    out[1]=printed;
    out[2]=held_blue;
    out[3]=bp_canvas_donor(&e)+held_blue-4;
    out[4]=bp_canvas_amount(&e)+held-start;
    out[5]=count*hairs;
}

extern "C" void trial_wet_line_rate(int scale,int hairs,double step,int mode,int mirror,int rate,double *out) {
    wet_line_rate(scale,hairs,step,mode,mirror,rate,false,out);
}

extern "C" void trial_coated_pair(int scale,int hairs,double step,int mirror,double *out) {
    wet_line_rate(scale,hairs,step,1,mirror,1,true,out);
}

extern "C" void trial_wet_line(int scale,int hairs,double step,int mode,int mirror,double *out) {
    trial_wet_line_rate(scale,hairs,step,mode,mirror,0,out);
}
