// Bench-only mobility law. Input heights are in native paint depth units.
// A positive cutoff regularizes thin or closed faces; sweep it in the study.
struct ChannelGap : ContactGap {
    inline static double cutoff=.1;
    inline static bool vary_covered=true,vary_exterior=true,scale_release=true;
    std::vector<double> mobility, east, south, diagonal, leak;
    double face(int i,int j) const {
        if (cutoff<0) return 1.;
        if (j==i+1 && i/nx==j/nx) return east[i];
        if (i==j+1 && i/nx==j/nx) return east[j];
        return south[std::min(i,j)];
    }
    Result solve() {
        if (cutoff<0) return ContactGap::solve();
        const int n=nx*ny;
        mobility.assign(n,0.);
        east.assign(n,0.);
        south.assign(n,0.);
        diagonal.assign(n,0.);
        leak.assign(n,0.);
        std::vector<int> active;
        bool excess=false;
        double excess_volume=0;
        for (int i=0;i<n;++i) {
            const bool covered=std::isfinite(gap[i]);
            if (!covered && !std::isfinite(release[i])) continue;
            active.push_back(i);
            excess|=covered && wet[i]>gap[i]+1e-9;
            if (covered) excess_volume+=wet[i]-gap[i];
            // Mid-closure height gives an escape path as a moving plate seats.
            double h=covered ? gap[i]+.5*std::max(0.,wet[i]-gap[i]) : wet[i];
            h=std::max(h,cutoff);
            bool vary=covered ? vary_covered : vary_exterior;
            double local=(covered ? 1. : 4.)*h*h*h;
            mobility[i]=vary ? local : 1.;
            if (std::isfinite(release[i])) leak[i]=release[i]*(scale_release ? local : 1.);
        }
        if (!excess) return idle;
        if (active.size()==size_t(n) &&
            std::none_of(release.begin(),release.end(),[](double r){return std::isfinite(r);}) &&
            excess_volume>0) return sealed;
        auto conductance=[&](int i,int j) {
            double a=mobility[i],b=mobility[j];
            // A dry exterior cell is a zero-pressure outlet, extended half
            // a cell at the source mobility. Interior resistances are in series.
            if (a==0 || b==0) return a+b;
            return 2.*std::min(a,b)/(1.+std::min(a,b)/std::max(a,b));
        };
        for (int i=0;i<n;++i) {
            if (i%nx+1<nx) east[i]=conductance(i,i+1);
            if (i+nx<n) south[i]=conductance(i,i+nx);
        }
        for (int i:active) {
            diagonal[i]=leak[i];
            neighbors(i,[&](int j){diagonal[i]+=face(i,j);});
        }
        for (int it=0;it<96;++it) {
            double residual=0;
            for (int i:active) {
                if (diagonal[i]==0) continue;
                double rhs=std::isfinite(gap[i]) ? wet[i]-gap[i] : 0.;
                neighbors(i,[&](int j){rhs+=face(i,j)*pressure[j];});
                double previous=pressure[i];
                pressure[i]=std::max(0.,previous+1.45*(rhs/diagonal[i]-previous));
                residual=std::max(residual,std::abs(pressure[i]-previous)*diagonal[i]);
            }
            if (residual<1e-9) return projected;
        }
        // Thin necks couple nearly uniform high-pressure regions very weakly.
        // After the local sweeps, solve on the compressed region as a whole.
        // If a neighbor reaches capacity, include it in the following solve.
        std::vector<double> residual(n),direction(n),product(n);
        auto apply=[&](const std::vector<double> &v,int i) {
            double sum=leak[i]*v[i];
            neighbors(i,[&](int j){sum+=face(i,j)*(v[i]-v[j]);});
            return sum;
        };
        for (int pass=0;pass<n;++pass) {
            std::vector<int> flowing;
            double norm=0,error=0;
            std::fill(direction.begin(),direction.end(),0.);
            for (int i:active) {
                if (diagonal[i]==0) continue;
                double source=std::isfinite(gap[i]) ? wet[i]-gap[i] : 0.;
                double r=source-apply(pressure,i);
                if (pressure[i]<=0 && r<=1e-10) continue;
                flowing.push_back(i);
                residual[i]=r;
                direction[i]=r/diagonal[i];
                norm+=r*direction[i];
                error=std::max(error,std::abs(r));
            }
            if (error<1e-9) return projected;
            for (int it=0;it<2*int(flowing.size())+8;++it) {
                double energy=0;
                for (int i:flowing) {
                    product[i]=apply(direction,i);
                    energy+=direction[i]*product[i];
                }
                if (!(energy>0)) break;
                double step=norm/energy,next=0,peak=0;
                for (int i:flowing) {
                    pressure[i]+=step*direction[i];
                    residual[i]-=step*product[i];
                    next+=residual[i]*residual[i]/diagonal[i];
                    peak=std::max(peak,std::abs(residual[i]));
                }
                if (peak<1e-10) break;
                for (int i:flowing) direction[i]=residual[i]/diagonal[i]+(next/norm)*direction[i];
                norm=next;
            }
            for (int i:flowing) pressure[i]=std::max(0.,pressure[i]);
        }
        return unconverged;
    }
};
