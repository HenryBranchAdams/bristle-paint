struct Brayer {
    int width = 0, sectors = 0;
    double circumference_px = 0., compliance_um = 0., phase_px = 0.;
};

constexpr int brayer_kind = 3;

struct WetTool {
    int kind;
    double width, depth, capacity;
    uint32_t pattern_seed;
    RidgeFlow::Mixture retained{};
    int knife_profile = 0;
    double profile_flex_um = 0.;
    bool proportional_pickup = false;
    Brayer brayer;
    // The tube charge is uniform. Paint lifted from the canvas keeps
    // its position across the face. A roller uses width × sector bins.
    std::vector<RidgeFlow::Mixture> bins;

    double bin_capacity() const { return capacity / bins.size(); }
    // About two canvas samples per bin leaves coverage between turns.
    // Keep a pair on each side even on the narrowest blade.
    std::pair<int,int> face(int scale) const {
        const auto samples = [scale](double span) {
            return 2*std::clamp(int(std::round(span * scale * .25)), 2, 16);
        };
        return {samples(width), samples(depth)};
    }
    double load() const {
        double amount = retained.amount;
        for (const auto &bin : bins) amount += bin.amount;
        return amount;
    }
    double donor() const {
        double tag = retained.tag;
        for (const auto &bin : bins) tag += bin.tag;
        return tag;
    }
};

struct WetToolStep {
    Pose previous, pose;
    double time, elapsed_ms, distance;
    bool touchdown;
};
