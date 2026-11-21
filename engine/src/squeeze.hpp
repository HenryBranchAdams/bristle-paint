// Local change in excluded wet depth under the solid tips of a flat.
// All depths use native paint units, and all lateral distances here use pixels.
struct SqueezePatch {
    int left=0, top=0, right=0, bottom=0;
    std::vector<float> depth;
    bool contains(int x, int y) const {
        return x>=left && x<right && y>=top && y<bottom;
    }
    size_t index(int x,int y) const { return size_t(y-top)*(right-left)+x-left; }
    float at(int x,int y) const { return contains(x,y) ? depth[index(x,y)] : 0.f; }
    struct Tip { double x,y,r,depth; };

    void raster(const std::vector<Tip> &tips,int w,int h) {
        left=w; top=h; right=0; bottom=0;
        for (const auto &a : tips) {
            left=std::min(left,std::clamp(int(std::floor(a.x-a.r)),0,w));
            right=std::max(right,std::clamp(int(std::ceil(a.x+a.r)),0,w));
            top=std::min(top,std::clamp(int(std::floor(a.y-a.r)),0,h));
            bottom=std::max(bottom,std::clamp(int(std::ceil(a.y+a.r)),0,h));
        }
        if (left>=right || top>=bottom) { depth.clear(); return; }
        depth.assign(size_t(right-left)*(bottom-top),0.f);
        for (const auto &a : tips) {
            auto disk=EllipticFootprint::oriented(a.r,a.r,1.,0.);
            int x0=std::max(left,int(std::floor(a.x-a.r))), y0=std::max(top,int(std::floor(a.y-a.r)));
            int x1=std::min(right,int(std::ceil(a.x+a.r))), y1=std::min(bottom,int(std::ceil(a.y+a.r)));
            for (int y=y0;y<y1;++y) for (int x=x0;x<x1;++x) {
                auto &value=depth[index(x,y)];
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
