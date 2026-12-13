// Signed upper-wall travel integrated over one grid face. Each disk covers
// an interval. Average the velocities only where the intervals overlap.
struct SlidingFace {
    struct Edge { double at, change; int count; };
    std::vector<Edge> edges;

    void cover(double lo,double hi,double travel) {
        if (hi<=lo) return;
        edges.push_back({lo,travel,1});
        edges.push_back({hi,-travel,-1});
    }

    double mean_film_travel() {
        if (edges.empty()) return 0.;
        if (edges.size()==2) return .5*(edges[1].at-edges[0].at)*edges[0].change;
        std::sort(edges.begin(),edges.end(),[](const Edge &a,const Edge &b){return a.at<b.at;});
        double prior=0,velocity=0,integral=0;
        int count=0;
        for (const auto &edge:edges) {
            if (count) integral+=(edge.at-prior)*velocity/count;
            prior=edge.at;
            velocity+=edge.change;
            count+=edge.count;
        }
        // Uniform viscosity and no slip on a stationary lower wall.
        return .5*integral;
    }
};
