// Local finite-volume pressure potential. In open film pressure decays over
// a specified length in pixels. Canvas and computational-window walls are sealed.
struct RimPressure {
    int nx, ny;
    std::vector<double> release, source, pressure;
    std::vector<uint8_t> dry_edge;
    RimPressure(int width,int height) : nx(width), ny(height),
        release(nx*ny), source(nx*ny), pressure(nx*ny), dry_edge(nx*ny) {}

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
        std::vector<double> residual=source, direction(n), product(n), inverse_diagonal(n);
        double energy=0;
        for (int i=0;i<n;++i) {
            int x=i%nx;
            double diagonal=release[i]+(x>0)+(x+1<nx)+(i>=nx)+(i+nx<n);
            inverse_diagonal[i]=dry_edge[i] ? 1. : 1./diagonal;
            direction[i]=residual[i]*inverse_diagonal[i];
            energy+=direction[i]*residual[i];
        }
        double tolerance=energy*1e-16;
        for (int iteration=0;energy>tolerance && iteration<n;++iteration) {
            double denominator=0;
            for (int i=0;i<n;++i) {
                double ax=direction[i]/inverse_diagonal[i];
                if (!dry_edge[i]) neighbors(i,[&](int j){if (!dry_edge[j]) ax-=direction[j];});
                product[i]=ax;
                denominator+=ax*direction[i];
            }
            double step=energy/denominator;
            double next=0;
            for (int i=0;i<n;++i) {
                pressure[i]+=step*direction[i];
                residual[i]-=step*product[i];
                next+=residual[i]*residual[i]*inverse_diagonal[i];
            }
            for (int i=0;i<n;++i)
                direction[i]=residual[i]*inverse_diagonal[i]+direction[i]*(next/energy);
            energy=next;
        }
    }
    // A cell receives all upstream parcels before splitting its batch. Flux
    // fractions transport the original extensive pigment and film quantities.
    template<class Send,class Receive> void route(const Send &send,const Receive &receive) const {
        std::vector<int> order(pressure.size());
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
