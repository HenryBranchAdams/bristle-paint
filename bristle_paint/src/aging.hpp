// A coat can lose mobility while staying above a differently colored wet coat.
// Within a single pass, keep the recipe of the setting paint by volume.
// Older RGB finishes instead fold changes of color into an affine prefix.
struct CoatOptics {
    struct Slice { double amount; float donor; };
    struct Timing {
        double last_wet=-1;
        float last_at=0, expires=0;
    };
    // Only older clocks and explicitly recorded cross sections need a
    // history beyond the fixed recipe, thickness and diluted portion.
    struct Record {
        Color additive{}, transmission{1,1,1};
        Timing timing;
        std::vector<Slice> slices;
    };
    Recipe last{};
    double amount=0, film=0;
    std::unique_ptr<Record> history;

    const std::vector<Slice> &recorded_slices() const {
        static const std::vector<Slice> empty;
        return history ? history->slices : empty;
    }

    Record &extend() {
        if (!history) history=std::make_unique<Record>();
        return *history;
    }
    bool present() const {
        if (!history) return amount>0;
        auto t=history->transmission;
        return amount>0 || t.r!=1 || t.g!=1 || t.b!=1;
    }
    Color prefix(Color ground) const {
        if (!history) return ground;
        auto a=history->additive,t=history->transmission;
        return {a.r+ground.r*t.r,a.g+ground.g*t.g,a.b+ground.b*t.b};
    }
    Color render(CoatingResponse response,Color ground,const Paint &wet={},float wet_film=0) const {
        Color under=prefix(ground);
        if (amount && last==wet.color.parts)
            return optics.coat(under,last,float(amount+wet.amount),float(film+wet_film),response);
        return optics.coat(optics.coat(under,last,float(amount),float(film),response),wet.color.parts,wet.amount,wet_film,response);
    }
    void fold_last(CoatingResponse response) {
        if (!amount) return;
        auto coat=optics.layer(last,float(amount),float(film),response);
        auto white=coat.over({1,1,1});
        auto black=coat.over({});
        auto &record=extend();
        record.additive=coat.over(record.additive);
        auto &t=record.transmission;
        t={t.r*(white.r-black.r),t.g*(white.g-black.g),t.b*(white.b-black.b)};
        amount=film=0;
    }
    void add(CoatingResponse response,double q,double thin,Tint color,bool record) {
        if (q<=0) return;
        if (amount && color.parts!=last) {
            if (response.oil_clock || response.finite()) color.parts=mix(last,color,float(q/(q+amount))).parts;
            else fold_last(response);
        }
        last=color.parts;
        amount+=q;
        film+=thin;
        if (record) {
            auto &slices=extend().slices;
            if (!slices.empty() && slices.back().donor==color.tracer) slices.back().amount+=q;
            else slices.push_back({q,color.tracer});
        }
    }
    void over(CoatingResponse response,CoatOptics &&top) {
        if (response.oil_clock || response.finite()) {
            // The corresponding mobile stores are combined in the same step.
            top.add(response,amount,film,last,false);
        } else {
            fold_last(response);
            if (history) {
                auto &record=top.extend();
                record.additive=top.prefix(history->additive);
                auto &t=record.transmission;
                auto lower=history->transmission;
                t={lower.r*t.r,lower.g*t.g,lower.b*t.b};
            }
        }
        if (!recorded_slices().empty()) {
            auto &lower=history->slices;
            auto &upper=top.extend().slices;
            lower.insert(lower.end(),upper.begin(),upper.end());
            upper=std::move(lower);
        }
        *this=std::move(top);
        if (history) history->timing.last_wet=-1;
    }
};

// Older studies move this paint as a single pool. Surface pickup uses
// the same stack for pigment transport and for the light passing through it.
struct BuriedCoat {
    CoatOptics fixed;
    Tint color{};
    double wet=0, film=0;

    void add_on_top(CoatingResponse response,BuriedCoat &&top) {
        const double total=wet+top.wet;
        if (top.wet>0) color=wet>0 ? mix(color,top.color,float(top.wet/total)) : top.color;
        wet=total;
        film+=top.film;
        fixed.over(response,std::move(top.fixed));
    }
};

