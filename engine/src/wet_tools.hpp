struct Brayer {
    int width = 0, sectors = 0;
    double circumference_px = 0., compliance_um = 0., phase_px = 0.;
    std::vector<RidgeFlow::Mixture> bins;
};

constexpr int brayer_kind = 3;
constexpr int knife_oil_smooth_v1 = 3;
constexpr int knife_oil_smooth_v2 = 4;
constexpr int knife_oil_smooth_v3 = 5;

struct WetTool {
    int kind;
    double width, depth, capacity;
    uint32_t pattern_seed;
    RidgeFlow::Mixture retained{};
    int knife_profile = 0;
    double profile_flex_um = 0.;
    bool proportional_pickup = false;
    Brayer brayer;

    bool oil_smooth_knife() const {
        return knife_profile >= knife_oil_smooth_v1 && knife_profile <= knife_oil_smooth_v3;
    }
    double bin_capacity() const { return capacity / brayer.bins.size(); }
};

struct WetToolStep {
    Pose previous, pose;
    double time, elapsed_ms, distance;
    bool touchdown;
    double bearing_time_ms = 0., bearing_travel = 0., held_lip_pressure = 0.;
};
