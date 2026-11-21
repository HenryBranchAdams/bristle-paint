// Constrained columns use the available depth between the firm canvas and
// the tuft. Dry open cells accept outflow at zero pressure. A wet open cell
// can pass pressure to its neighbors while accepting part of the outflow.
struct ContactGap {
    int left=0,top=0,nx=0,ny=0;
    std::vector<double> gap,wet,pressure,release;
    static double open() { return std::numeric_limits<double>::infinity(); }

    void reset(int x,int y,int width,int height) {
        left=x; top=y; nx=width; ny=height;
        gap.assign(size_t(nx)*ny,open());
        wet.resize(gap.size());
        release.assign(gap.size(),open());
        pressure.assign(gap.size(),0.);
    }

    template<class F> void neighbors(int i,const F &visit) const {
        if (i%nx>0) visit(i-1);
        if (i%nx+1<nx) visit(i+1);
        if (i>=nx) visit(i-nx);
        if (i+nx<nx*ny) visit(i+nx);
    }

    enum Result { idle, projected, sealed, unconverged };
    Result solve() {
        std::vector<int> active;
        bool excess=false;
        double volume=0,space=0;
        for (int i=0;i<nx*ny;++i) {
            if (std::isfinite(gap[i])) {
                active.push_back(i);
                excess|=wet[i]>gap[i]+1e-9;
                volume+=wet[i];
                space+=gap[i];
            } else if (std::isfinite(release[i])) active.push_back(i);
        }
        if (!excess) return idle;
        if (active.size()==gap.size() && volume>space &&
            std::none_of(release.begin(),release.end(),[](double leak){return std::isfinite(leak);})) return sealed;
        // The window includes one open cell beyond each contact, except at a
        // canvas edge. Missing neighbors there implement a sealed wall.
        for (int iteration=0;iteration<4096;++iteration) {
            double change=0;
            for (int i:active) {
                double sum=std::isfinite(gap[i]) ? wet[i]-gap[i] : 0.;
                int degree=0;
                neighbors(i,[&](int j){sum+=pressure[j]; ++degree;});
                if (!degree) continue;
                double prior=pressure[i];
                double diagonal=degree+(std::isfinite(release[i]) ? release[i] : 0.);
                pressure[i]=std::max(0.,prior+1.45*(sum/diagonal-prior));
                change=std::max(change,std::abs(pressure[i]-prior));
            }
            if (change<1e-9) return projected;
        }
        // Never commit an unconverged pressure projection.
        return unconverged;
    }
};
