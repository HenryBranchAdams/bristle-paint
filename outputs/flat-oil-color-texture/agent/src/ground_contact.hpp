// The measured bare surface can have a smaller sampling pitch than the paint.
// Only the normal contact calculation sees this grid. Each paint inventory
// continues to belong to exactly one canvas cell.
struct GroundContact {
    int nx = 0, ny = 0, cols = 0, rows = 0;
    double pitch = 0, datum = 0;
    std::vector<float> samples;
    std::vector<std::pair<float,float>> limits;

    void initialize(const float *z, int sx, int sy, int w, int h, double px, double origin, int mode) {
        *this = GroundContact{};
        if (mode == 0 || (sx <= w && sy <= h))
            return;
        size_t n = size_t(sx)*sy;
        auto range = std::minmax_element(z, z+n);
        if (*range.first == *range.second)
            return;
        nx=sx; ny=sy; cols=w; rows=h; pitch=px; datum=origin;
        samples.assign(z, z+n);
        if (mode == 2)
            limits.resize(size_t(w)*h);
    }

    double height_at(double x, double y) const {
        double u = std::clamp(x*nx/(cols*pitch)-.5, 0., double(nx-1));
        double v = std::clamp(y*ny/(rows*pitch)-.5, 0., double(ny-1));
        int i = int(u), j = int(v);
        auto row = [&](int k) {
            size_t offset = size_t(k)*nx;
            return (1-(u-i))*samples[offset+i] + (u-i)*samples[offset+std::min(i+1,nx-1)];
        };
        return (1-(v-j))*row(j) + (v-j)*row(std::min(j+1,ny-1)) - datum;
    }

    // Average the fraction of attainable normal overlap, weighted by the
    // pressure law on each measured patch. zero is the relative ground height
    // at first contact and span the extra height needed for full acceptance.
    template<class Weight>
    float acceptance(int col, int row, double x, double y, double zero, double span,
                     const Weight &weight) const {
        if (!(span > 0))
            return 0;
        auto bounds = limits[size_t(row)*cols+col];
        if (double(bounds.first)-datum >= zero+span)
            return 1;
        if (double(bounds.second)-datum <= zero)
            return 0;
        auto gate = [&](float z) { return std::clamp(((double(z)-datum)-zero)/span, 0., 1.); };
        if (bounds.first == bounds.second)
            return float(gate(bounds.first));
        int top=row*ny, bottom=(row+1)*ny, left=col*nx, right=(col+1)*nx;
        double total=0, accepted=0;
        for (int j=top/rows; j<=(bottom-1)/rows; ++j) {
            int y0=std::max(top,j*rows), y1=std::min(bottom,(j+1)*rows);
            double height=(y1-y0)*pitch/ny, dy=.5*(y0+y1)*pitch/ny-y;
            for (int i=left/cols; i<=(right-1)/cols; ++i) {
                int x0=std::max(left,i*cols), x1=std::min(right,(i+1)*cols);
                double width=(x1-x0)*pitch/nx, dx=.5*(x0+x1)*pitch/nx-x;
                double integral=width*height*weight(dx,dy,width,height);
                accepted += integral*gate(samples[size_t(j)*nx+i]);
                total += integral;
            }
        }
        return total > 0 ? float(accepted/total) : 0.f;
    }

    template<bool squared>
    float elliptical(int col, int row, double x, double y, double zero, double span,
                     const EllipticFootprint &foot) const {
        return acceptance(col,row,x,y,zero,span,[&](double dx,double dy,double width,double height) {
            return foot.rectangle<squared>(dx,dy,width,height);
        });
    }
};
