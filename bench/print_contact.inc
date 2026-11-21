// Replay a recorded unloaded contact at the same pose and hair, or remove one
// exchange route. Used only during the first receiver stroke in the bench build.
struct PrintProbe {
    enum { record = 1, path = 2, axes = 4, no_pocket = 8, no_lateral = 16, gap_limit = 32, fixed_flank = 64, exact = 128, local_exchange = 256 };
    struct Contact {
        int hair;
        double ms;
        float x, y, force, transfer, gap, reach;
        double clearance, overlap;
        bool solid, immersed;
    };
    struct Tip {
        int hair;
        float t, x, y, along, across, flank;
    };
    int mode = 0, refinement = 1;
    // Gross label flow into and out of the protected store, by previous tip spacing.
    double flow[5][2]{};
    double tip_out=0, skin_out=0;
    int reached_samples=0;
    static int spacing(const std::vector<Hair> &hairs, size_t j, size_t start, size_t end) {
        if (start==end) return 4;
        const Hair &a=hairs[j];
        double shortest=std::numeric_limits<double>::infinity();
        bool unknown=false;
        auto inspect=[&](const Hair &b) {
            if (!a.down || !b.down) { unknown=true; return; }
            double span=std::hypot(a.x-b.x,a.y-b.y)/(a.radius+b.radius)-1.;
            shortest=std::min(shortest,span);
        };
        if (j>start) inspect(hairs[j-1]);
        if (j<end) inspect(hairs[j+1]);
        if (shortest<=0) return 0;
        if (shortest<=std::sqrt(2.)) return 1;
        return unknown ? 3 : 2;
    }
    bool reached(const Hair &a) const {
        return !(mode & local_exchange) || (a.down && (a.mechanical_contact || a.immersed_only));
    }
    void exchange(std::vector<Hair> &hairs, size_t j, size_t start, size_t end, float advance) {
        if ((mode & no_pocket) || !reached(hairs[j])) return;
        Hair &a=hairs[j];
        int group=spacing(hairs,j,start,end);
        double before=a.pocket.amount;
        auto skin=a.skin.color.tracer, pocket=a.pocket.color.tracer;
        a.exchange_pocket(start!=end && (!(mode & gap_limit) || group!=2),advance, mode & exact);
        double delta=a.pocket.amount-before;
        if (delta>0) flow[group][0]+=delta*skin;
        else flow[group][1]-=delta*pocket;
    }
    size_t ic = 0, it = 0;
    bool aligned = true;
    std::vector<Contact> contacts;
    std::vector<Tip> tips;

    void start(int value) {
        mode = value;
        tip_out=skin_out=0;
        reached_samples=0;
        for (auto &pair : flow) pair[0]=pair[1]=0.;
        ic = it = 0;
        aligned = true;
        if (mode & record) {
            contacts.clear();
            tips.clear();
        }
    }
    void pose(Hair &h, double ms, float &x, float &y, float &force, float &transfer,
              float &gap, float &reach) {
        if (h.mechanical_contact || h.immersed_only) ++reached_samples;
        if (mode & record) {
            contacts.push_back({h.ordinal,ms,x,y,force,transfer,gap,reach,
                                h.center_clearance_um,h.tip_overlap,h.mechanical_contact,h.immersed_only});
        } else if (mode & path) {
            if (ic >= contacts.size()) { aligned=false; return; }
            auto c = contacts[ic++];
            aligned &= c.hair==h.ordinal && c.ms==ms;
            x=c.x; y=c.y; force=c.force; transfer=c.transfer; gap=c.gap; reach=c.reach;
            h.center_clearance_um=c.clearance; h.tip_overlap=c.overlap;
            h.mechanical_contact=c.solid; h.immersed_only=c.immersed;
        }
    }
    void tip(const Hair &h, float t, float x, float y, float &along, float &across) {
        if (mode & record) {
            tips.push_back({h.ordinal,t,x,y,along,across,0});
        } else if (mode & axes) {
            if (it >= tips.size()) { aligned=false; return; }
            auto v=tips[it++];
            aligned &= v.hair==h.ordinal && v.t==t && v.x==x && v.y==y;
            along=v.along; across=v.across;
        }
    }
    void flank(float &contact) {
        if (mode & record) tips.back().flank=contact;
        else if ((mode & fixed_flank) && aligned) contact=tips[it-1].flank;
    }
    bool matched() const {
        return aligned && (!(mode & path) || ic==contacts.size()) &&
               (!(mode & axes) || it==tips.size());
    }
};
static PrintProbe print_probe;
