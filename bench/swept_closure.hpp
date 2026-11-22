// Integrate closing depth along the same resolved bristle segments that the
// brush already uses for transfer. Surface transport still uses whole cells.
struct SweptClosure {
    int left=0, top=0, right=0, bottom=0;
    std::vector<double> closing, coverage;
    SqueezePatch work[2];
    std::vector<SqueezePatch::Tip> tips;

    static void interpolate(const std::vector<SqueezePatch::Tip> &a,
                            const std::vector<SqueezePatch::Tip> &b,
                            double fraction, std::vector<SqueezePatch::Tip> &out) {
        out.clear();
        for (size_t i=0;i<b.size();++i) {
            auto tip=SqueezePatch::between(a[i],b[i],fraction);
            if (tip.depth>0 && tip.r>0) out.push_back(tip);
        }
    }

    size_t index(int x,int y) const { return size_t(y-top)*(right-left)+x-left; }
    bool contains(int x,int y) const { return x>=left && x<right && y>=top && y<bottom; }
    double depth(int x,int y) const { return contains(x,y) ? closing[index(x,y)] : 0.; }
    double open(int x,int y) const { return contains(x,y) ? 1.-coverage[index(x,y)] : 1.; }

    void calculate(const std::vector<SqueezePatch::Tip> &a,
                   const std::vector<SqueezePatch::Tip> &b,
                   const SqueezePatch &first,const SqueezePatch &last,int steps,int w,int h) {
        left=w; top=h; right=0; bottom=0;
        for (const SqueezePatch *patch : {&first,&last}) {
            if (patch->depth.empty()) continue;
            left=std::min(left,patch->left); top=std::min(top,patch->top);
            right=std::max(right,patch->right); bottom=std::max(bottom,patch->bottom);
        }
        // Centers and radii are linear within an interval. Their axis-aligned
        // convex bounds are contained in the union box of the endpoints.
        size_t cells=size_t(std::max(0,right-left))*std::max(0,bottom-top);
        closing.assign(cells,0.);
        coverage.assign(cells,0.);
        auto add_coverage=[&](const SqueezePatch &patch,double fraction) {
            for (int y=patch.top;y<patch.bottom;++y)
                for (int x=patch.left;x<patch.right;++x)
                    coverage[index(x,y)]+=fraction*(1.-patch.open_fraction(x,y));
        };
        if (cells==0) return;
        add_coverage(first,.5/steps);
        const SqueezePatch *previous=&first;
        for (int i=1;i<=steps;++i) {
            const SqueezePatch *current=&last;
            if (i<steps) {
                auto &raster=work[i%2];
                interpolate(a,b,double(i)/steps,tips);
                raster.raster(tips,w,h,true);
                current=&raster;
            }
            for (int y=current->top;y<current->bottom;++y)
                for (int x=current->left;x<current->right;++x)
                    closing[index(x,y)]+=std::max(0.,double(current->at(x,y))-previous->at(x,y));
            add_coverage(*current,(i==steps ? .5 : 1.)/steps);
            previous=current;
        }
        for (auto &fraction:coverage) fraction=std::min(1.,fraction);
    }
};
