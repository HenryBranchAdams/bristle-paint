// Instrumentation only. Transport source moments with the very same parcel
// fractions as paint, so a remote outlet can be attributed to its actual donors.
struct FirstWetting {
    using Moment = std::array<double,4>;  // volume times x, y, squared radius, wet depth
    double *records=nullptr;
    int left=0,top=0,width=0,height=0;
    std::vector<Moment> moments;
    std::vector<double> wet;
    const std::vector<SqueezePatch::Tip> *tips=nullptr;
    double *site(int x,int y) {
        if (!records || x<left || y<top || x>=left+width || y>=top+height) return nullptr;
        return records+8*((y-top)*width+x-left);
    }
    void direct(int x,int y,double um,double ms) {
        double *r=site(x,y);
        if (!r || r[0] || um<=0) return;
        r[0]=1; r[1]=ms; r[2]=um;
    }
    void arrival(int x,int y,int index,double volume,double share,double unit,double ms,double depth) {
        double *r=site(x,y);
        if (!r || r[0] || volume*share<=0) return;
        const Moment &m=moments[index];
        r[0]=2; r[1]=ms; r[2]=unit*volume*share;
        double mean_square=(m[2]-2*x*m[0]-2*y*m[1])/volume+(x*x+y*y);
        r[3]=std::sqrt(std::max(0.,mean_square));
        r[4]=unit*m[3]/volume;
        double gap=std::numeric_limits<double>::infinity();
        for (const auto &tip:*tips)
            gap=std::min(gap,std::hypot(tip.x-(x+.5),tip.y-(y+.5))-tip.r);
        r[5]=std::max(0.,gap);
        r[6]=depth; r[7]=wet[index]*unit;
    }
};
