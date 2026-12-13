// Depth removed in one contact for the frozen local coefficients of the native
// infinitesimal law. The larger of sliding-film pickup and grip acts at each
// remaining depth. The caller enforces brush capacity and accessible strata.
static double integrated_pickup(double depth, double grip, double film) {
    if (depth <= 0 || (grip == 0 && film == 0)) return 0;
    if (grip == 0) return -depth*std::expm1(-film);
    double h = depth, time = 1.;
    auto exponential_to = [&](double boundary) {
        if (h <= boundary) return;
        double dt = std::log(h/boundary)/film;
        if (dt < time) {
            h = boundary;
            time -= dt;
        } else {
            h *= std::exp(-film*time);
            time = 0;
        }
    };
    // Above unit depth the grip rate is constant. Below it the grip rate
    // is grip*(.25+.75*h). Each interval admits at most one crossover.
    if (h > 1.) {
        if (film > 0) exponential_to(std::max(1., grip/film));
        if (h > 1. && time > 0) {
            double dt = std::min(time,(h-1.)/grip);
            h -= grip*dt;
            time -= dt;
        }
    }
    if (time > 0 && film > .75*grip)
        exponential_to(.25*grip/(film-.75*grip));
    if (time > 0)
        h = std::max(0., h+(h+1./3.)*std::expm1(-.75*grip*time));
    return depth-h;
}
