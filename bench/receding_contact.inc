    // Assume a rounded, radius-deep end. Its weighted wet area in one cell
    // is the area mean of max(height/radius - radial_distance^2/radius^2,0),
    // capped at the full face. A complete stationary withdrawal integrates to pi*r^2/2.
    double wet_face(double h,double r,double x,double y) const {
        h=std::clamp(h,0.,1.);
        if (h==0) return 0;
        double radius=r*std::sqrt(h);
        return h*EllipticFootprint::oriented(radius,radius,1,0).mean<false>(x,y,pitch);
    }

    void recede(Brush &brush,const std::vector<LeavingTip> &tips,float t,float distance) {
        struct Area {int x,y; double old=0,now=0;};
        std::vector<Area> areas;
        std::unordered_map<size_t,size_t> cells;
        std::vector<SplitTap> taps;
        for (size_t i=0;i<tips.size();++i) {
            auto &tip=tips[i];
            auto &hair=*tip.hair;
            double r=hair.radius,face=pi*r*r;
            double length=brush.width*contact_feed.wet_length_widths;
            double exterior=hair.skin.amount*r/(r+2*length);
            for (int y=std::max(0,int(std::floor((tip.y-r)/pitch))); y<h && y<(tip.y+r)/pitch; ++y)
                for (int x=std::max(0,int(std::floor((tip.x-r)/pitch))); x<w && x<(tip.x+r)/pitch; ++x) {
                    size_t k=size_t(y)*w+x;
                    const Cell &c=canvas[k];
                    double surface=c.ground_um+paint_unit_um*RidgeFlow::height(c);
                    double depth=r*split_unit_um;
                    double u=(x+.5)*pitch-tip.x,v=(y+.5)*pitch-tip.y;
                    double old=wet_face((full_indent_um*tip.approach+surface)/depth,r,u,v);
                    if (old<=0) continue;
                    double now=std::min(old,wet_face((full_indent_um*tip.final_approach+surface)/depth,r,u,v));
                    auto location=cells.emplace(k,areas.size());
                    if (location.second) areas.push_back({x,y});
                    auto &area=areas[location.first->second];
                    area.old+=old;
                    area.now+=now;
                    double lost=std::max(0.,old-now)*tip.normal_fraction;
                    if (lost>0) taps.push_back({i,location.first->second,lost,
                                               exterior*lost*cell_area/(.5*face)});
                }
        }
        std::vector<SplitSite> sites(areas.size());
        for (size_t i=0;i<areas.size();++i) {
            const auto &a=areas[i];
            if (a.old>a.now) sites[i]=split_site(a.x,a.y,t,distance,brush.width);
        }
        for (auto &tap:taps) {
            const auto &a=areas[tap.site];
            // Release only the newly uncovered share of the common wet bed.
            double uncovered=std::min(1.,a.old)-std::min(1.,a.now);
            double share=a.old>a.now ? uncovered/(a.old-a.now) : 0;
            tap.weight*=share;
            receding_area+=cell_area*tap.weight;
        }
        exchange_departures(tips,sites,taps,t,true);
    }
