// A coat can lose mobility while staying above a differently colored wet coat.
// The two fractions normally share one recipe. If the brush keeps stirring
// a coat that has started to set, retain the recipe of the fixed part.
struct CoatOptics {
    struct Slice { double amount; float donor; };
    struct Timing {
        double last_wet=-1;
        float last_at=0, expires=0;
    };
    struct Record {
        Color additive{}, transmission{1,1,1};
        Recipe last{};
        Timing timing;
        std::vector<Slice> slices;
    };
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
    void keep_fixed_color(const Recipe &wet) {
        if (amount>0 && !history) extend().last=wet;
    }
    const Recipe &recipe(const Recipe &wet) const {
        return history ? history->last : wet;
    }
    Color render(CoatingResponse response,Color ground,const Paint &wet,float wet_film=0) const {
        Color under=prefix(ground);
        const auto &last=recipe(wet.color.parts);
        if (amount && last==wet.color.parts)
            return optics.coat(under,last,float(amount+wet.amount),float(film+wet_film),response);
        return optics.coat(optics.coat(under,last,float(amount),float(film),response),wet.color.parts,wet.amount,wet_film,response);
    }
    void fold_last(CoatingResponse response) {
        if (!amount) return;
        auto &record=extend();
        auto coat=optics.layer(record.last,float(amount),float(film),response);
        auto white=coat.over({1,1,1});
        auto black=coat.over({});
        record.additive=coat.over(record.additive);
        auto &t=record.transmission;
        t={t.r*(white.r-black.r),t.g*(white.g-black.g),t.b*(white.b-black.b)};
        amount=film=0;
    }
    void add(CoatingResponse response,double q,double thin,Tint color,bool record) {
        if (q<=0) return;
        if (!response.oil_clock || history || record) {
            auto &last=extend().last;
            if (amount && color.parts!=last) {
                if (response.oil_clock || response.finite()) color.parts=mix(last,color,float(q/(q+amount))).parts;
                else fold_last(response);
            }
            last=color.parts;
        }
        amount+=q;
        film+=thin;
        if (record) {
            auto &slices=extend().slices;
            if (!slices.empty() && slices.back().donor==color.tracer) slices.back().amount+=q;
            else slices.push_back({q,color.tracer});
        }
    }
    void over(CoatingResponse response,CoatOptics &&top) {
        if (response.finite()) {
            // The corresponding mobile stores are combined in the same step.
            if (amount) top.add(response,amount,film,extend().last,false);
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
    CuringCell()=default;
    explicit CuringCell(const Cell &c) : bound(c.bound),donor(c.bound_tracer),ground(c.bound) {}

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

    static constexpr double grain_um=2., thin_um=100.;
    static double delay(double um) { return 1.+std::max(0.,um-thin_um)/1500.; }
    OilClock(float t,double seconds_per_day,double depth_um,bool winton)
        : now(t),rate(1./(seconds_per_day*delay(depth_um))),palette(winton) {}

    double daily_rate(const Recipe &p) const {
        if (!palette) return 1./5.;
        // The named pigments are red, yellow, blue and umber. White is
        // the balance after clear medium. Treat the medium as drying
        // at the middle rate, like blue and white.
        return 1./5.+p[3]*(1./2.-1./5.)+(p[0]+p[1])*(1./7.-1./5.);
    }
    static double workable(double x) {
        if (float(x)>=1.f) return 0.;
        // As at the dry end, stop at the precision of the stored film.
        // A subsecond touch should not start a second pigment inventory.
        const double fraction=(1.-x)*(1.-x)*(1.+2.*x);
        return float(fraction)==1.f ? 1. : fraction;
    }
    // Strict lower bound on when a fresh coat can start to stiffen. For
    // x <= 0.00009 the loss 3x² - 2x³ is below half a float step below 1.
    // Use the thin-film rate. A thicker stack can only delay this change.
    static constexpr double fresh = 0.00009;
    static_assert(3*fresh*fresh < .25*std::numeric_limits<float>::epsilon());
    float fully_open_until(const Tint &color, float at) const {
        if (color.exposure < 0 || color.exposure >= fresh) return 0;
        return float(at + (fresh - color.exposure) / (rate * daily_rate(color.parts)));
    }
    // Return this coat's mobility and update the limit for the coat below.
    // A trace thinner than a pigment grain only screens part of the cell.
    // Add the covered fractions so splitting a film leaves the same limit.
    static double screen(double &limit,double exposure,double um) {
        const double open=workable(exposure);
        if (open>=limit) return limit;
        limit=std::max(open,limit-(1.-open)*(um/grain_um));
        return open;
    }
    // Connected wet coats slow the clock only until they set. A skin
    // can cut off all the coats below it at once. Measure these changes
    // in fractions of the wait on a thin film, common to every pigment.
    template<class Layers> void adjust_for_layers(Layers layers) {
        int coats=0;
        auto closed=[&](double progress) {
            double limit=1.;
            int seen=0;
            layers([&](double um,double age,double speed,bool) {
                screen(limit,age+progress*speed,um);
                return ++seen<coats && limit>0.;
            });
            return limit<=0.;
        };
        std::vector<std::pair<double,double>> changes;
        double total=0.,connected_until=1.;
        layers([&](double um,double age,double speed,bool wet) {
            ++coats;
            double end=connected_until;
            if (age>=1.) end=0.;
            else if (speed*end>1.-age) end=(1.-age)/speed;
            if (wet) {
                total+=um;
                if (end<1.) changes.emplace_back(end,um);
            }
            if (end<connected_until) {
                if (um>=grain_um || closed(end)) connected_until=end;
                else if (closed(connected_until)) {
                    // A trace can close the last gap later as the surface
                    // stiffens. Locate that point along the thin-film clock.
                    double low=end;
                    while (connected_until-low>1.e-10) {
                        const double mid=.5*(low+connected_until);
                        if (closed(mid)) connected_until=mid;
                        else low=mid;
                    }
                }
            }
            return connected_until>0.;
        });
        // Spend the wait in order at the delay for each remaining depth.
        std::sort(changes.begin(),changes.end());
        double progress=0.,left=1.;
        for (auto [end,um]:changes) {
            const double cost=(end-progress)*delay(total);
            if (cost>=left) break;
            left-=cost;
            progress=end;
            total-=um;
        }
        rate*=progress+left/delay(total);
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
        // Exposure only increases. While both ages still round to full
        // mobility, the same shielding above leaves this coat unchanged.
        if (x>=0 && x<=color.exposure && color.exposure<=fresh && before==after) {
            open=after;
            return 1.;
        }
        const double prev=screen(before,x,um);
        open=screen(after,color.exposure,um);
        return open>0 ? std::min(1.,open/prev) : 0.;
    }
};
