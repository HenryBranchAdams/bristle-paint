struct WetTool {
    int kind;
    double width, depth, capacity;
    uint32_t pattern_seed;
    RidgeFlow::Mixture retained{};
    int knife_profile = 0;
    double profile_flex_um = 0.;
    bool proportional_pickup = false;
};

struct WetToolStep {
    Pose previous, pose;
    double time, elapsed_ms, distance;
    bool touchdown;
};
