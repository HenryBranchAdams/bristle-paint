struct Brayer {
    int width = 0, sectors = 0;
    double circumference_px = 0., compliance_um = 0., phase_px = 0.;
    std::vector<RidgeFlow::Mixture> bins;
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

    double bin_capacity() const { return capacity / brayer.bins.size(); }
};

struct WetToolStep {
    Pose previous, pose;
    double time, elapsed_ms, distance;
    bool touchdown;
};
