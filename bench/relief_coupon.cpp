// Two adjoining levels of bare support. A stationary double tip presses a
// tagged reservoir on its lower side. Sample the material that reaches the step.
extern "C" void trial_step(int scale,float rise,float depth,float prewet,int duplicate,int steps,double *result) {
    int n=40*scale;
    Engine brush(n,n,13,0xffffff,60,false,scale);
    bp_rework_depth(&brush,2);
    ++brush.stroke_number;
    brush.pressure_rim=true;
    brush.paint_unit_um=40;
    brush.full_indent_um=500;
    for (int y=0;y<n;++y) for (int x=0;x<n;++x) {
        Cell &cell=brush.canvas[size_t(y)*n+x];
        if (x>=n/2) {
            cell.ground_um=40*rise;
            if (prewet>0) cell.exposed.add(prewet,{1,0,0,0});
        }
        else cell.exposed.add(depth,{0,0,1,1});
    }
    SqueezePatch::Tip tip{n*.5-scale,n*.5,4.*scale,.25};
    std::vector<SqueezePatch::Tip> tips(duplicate ? 2 : 1,tip);
    double start=bp_canvas_amount(&brush);
    double start_blue=bp_canvas_donor(&brush);
    for (int step=1;step<=steps;++step) {
        for (auto &disk:tips) disk.depth=tip.depth*step/steps;
        brush.squeeze(tips,0,0,8);
    }
    double drawn=brush.squeezed_volume;
    brush.squeeze(tips,0,0,8);
    result[0]=0;
    for (int y=0;y<n;++y) for (int x=n/2;x<n;++x)
        {
            const Cell &c=brush.canvas[size_t(y)*n+x];
            result[0]+=(RidgeFlow::upper(c)*c.pass.color.tracer + RidgeFlow::lower(c)*c.exposed.color.tracer
                       +RidgeFlow::undercoat(c)*c.buried.color.tracer+c.bound_tracer)*brush.cell_area;
        }
    result[1]=bp_canvas_amount(&brush)-start;
    result[2]=bp_canvas_donor(&brush)-start_blue;
    result[3]=brush.squeezed_volume-drawn;
    result[4]=drawn;
}

// A finite puddle spans the gap between broad parallel plates. The upper
// plate stays well beyond the advancing meniscus throughout the press.
static void measure_puddle(int scale,int steps,double *out,double *image,bool confined) {
    const int n=32*scale;
    const double radius=3., plate_half=8., start_gap=.5, end_gap=.4;
    Engine brush(n,n,13,0xffffff,60,false,scale);
    bp_rework_depth(&brush,2);
    ++brush.stroke_number;
    brush.pressure_rim=true;
    brush.paint_unit_um=40;
    brush.full_indent_um=500;
    std::vector<std::pair<double,double>> rings;
    for (int y=0;y<n;++y) for (int x=0;x<n;++x) {
        int inside=0;
        for (int j=0;j<8;++j) for (int i=0;i<8;++i) {
            double u=(x+(i+.5)/8.-n*.5)/scale, v=(y+(j+.5)/8.-n*.5)/scale;
            if (u*u+v*v<radius*radius) ++inside;
        }
        if (inside) brush.canvas[size_t(y)*n+x].exposed.add(inside*start_gap/64.,{0,0,1,1});
    }
    double volume=bp_canvas_amount(&brush);
    // Prescribe the exact uniform excluded depth under a square platen.
    // The liquid footprint remains circular until the platen edge is reached.
    for (int step=1;step<=steps;++step) {
        auto &p=brush.current_patch;
        p.left=p.top=n/2-int(plate_half*scale);
        p.right=p.bottom=n/2+int(plate_half*scale);
        size_t area=size_t(p.right-p.left)*(p.bottom-p.top);
        p.depth.assign(area,float((start_gap-end_gap)*step/steps));
        p.occupied.assign(area,0xffff);
        if (confined) {
            auto &f=brush.contact_gap;
            f.reset(p.left-1,p.top-1,p.right-p.left+2,p.bottom-p.top+2);
            for (int j=1;j<f.ny-1;++j) for (int i=1;i<f.nx-1;++i)
                f.gap[j*f.nx+i]=start_gap-(start_gap-end_gap)*step/steps;
            brush.project_contact_gap(0,0,16);
        } else brush.squeeze_by_pressure(2.*scale,0,0,16);
        std::swap(brush.previous_patch,brush.current_patch);
    }
    double end_radius=std::sqrt(volume/(pi*end_gap));
    double beyond=0, outside_plate=0,overfull=0;
    for (int y=0;y<n;++y) for (int x=0;x<n;++x) {
        double h=RidgeFlow::height(brush.canvas[size_t(y)*n+x]);
        if (image) image[size_t(y)*n+x]=h;
        double u=(x+.5-n*.5)/scale, v=(y+.5-n*.5)/scale;
        double r=std::hypot(u,v), local=h*brush.cell_area;
        if (local>0) rings.push_back({r,local});
        if (r>end_radius+std::sqrt(.5)/scale) beyond+=local;
        if (std::max(std::abs(u),std::abs(v))>plate_half) outside_plate+=local;
        else overfull+=std::max(0.,h-end_gap)*brush.cell_area;
    }
    std::sort(rings.begin(),rings.end());
    double accumulated=0,r99=0;
    for (const auto &r:rings) {
        accumulated+=r.second;
        if (accumulated>=.99*volume) {r99=r.first;break;}
    }
    out[0]=volume;out[1]=end_radius;out[2]=r99;out[3]=beyond/volume;
    out[4]=outside_plate/volume;out[5]=overfull/volume;
    out[6]=bp_canvas_amount(&brush)-volume;out[7]=bp_canvas_donor(&brush)-volume;
}

extern "C" void trial_puddle(int scale,int steps,double *out,double *image) {
    measure_puddle(scale,steps,out,image,false);
}

extern "C" void trial_puddle_gap(int scale,int steps,double *out,double *image) {
    measure_puddle(scale,steps,out,image,true);
}
