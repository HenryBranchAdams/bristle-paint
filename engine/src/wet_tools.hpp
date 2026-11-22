struct WetTool {
    int kind;
    double width, depth, capacity;
    RidgeFlow::Mixture retained{};
};

struct WetToolStep {
    Pose previous, pose;
    double time, elapsed_ms, distance;
    bool touchdown;
};
