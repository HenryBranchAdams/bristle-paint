    // A normal departure samples the last pressed end face. Each tip owns a
    // share of its exterior coating. All coincident tips share the same bed.
    struct LeavingTip {
        Hair *hair;
        float x,y,approach,overlap,normal_fraction;
        float final_approach=0;
    };
    struct SplitSite {
        int x,y,slot;
        double wet=0, coverage=0;
    };
    struct SplitTap {size_t tip,site; double weight,outside;};

    SplitSite split_site(int x,int y,float t,float distance,float width) {
        size_t k=size_t(y)*w+x;
        Cell &c=canvas[k];
        expose(c,t,distance,width);
        auto fixed=curing.find(k);
        const Paint *paint[3]={&c.buried,&c.exposed,&c.pass};
        int slot=2;
        while (slot>=0 && paint[slot]->amount<=0) {
            if (fixed!=curing.end()) {
                const auto &coat=fixed->second.strata[slot];
                if (coat.amount || coat.transmission.r!=1 || coat.transmission.g!=1 ||
                    coat.transmission.b!=1) { slot=-1; break; }
            }
            --slot;
        }
        double wet=slot>=0 ? std::min(paint[slot]->amount,full_rework_depth)*cell_area : 0;
        return {x,y,slot,wet,0};
    }
    void split_departing(Brush &brush,const std::vector<LeavingTip> &tips,float t,float distance) {
        std::vector<SplitSite> sites;
        std::unordered_map<size_t,size_t> lookup;
        std::vector<SplitTap> taps;
        for (size_t i=0;i<tips.size();++i) {
            const LeavingTip &s=tips[i];
            Hair &hair=*s.hair;
            double r=hair.radius,face=pi*r*r, length=brush.width*contact_feed.wet_length_widths;
            double dose=hair.skin.amount*face/(face+2*pi*r*length);
            auto patch=EllipticFootprint::oriented(r,r,1,0);
            for (int y=std::max(0,int(std::floor((s.y-r)/pitch))); y<h && y<(s.y+r)/pitch; ++y)
                for (int x=std::max(0,int(std::floor((s.x-r)/pitch))); x<w && x<(s.x+r)/pitch; ++x) {
                    size_t k=size_t(y)*w+x;
                    Cell &c=canvas[k];
                    double weight=patch.mean<false>((x+.5)*pitch-s.x,(y+.5)*pitch-s.y,pitch);
                    if (weight<=0) continue;
                    double zero=-s.approach*full_indent_um-paint_unit_um*RidgeFlow::height(c);
                    double span=s.overlap*full_indent_um;
                    weight*=contact_ground.limits.empty() ? unit(float((c.ground_um-zero)/span)) :
                        contact_ground.elliptical<false>(x,y,s.x,s.y,zero,span,patch);
                    weight*=s.normal_fraction;
                    if (weight<=0) continue;
                    auto pos=lookup.emplace(k,sites.size());
                    if (pos.second) sites.push_back(split_site(x,y,t,distance,brush.width));
                    SplitSite &site=sites[pos.first->second];
                    site.coverage+=weight;
                    taps.push_back({i,pos.first->second,weight,dose*weight*cell_area/(.5*face)});
                }
        }
        exchange_departures(tips,sites,taps,t);
    }

    void exchange_departures(const std::vector<LeavingTip> &tips,const std::vector<SplitSite> &sites,
                             const std::vector<SplitTap> &taps,float t,bool grouped=false) {
        std::vector<double> requested(tips.size()),give(tips.size());
        std::vector<Paint> received(tips.size());
        std::vector<double> changes;
        for (const auto &tap:taps) {
            const SplitSite &s=sites[tap.site];
            double bed=s.wet*tap.weight/std::max(1.,s.coverage);
            double q=split_to_ground*tap.outside-(1-split_to_ground)*bed;
            changes.push_back(q);
            if (q<0) requested[tap.tip]-=q;
            else give[tap.tip]+=q;
        }
        // Remove the old surface color before printing any incoming pigment.
        for (size_t j=0;j<taps.size();++j) {
            const auto &tap=taps[j];
            if (changes[j]>=0) continue;
            const SplitSite &s=sites[tap.site];
            Cell &c=canvas[size_t(s.y)*w+s.x];
            Hair &hair=*tips[tap.tip].hair;
            double room=std::max(0.,double(hair.skin_capacity-hair.skin.amount)+give[tap.tip]);
            double budget=(-changes[j]/cell_area)*std::min(1.,room/requested[tap.tip]);
            RidgeFlow::Mixture lifted;
            double before=RidgeFlow::height(c);
            if (s.slot==2) lift_wet(c.pass,c.pass_roundoff,c.pass_film,budget,lifted);
            if (s.slot==1) lift_wet(c.exposed,c.exposed_roundoff,c.exposed_film,budget,lifted);
            if (s.slot==0) lift_wet(c.buried,c.buried_roundoff,c.buried_film,budget,lifted);
            if (lifted.amount<=0) continue;
            double volume=lifted.amount*cell_area, donor=lifted.tag*cell_area;
            Color color{float(lifted.red/lifted.amount),float(lifted.green/lifted.amount),
                        float(lifted.blue/lifted.amount),float(donor/volume)};
            received[tap.tip].add(float(volume),color);
            c.rubbed*=float(std::max(0.,1.-lifted.amount/before));
            ridge.mark(s.x,s.y);
            transferred_in+=volume;
            picked_tracer+=donor;
            paper_paint-=volume;
            split_uptake+=volume;
            if (trace) trace->record(TransferKind::pickup,s.x,s.y,hair.ordinal,hair.ordinal,2,volume,donor);
        }
        // On a receding face, a single pose can emit many sub-float cell doses.
        // Debit the skin once and distribute the quantity it actually released.
        std::vector<double> ratio(tips.size(),1);
        if (grouped)
            for (size_t i=0;i<tips.size();++i)
                if (give[i]>0) ratio[i]=tips[i].hair->skin.remove(float(give[i]))/give[i];
        for (size_t j=0;j<taps.size();++j) {
            const auto &tap=taps[j];
            if (changes[j]<=0) continue;
            const SplitSite &s=sites[tap.site];
            Hair &hair=*tips[tap.tip].hair;
            float volume=grouped ? float(changes[j]*ratio[tap.tip]) : hair.skin.remove(float(changes[j]));
            float depth=volume/cell_area;
            Color color=hair.skin.color;
            Cell &c=canvas[size_t(s.y)*w+s.x];
            c.pass.add(depth,color);
            c.pass_film+=depth;
            date_deposit(c,depth,t);
            ridge.mark(s.x,s.y);
            transferred_out+=volume;
            paper_paint+=volume;
            deposited_tracer+=double(volume)*color.tracer;
            split_deposit+=volume;
            if (trace) trace->record(TransferKind::foot,s.x,s.y,hair.ordinal,hair.ordinal,2,volume,double(volume)*color.tracer);
        }
        for (size_t i=0;i<tips.size();++i)
            tips[i].hair->skin.add(received[i].amount,received[i].color);
    }
