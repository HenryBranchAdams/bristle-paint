// A coat can lose mobility while staying above a differently colored wet coat.
// For repeated deposits within one stratum, fold older fixed colors into an
// affine RGB coating. Keep the last color explicit so repeated aging of an
// unmoved film evaluates its combined optical thickness just once.
struct CoatOptics {
    struct Slice { double amount; float donor; };
    Color additive{}, transmission{1,1,1};
    Recipe last{};
    double amount=0, film=0;
    std::unique_ptr<std::vector<Slice>> history;

    const std::vector<Slice> &recorded_slices() const {
        static const std::vector<Slice> empty;
        return history ? *history : empty;
    }

    bool present() const {
        return amount>0 || transmission.r!=1 || transmission.g!=1 || transmission.b!=1;
    }
    Color prefix(Color ground) const {
        return {additive.r+ground.r*transmission.r,additive.g+ground.g*transmission.g,
                additive.b+ground.b*transmission.b};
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
        additive=coat.over(additive);
        transmission={transmission.r*(white.r-black.r),transmission.g*(white.g-black.g),
                      transmission.b*(white.b-black.b)};
        amount=film=0;
    }
    void add(CoatingResponse response,double q,double thin,Tint color,bool record) {
        if (q<=0) return;
        if (amount && color.parts!=last) fold_last(response);
        last=color.parts;
        amount+=q;
        film+=thin;
        if (record) {
            if (!history) history=std::make_unique<std::vector<Slice>>();
            if (!history->empty() && history->back().donor==color.tracer) history->back().amount+=q;
            else history->push_back({q,color.tracer});
        }
    }
    void over(CoatingResponse response,CoatOptics &&top) {
        fold_last(response);
        top.additive=top.prefix(additive);
        top.transmission={transmission.r*top.transmission.r,transmission.g*top.transmission.g,
                          transmission.b*top.transmission.b};
        if (history) {
            if (top.history) history->insert(history->end(),top.history->begin(),top.history->end());
            top.history=std::move(history);
        }
        *this=std::move(top);
    }
};

struct FixedCoat : CoatOptics {
    double last_wet=-1;
    float last_at=0, expires=0;

    void over(CoatingResponse response,FixedCoat &&top) {
        last_at=top.last_at;
        expires=top.expires;
        CoatOptics::over(response,std::move(top));
        last_wet=-1; // The transport kernel will also mix the mobile stores.
    }
};

// The transport kernel retains one aggregate buried supply. Ordered optics
// retain the layers inside it. Removing or setting part of that supply changes
// each layer in the same proportion as the aggregate supply.
struct BuriedCoat {
    CoatOptics fixed;
    Tint color{};
    double wet=0, film=0;

    Color render(CoatingResponse response,Color under) const {
        return fixed.render(response,under,{float(wet),color},float(film));
    }

    void add_on_top(CoatingResponse response,BuriedCoat &&top) {
        const double total=wet+top.wet;
        if (top.wet>0) color=wet>0 ? mix(color,top.color,float(top.wet/total)) : top.color;
        wet=total;
        film+=top.film;
        fixed.over(response,std::move(top.fixed));
    }
};

struct CuringCell {
    FixedCoat strata[3]; // Buried, exposed, current pass, in deposition order.
    static constexpr unsigned max_buried_coats=8;
    std::unique_ptr<std::vector<BuriedCoat>> buried;
    double bound=0,donor=0;
};

// Same index as the canvas. Only cells with curing paint own a layer stack.
using CuringPlane = std::vector<std::unique_ptr<CuringCell>>;
