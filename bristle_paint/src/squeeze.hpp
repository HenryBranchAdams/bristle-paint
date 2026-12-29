// Local change in excluded wet depth under the solid tips of a flat.
// All depths use native paint units, and all lateral distances here use pixels.
struct SqueezePatch {
    int left=0, top=0, right=0, bottom=0;
    struct Site { float depth=0, fixed=0; };
    // A thick bed can move by the full approach of a bristle. Below
    // a grain use the same cubic conductance as the receiving rim.
    // Integrate dh/ds = -(h/grain)^3 over the remaining approach s.
    static double expelled(double wet,double step,double grain) {
        const double bulk=std::max(0.,wet-grain);
        if (step<=bulk) return step;
        const double thin=wet-bulk;
        const double ratio=thin/grain;
        return wet-thin/std::sqrt(1.+2.*(step-bulk)*ratio*ratio/grain);
    }
    std::vector<Site> sites;
    std::vector<uint16_t> occupied;
    void clear() {
        left=top=right=bottom=0;
        sites.clear();
        occupied.clear();
    }
    double open_fraction(int x,int y) const {
        if (!contains(x,y)) return 1.;
        uint16_t mask=occupied[index(x,y)];
        int count=0;
        while (mask) { mask&=mask-1; ++count; }
        return 1.-count/16.;
    }
    bool contains(int x, int y) const {
        return x>=left && x<right && y>=top && y<bottom;
    }
    size_t index(int x,int y) const { return size_t(y-top)*(right-left)+x-left; }
    float at(int x,int y) const { return contains(x,y) ? sites[index(x,y)].depth : 0.f; }
    double closing(const SqueezePatch &previous,int x,int y) {
        Site &now=sites[index(x,y)];
        if (!previous.contains(x,y)) return now.depth;
        const auto &old=previous.sites[previous.index(x,y)];
        const double change=double(now.depth)-old.depth;
        // Keep the depth already pressed through set pigment while seated.
        // Opening the gap backs out of that material first.
        now.fixed=float(std::max(0.,old.fixed+std::min(0.,change)));
        return change;
    }
    struct Tip { double x,y,r,depth,plane_um=0,dx=0,dy=0; bool sustained=false; };

    // Geometry for an interval between two resolved tuft poses. Vector slots are
    // permanent hair ordinals. An absent contact has zero radius and depth.
    static double change_span(const Tip &a,const Tip &b,double full_depth) {
        double travel=a.r>0 && b.r>0 ? std::hypot(b.x-a.x,b.y-a.y) : 0.;
        double seating=std::max(a.r,b.r)*std::abs(b.depth-a.depth)/full_depth;
        return std::max(travel,seating);
    }
    static Tip between(const Tip &a,const Tip &b,double fraction) {
        Tip result=b.r>0 ? b : a;
        if (a.r>0 && b.r>0) {
            result.x=a.x+(b.x-a.x)*fraction;
            result.y=a.y+(b.y-a.y)*fraction;
            result.r=a.r+(b.r-a.r)*fraction;
        }
        result.depth=a.depth+(b.depth-a.depth)*fraction;
        return result;
    }

    void raster(const std::vector<Tip> &tips,int w,int h,bool sample_area=false) {
        left=w; top=h; right=0; bottom=0;
        for (const auto &a : tips) {
            left=std::min(left,std::clamp(int(std::floor(a.x-a.r)),0,w));
            right=std::max(right,std::clamp(int(std::ceil(a.x+a.r)),0,w));
            top=std::min(top,std::clamp(int(std::floor(a.y-a.r)),0,h));
            bottom=std::max(bottom,std::clamp(int(std::ceil(a.y+a.r)),0,h));
        }
        if (left>=right || top>=bottom) { sites.clear(); return; }
        sites.assign(size_t(right-left)*(bottom-top),{});
        if (sample_area) occupied.assign(sites.size(),0);
        for (const auto &a : tips) {
            auto disk=EllipticFootprint::oriented(a.r,a.r,1.,0.);
            int x0=std::max(left,int(std::floor(a.x-a.r))), y0=std::max(top,int(std::floor(a.y-a.r)));
            int x1=std::min(right,int(std::ceil(a.x+a.r))), y1=std::min(bottom,int(std::ceil(a.y+a.r)));
            for (int y=y0;y<y1;++y) for (int x=x0;x<x1;++x) {
                auto cell=index(x,y);
                if (sample_area && occupied[cell] != 0xFFFFu) {
                    // Combine the 4x4 sample bits before updating the cell.
                    unsigned mask=0;
                    for (int k=0;k<16;++k) {
                        double dx=x+(k%4+.5)/4.-a.x, dy=y+(k/4+.5)/4.-a.y;
                        mask|=unsigned(dx*dx+dy*dy<a.r*a.r)<<k;
                    }
                    occupied[cell]|=uint16_t(mask);
                }
                auto &value=sites[cell].depth;
                if (float(a.depth) > value)
                    value=std::max(value,float(a.depth*disk.mean<false>(x+.5-a.x,y+.5-a.y,1.)));
            }
        }
    }
    struct Outlet { int x,y,dx,dy; double weight; };
    // Search for the open rim. Inside a tuft a second hair can block a
    // direction. A shorter route to free paint gets greater weight.
    double outlets(int x,int y,int w,int h,Outlet (&rays)[8],int &count) const {
        double sum=0;
        count=0;
        for (int dy=-1;dy<=1;++dy) for (int dx=-1;dx<=1;++dx) {
            if (dx==0 && dy==0) continue;
            int xx=x+dx, yy=y+dy, steps=1;
            while (at(xx,yy)>0) { xx+=dx; yy+=dy; ++steps; }
            if (xx<0 || xx>=w || yy<0 || yy>=h) continue;
            double weight=1./(double(steps)*steps*(dx*dx+dy*dy));
            rays[count++]={xx,yy,dx,dy,weight};
            sum+=weight;
        }
        return sum;
    }
};