struct CuringCell {
    CoatOptics strata[3]; // Buried, exposed, current pass, in deposition order.
    static constexpr unsigned pooled_coats=8;
    std::unique_ptr<std::vector<BuriedCoat>> buried;
    double bound=0,donor=0,ground=0;

    // Undo rounding when subtracting the very coats summed to get a
    // lift. Even a one-bit remainder would keep the layer stack alive.
    static double draw(double available,double reach,double drawn,size_t count=3) {
        const double error=count*std::numeric_limits<double>::epsilon();
        return available-reach <= error*(available+drawn) ? available : reach;
    }

    // Sample the part of the stack within reach, top down. A hair collects
    // some fraction of that column, a cut takes all of it, a tint takes none.
    RidgeFlow::Mixture contact(Cell &c,double reach,double fraction,double above=0.) {
        RidgeFlow::Mixture touched, left;
        touched.workable_until=c.buried.workable_until;
        for (auto it=buried->rbegin();it!=buried->rend();++it) {
            auto &coat=*it;
            if (coat.wet<=0) continue;
            if (reach>0) {
                const double q=draw(coat.wet,reach,above+touched.amount,buried->size()+2);
                const double thin=coat.film*(q/coat.wet);
                touched.add_color(coat.color,q);
                touched.film+=thin;
                coat.wet-=q*fraction;
                coat.film-=thin*fraction;
                reach-=q;
            }
            if (fraction>0) {
                left.add_color(coat.color,coat.wet);
                left.film+=coat.film;
            }
        }
        touched.wet=touched.amount;
        if (fraction>0) {
            c.buried.amount=float(left.amount);
            c.buried_roundoff=left.amount-c.buried.amount;
            c.buried_film=float(left.film);
            if (left.amount>0) c.buried.color=left.color();
        }
        return touched;
    }
};

// Same index as the canvas. Only cells with curing paint own a layer stack.
using CuringPlane = std::vector<std::unique_ptr<CuringCell>>;

// Paint keeps its own age. The stiffest coat between here and the
// surface limits how much of each color can travel.
struct OilClock {
    float now;
    double rate;
    bool palette;
    double before=1,after=1,open=1;

    OilClock(float t,double seconds_per_day,double depth_um,bool winton)
        : now(t),rate(1./(seconds_per_day*(1.+std::max(0.,depth_um-100.)/1500.))),palette(winton) {}

    double daily_rate(const Recipe &p) const {
        if (!palette) return 1./5.;
        // The named pigments are red, yellow, blue and umber. White is
        // the balance after clear medium. Treat the medium as drying
        // at the middle rate, like blue and white.
        return 1./5.+p[3]*(1./2.-1./5.)+(p[0]+p[1])*(1./7.-1./5.);
    }
    static double workable(double x) {
        if (float(x)>=1.f) return 0.;
        return (1.-x)*(1.-x)*(1.+2.*x);
    }
    // Return this coat's mobility and update the limit for the coat below.
    // A trace thinner than a pigment grain only screens part of the cell.
    // Add the covered fractions so splitting a film leaves the same limit.
    static double screen(double &limit,double exposure,double um) {
        constexpr double grain_um=2.;
        const double open=workable(exposure);
        if (open>=limit) return limit;
        limit=std::max(open,limit-(1.-open)*(um/grain_um));
        return open;
    }
    // A previous lift leaves set pigment above the undisturbed paint.
    // A reprint carries the age, but the set pigment stayed at the source.
    // Both the brush and the surface reflection sample the actual thickness.
    static double sample(double &reach,double total,double wet,double open) {
        if (reach>=total) {
            reach-=total;
            return wet;
        }
        const double depth=reach;
        reach=0;
        if (wet>=total*open) return depth*(wet/total);
        const double residue=total-wet/open;
        return std::max(0.,depth-residue)*open;
    }
    // The amount in a wet store has already lost its earlier fixed share.
    // Use a ratio so two waits and their sum leave the same amount.
    double advance(Tint &color,float at,double um) {
        if (after<=0) return 0.;
        const double x=color.exposure;
        if (at<now) color.exposure=std::min(1.,x+(now-at)*rate*daily_rate(color.parts));
        const double prev=screen(before,x,um);
        open=screen(after,color.exposure,um);
        return open>0 ? std::min(1.,open/prev) : 0.;
    }
};
