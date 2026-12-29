// Local finite-volume pressure potential. In open film pressure decays over
// a specified length in pixels. Canvas and computational-window walls are sealed.
struct RimPressure {
    int nx, ny;
    std::vector<double> release, source, pressure;
    std::vector<uint8_t> dry_edge;
    std::vector<double> residual, direction, product, inverse_diagonal;
    struct Span { int first, end, offset, y; };
    std::vector<Span> spans, reached;
    struct Edge { int left, right; };
    std::vector<Edge> envelope;
    std::vector<int> scratch, order;
    double energy_cutoff=1e-16;
    int max_iterations=0;
    RimPressure(int width=0,int height=0) { reset(width,height); }

    void reset(int width,int height) {
        nx=width;
        ny=height;
        size_t cells=size_t(width)*height;
        // The moving contact can widen a few cells per step. Growing through
        // resize amortizes allocations as the pressure window opens.
        for (auto *values : {&release, &source, &pressure}) {
            values->clear();
            values->resize(cells);
        }
        dry_edge.clear();
        dry_edge.resize(cells);
    }

    template<class F> void neighbors(int i,const F &use) const {
        int x=i%nx;
        if (x>0) use(i-1);
        if (x+1<nx) use(i+1);
        if (i>=nx) use(i-nx);
        if (i+nx<nx*ny) use(i+nx);
    }
    // The four-neighbor stencil expands the support of a nonzero residual
    // by at most one site per iteration. Grow a conservative interval on
    // each row, even across dry gaps, then intersect it with the wet spans.
    // Nothing outside the intervals contributes to either ordered dot product.
    bool expand() {
        Edge above{nx,0};
        for (int y=1; y<=ny; ++y) {
            const Edge row=envelope[y], below=envelope[y+1];
            const bool empty=row.left>=row.right;
            envelope[y]={std::min({above.left, empty ? nx : row.left-1, below.left}),
                         std::max({above.right, empty ? 0 : row.right+1, below.right})};
            above=row;
        }
        reached.clear();
        bool full=true;
        for (Span s : spans) {
            const Edge e=envelope[s.y+1];
            const int first=std::max(s.first,s.y*nx+e.left);
            const int end=std::min(s.end,s.y*nx+e.right);
            full &= first==s.first && end==s.end;
            if (first<end) reached.push_back({first,end,s.offset,s.y});
        }
        return full;
    }
    // Solve (-Laplacian + open_fraction/length^2) p = expelled_depth.
    void solve() {
        const int n=nx*ny, stride=nx+1;
        // One zero column between rows and a zero row above and below. Each
        // wet span can read its four neighbors at fixed offsets, even at a
        // wall. Forced dry cells solve an isolated identity row outside it.
        int size=(ny+2)*stride;
        spans.clear();
        for (int y=0;y<ny;++y) {
            int first=y*nx, end=first+nx;
            for (int i=first;i<end;++i) if (dry_edge[i]) {
                if (first<i) spans.push_back({first,i,stride+y+1,y});
                if (source[i]!=0) {
                    spans.push_back({i,i+1,size-i,y});
                    ++size;
                }
                first=i+1;
            }
            if (first<end) spans.push_back({first,end,stride+y+1,y});
        }
        direction.assign(size,0.);
        residual=source;
        product.resize(n);
        inverse_diagonal.resize(n);
        double energy=0;
        envelope.assign(ny+2,{nx,0});
        for (auto span : spans) for (int i=span.first;i<span.end;++i) {
            const int x=i-span.y*nx, j=i+span.offset;
            double diagonal=dry_edge[i] ? 1. : release[i]+(x>0)+(x+1<nx)+(i>=nx)+(i+nx<n);
            if (source[i]!=0) {
                auto &e=envelope[span.y+1];
                e.left=std::min(e.left,x);
                e.right=std::max(e.right,x+1);
            }
            inverse_diagonal[i]=1./diagonal;
            direction[j]=residual[i]*inverse_diagonal[i];
            energy+=direction[j]*residual[i];
        }
        double tolerance=energy*energy_cutoff;
        // Keep all three sweeps in row order for exact journal replay.
        const int limit=max_iterations>0 ? std::min(n,max_iterations) : n;
        bool full=false;
        reached.reserve(spans.size());
        for (int iteration=0;energy>tolerance && iteration<limit;++iteration) {
            if (!full) full=expand();
            const auto &active=full ? spans : reached;
            double denominator=0;
            for (auto span : active) {
                if (dry_edge[span.first]) {
                    double d=direction[span.first+span.offset];
                    product[span.first]=d;
                    denominator+=d*d;
                    continue;
                }
                for (int i=span.first;i<span.end;++i) {
                    int j=i+span.offset;
                    double ax=direction[j]/inverse_diagonal[i]-direction[j-1]-direction[j+1]
                              -direction[j-stride]-direction[j+stride];
                    product[i]=ax;
                    denominator+=ax*direction[j];
                }
            }
            double step=energy/denominator;
            double next=0;
            for (auto span : active) for (int i=span.first;i<span.end;++i) {
                pressure[i]+=step*direction[i+span.offset];
                residual[i]-=step*product[i];
                next+=residual[i]*residual[i]*inverse_diagonal[i];
            }
            for (auto span : active) for (int i=span.first;i<span.end;++i) {
                double &d=direction[i+span.offset];
                d=residual[i]*inverse_diagonal[i]+d*(next/energy);
            }
            energy=next;
        }
    }
    // Count both radix digits in one pass. The first scatter starts in
    // cell order so equal pressures retain their original indices.
    template<int bits> void pressure_prefix() {
        constexpr int bins=1<<bits;
        const int n=int(pressure.size());
        auto key=[](double p) {
            static_assert(sizeof(double)==sizeof(uint64_t));
            uint64_t value;
            std::memcpy(&value,&p,sizeof(value));
            // Descending IEEE doubles, including negative residuals.
            if (value==(uint64_t(1)<<63)) value=0; // Both signs of zero tie.
            return int((value>>63 ? value : value^INT64_MAX)>>(64-2*bits));
        };
        std::array<int,bins> low{}, high{};
        for (double p : pressure) {
            const int code=key(p);
            ++low[code%bins];
            ++high[code/bins];
        }
        int total_low=0, total_high=0;
        for (int i=0;i<bins;++i) {
            const int next_low=total_low+low[i], next_high=total_high+high[i];
            low[i]=total_low;
            high[i]=total_high;
            total_low=next_low;
            total_high=next_high;
        }
        scratch.resize(n);
        for (int i=0;i<n;++i) scratch[low[key(pressure[i])%bins]++]=i;
        for (int i : scratch) order[high[key(pressure[i])/bins]++]=i;
    }
    // Only upstream cells may send. Preserve their exact order (including
    // index ties), since mixing incoming parcels is a floating-point sum.
    void order_cells() {
        const int n=int(pressure.size());
        order.resize(n);
        // Small contact windows spend more time clearing bins than sorting.
        if (n<96) std::iota(order.begin(),order.end(),0);
        else {
            if (n<512) pressure_prefix<9>();
            else pressure_prefix<11>();
            // Finish at full precision. Bound the work if many distinct
            // pressures share the same prefix.
            int budget=n;
            for (int i=1;i<n && budget>=0;++i) {
                int cell=order[i], j=i;
                while (j && pressure[cell]>pressure[order[j-1]]) {
                    order[j]=order[j-1];
                    --j;
                }
                order[j]=cell;
                budget-=i-j;
            }
            if (budget>=0) return;
        }
        std::sort(order.begin(),order.end(),[&](int a,int b) {
            return pressure[a]==pressure[b] ? a<b : pressure[a]>pressure[b];
        });
    }
    // A cell receives all upstream parcels before splitting its batch. Flux
    // fractions transport the original extensive pigment and film quantities.
    template<class Send,class Receive> void route(const Send &send,const Receive &receive) {
        order_cells();
        for (int i : order) {
            if (dry_edge[i]) {
                receive(i,1.);
                continue;
            }
            double p=pressure[i], local=std::max(0.,p)*release[i], total=local;
            neighbors(i,[&](int j){total+=std::max(0.,p-pressure[j]);});
            if (total==0) {
                // Retain a numerically stagnant parcel in the cell it reached.
                receive(i,1.);
                continue;
            }
            if (local>0) receive(i,local/total);
            neighbors(i,[&](int j){if (pressure[j]<p) send(i,j,(p-pressure[j])/total);});
        }
    }
};
