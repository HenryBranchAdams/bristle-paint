struct WetTool {
    int kind;
    double width, depth, capacity;
    uint32_t pattern_seed;
    RidgeFlow::Mixture retained{};
};

struct WetToolStep {
    Pose previous, pose;
    double time, elapsed_ms, distance;
    bool touchdown;
};
