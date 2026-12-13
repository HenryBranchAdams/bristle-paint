// Pigment history below the two mobile coats. Allocated only for a requested observation region.
struct LayerHistory {
    static constexpr uint32_t empty = std::numeric_limits<uint32_t>::max();
    struct Deposit {
        double amount;
        float donor_fraction;
        uint32_t previous, count;
    };
    int x = 0, y = 0, width = 0, height = 0;
    bool failed = false;
    std::vector<uint32_t> surface;
    std::vector<Deposit> deposits;

    void start(int x0, int y0, int w, int h) {
        surface.assign(size_t(w)*h, empty);
        deposits.clear();
        x=x0; y=y0; width=w; height=h; failed=false;
    }
    bool contains(int x0, int y0, int w, int h) const {
        return x0>=x && y0>=y && x0+w<=x+width && y0+h<=y+height;
    }
    void bind(size_t cell, int canvas_width, double amount, float fraction) {
        if (width==0 || amount<=0 || failed) return;
        int col=int(cell % canvas_width), row=int(cell / canvas_width);
        if (!contains(col,row,1,1)) return;
        auto &top=surface[size_t(row-y)*width+(col-x)];
        if (top!=empty && deposits[top].donor_fraction==fraction) {
            deposits[top].amount+=amount;
            return;
        }
        if (deposits.size()>=empty) { failed=true; return; }
        uint32_t count=top==empty ? 1 : deposits[top].count+1;
        try {
            deposits.push_back({amount,fraction,top,count});
            top=uint32_t(deposits.size()-1);
        } catch (const std::bad_alloc &) {
            failed=true;
        }
    }

    int64_t read(const std::vector<Cell> &canvas, const CuringMap &curing, int stride, int x0, int y0, int w, int h,
                 uint64_t *offsets, double *amount, double *donor, uint8_t *kind, uint64_t capacity) const {
        if (!contains(x0,y0,w,h) || failed) return -1;
        uint64_t entries=0, pixel=0;
        for (int row=y0; row<y0+h; ++row) {
            for (int col=x0; col<x0+w; ++col,++pixel) {
                const Cell &cell=canvas[size_t(row)*stride+col];
                uint32_t head=surface[size_t(row-y)*width+(col-x)];
                uint64_t bound_count=head==empty ? 0 : deposits[head].count;
                double lower=RidgeFlow::lower(cell), upper=RidgeFlow::upper(cell);
                double buried=RidgeFlow::undercoat(cell);
                uint64_t end=entries+bound_count+(lower>0)+(upper>0);
                auto fixed=curing.find(size_t(row)*stride+col);
                const auto *buried_coats=fixed==curing.end() ? nullptr : fixed->second.buried.get();
                if (buried_coats) {
                    for (const auto &coat : *buried_coats)
                        end+=coat.fixed.recorded_slices().size()+(coat.wet>0);
                } else {
                    end+=(buried>0);
                }
                if (fixed!=curing.end())
                    for (const auto &coat : fixed->second.strata) end+=coat.recorded_slices().size();
                if (offsets) {
                    if (end>capacity) return -1;
                    offsets[pixel]=entries;
                    uint64_t at=entries+bound_count;
                    for (uint32_t i=head; i!=empty; i=deposits[i].previous) {
                        const Deposit &layer=deposits[i];
                        --at;
                        amount[at]=layer.amount;
                        donor[at]=layer.amount*layer.donor_fraction;
                        kind[at]=0;
                    }
                    at=entries+bound_count;
                    auto fixed_coat=[&](const CoatOptics &coat) {
                        for (const auto &slice : coat.recorded_slices()) {
                            amount[at]=slice.amount;
                            donor[at]=slice.amount*slice.donor;
                            kind[at++]=0;
                        }
                    };
                    if (buried_coats) {
                        for (const auto &coat : *buried_coats) {
                            fixed_coat(coat.fixed);
                            if (coat.wet>0) {
                                amount[at]=coat.wet; donor[at]=coat.wet*coat.color.tracer; kind[at++]=3;
                            }
                        }
                    } else {
                        if (fixed!=curing.end()) fixed_coat(fixed->second.strata[0]);
                        if (buried>0) {
                            amount[at]=buried; donor[at]=buried*cell.buried.color.tracer; kind[at++]=3;
                        }
                    }
                    if (fixed!=curing.end()) fixed_coat(fixed->second.strata[1]);
                    if (lower>0) {
                        amount[at]=lower; donor[at]=lower*cell.exposed.color.tracer; kind[at++]=1;
                    }
                    if (fixed!=curing.end()) fixed_coat(fixed->second.strata[2]);
                    if (upper>0) {
                        amount[at]=upper; donor[at]=upper*cell.pass.color.tracer; kind[at]=2;
                    }
                }
                entries=end;
            }
        }
        if (offsets) offsets[pixel]=entries;
        return int64_t(entries);
    }
};
