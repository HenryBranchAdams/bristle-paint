// Exercise the production limiter with prescribed face fluxes. A normal wet
// transfer takes place elsewhere in the same step as a nearly empty donor.
#include "../agent/src/bristle.cpp"
#include <cstdio>

int main() {
    RidgeFlow flow;
    flow.configure(3, 3, 1., 1., 0.);
    flow.mark(0, 0);
    flow.mark(2, 2);
    std::vector<Cell> cells(9);
    for (size_t i = 0; i < cells.size(); ++i) {
        cells[i].exposed.amount = i == 4 ? 1e-25f : .5f;
        cells[i].exposed.color.tracer = i == 4 ? 1.f : 0.f;
        cells[i].bound = .125f;
        flow.nodes[i].lower = RidgeFlow::lower(cells[i]);
    }
    const double initial_tag = cells[4].exposed.amount;
    const double dt = .001;
    flow.nodes[4].east = .2;
    flow.nodes[4].south = .3;
    flow.nodes[3].east = -.5;
    flow.nodes[0].east = .1;
    auto volume = [&]() {
        double total = 0;
        for (const Cell &cell : cells)
            total += RidgeFlow::height(cell);
        return total;
    };
    const double initial_volume = volume();
    flow.limit_outflow(dt);
    const double independent_flux = flow.nodes[0].east;
    flow.transport(cells, dt, 60.);
    auto tag_fraction = [&](int i) {
        return RidgeFlow::lower(cells[i]) * cells[i].exposed.color.tracer / initial_tag;
    };
    double tag_sum = 0, min_amount = 1, max_bound_error = 0;
    for (int i = 0; i < 9; ++i) {
        tag_sum += tag_fraction(i);
        min_amount = std::min(min_amount, RidgeFlow::lower(cells[i]));
        max_bound_error = std::max(max_bound_error, std::abs(double(cells[i].bound) - .125));
    }
    std::printf("{\"donors_limited\":%llu,\"initial_tag\":%.17g,\"dt\":%.17g,"
                "\"donor_retained\":%.17g,\"east_received\":%.17g,\"south_received\":%.17g,"
                "\"west_received\":%.17g,\"relative_tag_error\":%.17g,\"relative_volume_error\":%.17g,"
                "\"max_bound_error\":%.17g,\"minimum_depth\":%.17g,\"unrelated_flux\":%.17g,"
                "\"unrelated_volume_received\":%.17g}\n",
                static_cast<unsigned long long>(flow.limited_donors), initial_tag, dt,
                tag_fraction(4), tag_fraction(5), tag_fraction(7), tag_fraction(3),
                std::abs(tag_sum - 1), std::abs(volume() / initial_volume - 1), max_bound_error,
                min_amount, independent_flux, RidgeFlow::lower(cells[1]) - .5);
}
