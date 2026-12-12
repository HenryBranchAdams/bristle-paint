// Local finite-volume pressure potential. In open film pressure decays over
// a specified length in pixels. Canvas and computational-window walls are sealed.
struct RimPressure {
    int nx, ny;
    std::vector<double> release, source, pressure;
    std::vector<uint8_t> dry_edge;
    std::vector<double> residual, direction, product, diagonal_vals, inverse_diagonal;
    struct Neighbors { int west, east, north, south; };
    std::vector<int> order, cell_index, solve_cells;
    std::vector<Neighbors> stencil;
    std::vector<double> solution;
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
    // Solve (-Laplacian + open_fraction/length^2) p = expelled_depth.
    void solve() {
        const int n=nx*ny;
        // Dry, unforced outlet rows have zero pressure. Compress the remaining
        // rows in original order so the dot products retain the dense ordering.
        solve_cells.clear();
        cell_index.resize(n);
        for (int i=0;i<n;++i) {
            if (dry_edge[i] && source[i]==0) {
                cell_index[i]=-1;
            } else {
                cell_index[i]=int(solve_cells.size());
                solve_cells.push_back(i);
            }
        }
        const int count=int(solve_cells.size());
        // An absent or dry neighbor references a permanent zero.
        direction.resize(count+1);
        direction[count]=0;
        residual.resize(count);
        product.resize(count);
        diagonal_vals.resize(count);
        inverse_diagonal.resize(count);
        stencil.resize(count);
        solution.resize(count);
        auto neighbor=[&](int i){return dry_edge[i] ? count : cell_index[i];};
        double energy=0;
        for (int j=0;j<count;++j) {
            int i=solve_cells[j], x=i%nx;
            if (dry_edge[i]) {
                diagonal_vals[j]=1;
                inverse_diagonal[j]=1;
                stencil[j]={count,count,count,count};
            } else {
                double diagonal=release[i]+(x>0)+(x+1<nx)+(i>=nx)+(i+nx<n);
                diagonal_vals[j]=diagonal;
                inverse_diagonal[j]=1./diagonal;
                stencil[j]={x>0 ? neighbor(i-1) : count, x+1<nx ? neighbor(i+1) : count,
                            i>=nx ? neighbor(i-nx) : count, i+nx<n ? neighbor(i+nx) : count};
            }
            solution[j]=pressure[i];
            residual[j]=source[i];
            direction[j]=residual[j]*inverse_diagonal[j];
            energy+=direction[j]*residual[j];
        }
        double tolerance=energy*energy_cutoff;
        const int iter_limit = max_iterations > 0 ? std::min(n, max_iterations) : n;
        for (int iteration=0;energy>tolerance && iteration<iter_limit;++iteration) {
            double denominator=0;
            #pragma omp parallel for reduction(+:denominator) schedule(static) if(count >= 4096)
            for (int j=0;j<count;++j) {
                const Neighbors &adj=stencil[j];
                double ax=direction[j]*diagonal_vals[j]
                          -direction[adj.west]-direction[adj.east]-direction[adj.north]-direction[adj.south];
                product[j]=ax;
                denominator+=ax*direction[j];
            }
            double step=energy/denominator;
            double next=0;
            #pragma omp parallel for reduction(+:next) schedule(static) if(count >= 4096)
            for (int j=0;j<count;++j) {
                solution[j]+=step*direction[j];
                residual[j]-=step*product[j];
                next+=residual[j]*residual[j]*inverse_diagonal[j];
            }
            const double beta = next / energy;
            #pragma omp parallel for schedule(static) if(count >= 4096)
            for (int j=0;j<count;++j)
                direction[j]=residual[j]*inverse_diagonal[j]+direction[j]*beta;
            energy=next;
        }
        for (int j=0;j<count;++j)
            pressure[solve_cells[j]]=solution[j];
    }
    // A cell receives all upstream parcels before splitting its batch. Flux
    // fractions transport the original extensive pigment and film quantities.
    template<class Send,class Receive> void route(const Send &send,const Receive &receive) {
        order.resize(pressure.size());
        for (int i=0;i<int(order.size());++i) order[i]=i;
        std::sort(order.begin(),order.end(),[&](int a,int b) {
            return pressure[a]==pressure[b] ? a<b : pressure[a]>pressure[b];
        });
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
