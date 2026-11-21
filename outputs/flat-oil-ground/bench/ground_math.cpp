// Exercise the actual constitutive and conservative updates on known surfaces.
#include "../agent/src/bristle.cpp"
#include <cstdio>

struct FilmTrial {
    double before, after, volume_error, tracer_error, least_paint, max_interface_change;
};

FilmTrial ripple(bool flat_interface, double threshold) {
    constexpr int n = 32;
    RidgeFlow flow;
    flow.configure(n, n, 1., .12, threshold);
    flow.ground_to_depth = 1./32.;
    flow.mark(0, 0);
    flow.mark(n-1, n-1);
    std::vector<Cell> cells(n*n);
    std::vector<double> initial(n*n);
    double total = 0, donor = 0;
    for (int y = 0; y < n; ++y)
        for (int x = 0; x < n; ++x) {
            auto &cell = cells[y*n+x];
            // Binary-exact ground and film; a flat interface is an exact equilibrium.
            cell.ground_um = float(std::round(6 * std::cos(2*pi*(x+.5)/n) * std::cos(2*pi*(y+.5)/n)));
            cell.pass.amount = float(1.-(flat_interface ? cell.ground_um/32. : 0.));
            cell.pass.color.tracer = x<n/2 ? 1.f : 0.f;
            initial[y*n+x] = flow.free_surface(cell);
            total += cell.pass.amount;
            donor += cell.pass.amount * cell.pass.color.tracer;
        }
    auto rms = [](const std::vector<double> &field) {
        double square = 0;
        for (auto v : field) square += (v-1)*(v-1);
        return std::sqrt(square/field.size());
    };
    flow.advance(cells, 8., 1e8);
    double least = 1., max_change = 0;
    std::vector<double> final(n*n);
    for (size_t i = 0; i < cells.size(); ++i) {
        const Cell &cell = cells[i];
        final[i] = flow.free_surface(cell);
        max_change = std::max(max_change, std::abs(final[i] - initial[i]));
        least = std::min(least, flow.height(cell));
        total -= flow.height(cell);
        donor -= flow.upper(cell)*cell.pass.color.tracer + flow.lower(cell)*cell.exposed.color.tracer;
    }
    return {rms(initial), rms(final), total, donor, least, max_change};
}

static Engine *watch;
static int watched_brush;
static double max_firm, max_bridge, max_immersed;

void observe_contact(double) {
    double counts[9] = {};
    bp_contact(watch, watched_brush, counts);
    max_firm = std::max(max_firm, counts[0]);
    max_bridge = std::max(max_bridge, counts[1]);
    max_immersed = std::max(max_immersed, counts[8]);
}

void probe_contact(const char *name, bool wet, bool firm, double pressure) {
    Engine e(70, 52, 5, 0xffffff, 1e8f, false, 1);
    int brush = e.add_brush(16, 42);
    const float substrate = -120;
    e.set_ground(&substrate, 1, 1, 0., 500., 40., 0xffffff);
    for (Cell &c : e.canvas) {
        c.pass.amount = wet ? 6.f : 0.f;
        c.pass.color.tracer = 1;
        c.bound = firm ? 6.f : 0.f;
    }
    Pose path[] = {{0,12,24,pressure,90,0}, {240,52,24,pressure,90,0}};
    watch = &e;
    watched_brush = brush;
    max_firm = max_bridge = max_immersed = 0;
    bp_observe_stroke(&e, brush, path, 2, observe_contact, 10.);
    std::printf("\"%s\":{\"maximum_firm\":%.0f,\"maximum_bridge\":%.0f,\"maximum_immersed\":%.0f,\"picked_donor\":%.12g}",
                name, max_firm, max_bridge, max_immersed, e.picked_tracer);
}

int main() {
    std::printf("{");
    for (int i = 0; i < 3; ++i) {
        auto r = ripple(i==0, i==2 ? 10000. : 0.);
        const char *name = i==0 ? "flat_free_surface" : i==1 ? "uniform_thickness" : "arrested";
        std::printf("\"%s\":{\"initial_rms\":%.16g,\"final_rms\":%.16g,\"volume_error\":%.16g,"
                    "\"donor_error\":%.16g,\"minimum_paint\":%.16g,\"max_interface_change\":%.16g},",
                    name, r.before, r.after, r.volume_error, r.tracer_error, r.least_paint, r.max_interface_change);
    }
    probe_contact("bare_valley", false, false, .10); std::printf(",");
    probe_contact("liquid_in_valley", true, false, .10); std::printf(",");
    probe_contact("set_coat_in_valley", false, true, .10); std::printf(",");
    probe_contact("lifted_above_liquid", true, false, 0); std::printf("}\n");
}
