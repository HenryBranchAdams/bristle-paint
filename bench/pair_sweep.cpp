// Two prescribed tips travel across the same horizontal film. Heights are in
// native film units and x/y in material pixels. Supply is fixed along the path.
static std::vector<SqueezePatch::Tip> pair_positions(int geometry,double f,int scale=1) {
    std::vector<SqueezePatch::Tip> tips;
    double x=18.+(geometry==4 ? 0. : f*24.), side=geometry==3 ? 3.6 : .9;
    auto add=[&](double xx,double yy){ tips.push_back({xx*scale,yy*scale,2.5*scale,.25}); };
    if (geometry==0 || geometry==1) {
        add(x,24.);
        if (geometry==1) tips.push_back(tips.front());
    } else {
        add(x-1.2,24.-side);
        add(x+1.2,24.+side);
    }
    return tips;
}

extern "C" double swept_closure(int geometry,int scale,int steps) {
    SqueezePatch prior,next;
    prior.raster(pair_positions(geometry,0,scale),64*scale,48*scale,true);
    double volume=0;
    for(int i=1;i<=steps;++i) {
        next.raster(pair_positions(geometry,double(i)/steps,scale),64*scale,48*scale,true);
        for(int y=next.top;y<next.bottom;++y) for(int x=next.left;x<next.right;++x)
            volume+=std::max(0.,double(next.at(x,y))-prior.at(x,y));
        std::swap(prior,next);
    }
    return volume/(scale*scale);
}

extern "C" void pair_sweep(int geometry,int feed,int steps,int order,double *images,double *history) {
    constexpr int w=64,h=48, ticks=3072;
    constexpr double length=24., penetration=.25;
    Engine e(w,h,15,0xffffff,1e8,false,1);
    bp_rework_depth(&e,2);
    e.pressure_rim=true;
    ++e.stroke_number;
    double initial=feed==2 ? 0. : penetration;
    for (Cell &c:e.canvas) c.exposed.add(initial,{0,0,1,1});
    auto record=[&](int layer) {
        for (int i=0;i<w*h;++i) {
            auto &c=e.canvas[i];
            images[layer*w*h+i]=RidgeFlow::height(c);
            images[(layer+1)*w*h+i]=c.bound_tracer+RidgeFlow::upper(c)*c.pass.color.tracer+
                RidgeFlow::lower(c)*c.exposed.color.tracer+RidgeFlow::undercoat(c)*c.buried.color.tracer;
        }
    };
    e.squeeze(pair_positions(geometry,0),0,0,16);
    record(0); // The same seated film is the reference for every cadence.
    double supplied=0;
    auto supply=[&](int begin,int end) {
        if (!feed) return;
        for (int tick=begin;tick<end;++tick) {
            for (const auto &tip:pair_positions(geometry,(tick+.5)/ticks)) {
                const double radius=1.7;
                auto disk=EllipticFootprint::oriented(radius,radius,1,0);
                for (int y=int(tip.y-radius);y<int(std::ceil(tip.y+radius));++y)
                    for (int x=int(tip.x-radius);x<int(std::ceil(tip.x+radius));++x) {
                        double q=length/ticks*.32*disk.mean<false>(x+.5-tip.x,y+.5-tip.y,1);
                        if (q<=0) continue;
                        RidgeFlow::Mixture incoming;
                        incoming.amount=incoming.wet=incoming.red=q;
                        e.receive_displacement(x,y,incoming,1.,true,0,0,16);
                        images[4*w*h+y*w+x]+=q;
                        supplied+=q;
                    }
            }
        }
    };
    for (int s=1;s<=steps;++s) {
        int a=(s-1)*ticks/steps,b=s*ticks/steps,mid=(a+b)/2;
        auto tips=pair_positions(geometry,double(s)/steps);
        // The raster observer uses precisely the footprint given to the engine.
        SqueezePatch next;
        next.raster(tips,w,h,true);
        double closing=0,overlap=0;
        for (int y=next.top;y<next.bottom;++y) for(int x=next.left;x<next.right;++x) {
            closing+=std::max(0.,double(next.at(x,y))-e.previous_patch.at(x,y));
            if (e.previous_patch.contains(x,y)) {
                unsigned bits=next.occupied[next.index(x,y)] &
                              e.previous_patch.occupied[e.previous_patch.index(x,y)];
                while(bits){ overlap+=1./16; bits &= bits-1; }
            }
        }
        double before=e.squeezed_volume,blue=e.squeezed_donor;
        supply(a,order==0 ? a : order==1 ? b : mid);
        e.squeeze(tips,0,0,16);
        supply(order==0 ? a : order==1 ? b : mid,b);
        history[(s-1)*4]=closing;
        history[(s-1)*4+1]=overlap;
        history[(s-1)*4+2]=e.squeezed_volume-before;
        history[(s-1)*4+3]=e.squeezed_donor-blue;
    }
    record(2);
    history[steps*4]=supplied;
}
